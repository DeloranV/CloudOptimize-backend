import asyncio
import os
import time

import aws_mappings
import cloud_service_model

from cloud_service_parser import get_available_aws_regions, AwsServiceParser, AzureServiceParser, get_available_azure_regions, get_azure_oauth_token
from typing import Any, Optional
from beanie import init_beanie
from pymongo import AsyncMongoClient
import project_enums

from aws_mappings import operating_system_mapper

# TODO would be good to have some logging to know what went wrong and what was being parsed etc when it will break
# TODO also make sure we are not losing any instances with our parse_storage etc...
# TODO another component - OfferValidator ? Or make this a responsibility of OfferParser to give fields with good values and perform checks

def elb_to_mongodb_model(elb_pricing: dict[str, Any]) -> list[cloud_service_model.LoadBalancerOffer]:
    products = list()
    for elb in elb_pricing["products"].values():
        if elb["attributes"]["usagetype"].find("-TS-") != -1: continue
        if elb["attributes"]["usagetype"].find("LoadBalancerUsage") == -1: continue
        if elb["attributes"]["operation"] != "LoadBalancing:Network": continue

        term = list(elb_pricing["terms"]["OnDemand"][elb["sku"]].values())[0] # TODO verify no more entries in terms for an LB
        offer_term = cloud_service_model.OfferTerm(
            provider_offer_code=term["offerTermCode"],
            purchase_option=project_enums.PurchaseOptionEnum.ON_DEMAND,
            hourly_rate=list(term["priceDimensions"].values())[0]["pricePerUnit"]["USD"] # TODO verify this is right - only one entry for LB
        )

        load_balancer_offer = cloud_service_model.LoadBalancerOffer(
            provider=project_enums.ProviderEnum.AWS,
            provider_sku=elb["sku"],
            provider_region=elb["attributes"]["regionCode"],
            continent=aws_mappings.continent_mapper[elb["attributes"]["regionCode"]],
            service_type=project_enums.ServiceTypeEnum.LOAD_BALANCER,
            load_balancer_name=elb["productFamily"],
            offer_term=offer_term
        )
        products.append(load_balancer_offer)
    return products

async def insert_batched_vmoffers(vm_data: list[cloud_service_model.VirtualMachineOffer], batch_size: int):
    i = 0
    batch = []
    for vm in vm_data:
        print("Processing batch", i)
        if i != 0 and i % batch_size == 0:
            await cloud_service_model.VirtualMachineOffer.insert_many(batch)
            batch = []
        batch.append(vm)
        i += 1
    if len(batch) > 0: await cloud_service_model.VirtualMachineOffer.insert_many(batch)

async def save_to_mongodb():
    client = AsyncMongoClient()
    await init_beanie(database=client.db_name, document_models=[cloud_service_model.VirtualMachineOffer, cloud_service_model.LoadBalancerOffer])

    regions = get_available_aws_regions()
    aws_parser = AwsServiceParser(regions)
    vm_data = aws_parser.parse_vm_data()
    lb_data = aws_parser.parse_lb_data()

    print("Inserting AWS data")
    await insert_batched_vmoffers(vm_data, 50)
    await cloud_service_model.LoadBalancerOffer.insert_many(lb_data)

    TENANT = os.getenv("TENANT")
    CLIENT_ID = os.getenv("CLIENT_ID")
    CLIENT_SECRET = os.getenv("CLIENT_SECRET")
    bearer = get_azure_oauth_token(TENANT, CLIENT_ID, CLIENT_SECRET)
    SUBSCRIPTION_ID = os.getenv("SUBSCRIPTION_ID")
    regions = get_available_azure_regions(SUBSCRIPTION_ID, bearer)
    azure_parser = AzureServiceParser(regions, bearer, "ee4a55f0-f1b7-478a-a1f3-53e15caa6b13")
    vm_data = azure_parser.parse_vm_data()
    lb_data = azure_parser.parse_lb_data()

    print("Inserting Azure data")
    await insert_batched_vmoffers(vm_data, 50)
    await cloud_service_model.LoadBalancerOffer.insert_many(lb_data)

    await client.close()

# TODO why can we insert loadbalanceroffer into virtualmachineoffer collerction ?
# TODO ALL THIS DB SAVING SHOULD BE A TRANSACTION

if __name__ == "__main__":
    # ec2_data = load_aws_api('us-east-1')
    # postgres_model = to_postgres_ec2_model(ec2_data)
    # save_postgres_model(postgres_model)
    #
    asyncio.run(save_to_mongodb())

    # query_postgres_model()
    # asyncio.run(query_mongodb_model())