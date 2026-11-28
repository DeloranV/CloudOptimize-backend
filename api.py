from fastapi import FastAPI, Request, Response, status, APIRouter
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from optimizer_model import OptimizationInput, OptimizationOutput
from cloud_service_model import VirtualMachineOffer, LoadBalancerOffer
from beanie import init_beanie
from pymongo import AsyncMongoClient
from optimization_manager import find_optimal_solutions
from limits import storage, strategies, parse, RateLimitItemPerSecond
import aws_mappings
import asyncio

router = APIRouter(
    prefix="/api"
)

mongodb_client = AsyncMongoClient(
    "mongodb://localhost:27017",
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

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow the frontend to talk to backend
    allow_credentials=True,
    allow_methods=["*"],  # Allow all methods (OPTIONS, POST, GET)
    allow_headers=["*"],
)

app.include_router(router)

# TODO verify we get a single offer for AWS (and Azure when implemented) from single cheapest region in the continent
# TODO max hourly budget should probably be above 0 to not break the solver
# TODO return error if problem is infeasible
@router.post("/optimize")
async def combinatorial_test(input_data: OptimizationInput) -> OptimizationOutput:
    result = await find_optimal_solutions(input_data)
    return result

limits_storage = storage.RedisStorage('redis://localhost:6379')
limiter = strategies.FixedWindowRateLimiter(limits_storage)
one_per_minute = RateLimitItemPerSecond(20, 1)

# TODO do we need to set additional headers for the 429 response ?
# TODO would be good to disable it in "dev" so that we can do stress/k6 testing
@app.middleware("http")
async def execute_rate_limit(request: Request, call_next):
    client_ip = request.client.host
    limiter.test(one_per_minute, )
    # if allowed: response = await call_next(request)
    # else: response = Response(status_code=status.HTTP_429_TOO_MANY_REQUESTS)
    response = await call_next(request)
    return response
