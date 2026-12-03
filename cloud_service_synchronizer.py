import asyncio
import datetime as dt
import logging
import os
import sys
from typing import Type

from beanie import Document, init_beanie
from pymongo import AsyncMongoClient

import cloud_service_model
from cloud_service_parser import (
    AwsServiceParser,
    AzureServiceParser,
    get_available_aws_regions,
    get_available_azure_regions,
    get_azure_oauth_token,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("cloud_sync")

INDEX_OPTIONS = ("unique", "sparse", "partialFilterExpression", "expireAfterSeconds", "collation")
SYNC_META_COLLECTION = "sync_metadata"
SYNC_META_DOC_ID = "cloud_pricing_sync"


async def already_synced_today(db) -> bool:
    today_utc = dt.datetime.now(dt.timezone.utc).date().isoformat()
    doc = await db[SYNC_META_COLLECTION].find_one({"_id": SYNC_META_DOC_ID})
    if doc and doc.get("last_success_date") == today_utc:
        logger.info("Catalog already synchronized today (%s). Skipping.", today_utc)
        return True
    return False


async def mark_synced_today(db, vm_count: int, lb_count: int) -> None:
    now_utc = dt.datetime.now(dt.timezone.utc)
    await db[SYNC_META_COLLECTION].update_one(
        {"_id": SYNC_META_DOC_ID},
        {
            "$set": {
                "last_success_date": now_utc.date().isoformat(),
                "last_updated_utc": now_utc,
                "vm_count": vm_count,
                "lb_count": lb_count,
            }
        },
        upsert=True,
    )


async def atomic_replace_collection(
    db,
    model_cls: Type[Document],
    documents: list[Document],
    batch_size: int = 1000,
) -> None:
    if not documents:
        raise ValueError(f"Refusing to replace {model_cls.__name__} with an empty dataset.")

    live_name = model_cls.get_settings().name
    live_col = db[live_name]
    staging_col = db[f"{live_name}_staging"]

    await staging_col.drop()

    for i in range(0, len(documents), batch_size):
        batch = [
            doc.model_dump(mode="json", by_alias=True, exclude={"id"})
            for doc in documents[i : i + batch_size]
        ]
        await staging_col.insert_many(batch, ordered=False)

    if live_name in await db.list_collection_names():
        existing_indexes = await live_col.index_information()
        for name, info in existing_indexes.items():
            if name == "_id_":
                continue
            opts = {k: info[k] for k in INDEX_OPTIONS if k in info}
            await staging_col.create_index(info["key"], name=name, **opts)

    await staging_col.rename(live_name, dropTarget=True)
    logger.info("Atomically swapped collection '%s' (%d documents)", live_name, len(documents))


async def save_to_mongodb(force: bool = False) -> None:
    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    mongo_db = os.getenv("MONGO_DB", "db_name")

    # 1. Quick check: skip immediately if already synced today
    client = AsyncMongoClient(mongo_uri)
    try:
        db = client[mongo_db]
        if not force and await already_synced_today(db):
            return
    finally:
        await client.close()

    # 2. Fetch and parse all cloud data before touching MongoDB
    logger.info("Fetching AWS pricing data...")
    aws_regions = get_available_aws_regions()
    aws_parser = AwsServiceParser(aws_regions)
    aws_vms = aws_parser.parse_vm_data()
    aws_lbs = aws_parser.parse_lb_data()

    logger.info("Fetching Azure pricing data...")
    tenant = os.environ["TENANT"]
    client_id = os.environ["CLIENT_ID"]
    client_secret = os.environ["CLIENT_SECRET"]
    subscription_id = os.environ["SUBSCRIPTION_ID"]

    bearer = get_azure_oauth_token(tenant, client_id, client_secret)
    azure_regions = get_available_azure_regions(subscription_id, bearer)
    azure_parser = AzureServiceParser(azure_regions, bearer, subscription_id)
    azure_vms = azure_parser.parse_vm_data()
    azure_lbs = azure_parser.parse_lb_data()

    if not (aws_vms and azure_vms and aws_lbs and azure_lbs):
        raise RuntimeError(
            f"Incomplete scrape aborted before DB swap "
            f"(AWS VMs={len(aws_vms)}, Azure VMs={len(azure_vms)}, "
            f"AWS LBs={len(aws_lbs)}, Azure LBs={len(azure_lbs)})"
        )

    all_vm_data = aws_vms + azure_vms
    all_lb_data = aws_lbs + azure_lbs

    # 3. Reconnect, ensure Beanie indexes exist, swap atomically, and record timestamp
    client = AsyncMongoClient(mongo_uri)
    try:
        db = client[mongo_db]
        await init_beanie(
            database=db,
            document_models=[
                cloud_service_model.VirtualMachineOffer,
                cloud_service_model.LoadBalancerOffer,
            ],
        )
        await atomic_replace_collection(db, cloud_service_model.VirtualMachineOffer, all_vm_data)
        await atomic_replace_collection(db, cloud_service_model.LoadBalancerOffer, all_lb_data)
        await mark_synced_today(db, len(all_vm_data), len(all_lb_data))
        logger.info("Cloud pricing sync completed successfully.")
    finally:
        await client.close()


if __name__ == "__main__":
    force_flag = "--force" in sys.argv
    try:
        asyncio.run(save_to_mongodb(force=force_flag))
    except Exception:
        logger.exception("Cloud service synchronization failed")
        sys.exit(1)