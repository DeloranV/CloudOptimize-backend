import os
from fastapi import FastAPI, Request, Response, status, APIRouter
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from optimizer_model import OptimizationInput, OptimizationOutput
from cloud_service_model import VirtualMachineOffer, LoadBalancerOffer
from beanie import init_beanie
from pymongo import AsyncMongoClient
from optimization_manager import find_optimal_solutions
from limits import RateLimitItemPerSecond
import limits.aio

MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")

mongodb_client = AsyncMongoClient(
    MONGODB_URI,
    maxPoolSize=10,
    minPoolSize=10,
    waitQueueTimeoutMS=30_000,
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_beanie(database=mongodb_client.db_name, document_models=[VirtualMachineOffer, LoadBalancerOffer])
    yield
    await mongodb_client.close()

app = FastAPI(lifespan=lifespan)
cors_frontend_origin = os.getenv("CORS_FRONTEND_ORIGIN", "http://127.0.0.1:5173")

router = APIRouter(
    prefix="/api"
)

@router.post("/optimize")
async def optimize(input_data: OptimizationInput) -> OptimizationOutput:
    result = await find_optimal_solutions(input_data)
    return result

limits_storage = limits.aio.storage.MongoDBStorage(MONGODB_URI)
limiter = limits.aio.strategies.SlidingWindowCounterRateLimiter(limits_storage)
fifteen_per_second = RateLimitItemPerSecond(15, 1)

# # TODO do we need to set additional headers for the 429 response ?
@app.middleware("http")
async def execute_rate_limit(request: Request, call_next):
    if request.method == "OPTIONS":
        return await call_next(request)
    client_ip = request.client.host
    allowed = await limiter.hit(fifteen_per_second, "RateLimiter", client_ip)
    response = Response(status_code=status.HTTP_429_TOO_MANY_REQUESTS)
    if allowed:
        response = await call_next(request)
    return response

app.add_middleware(
    CORSMiddleware,
    allow_origins=[cors_frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)