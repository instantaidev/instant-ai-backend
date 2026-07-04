from fastapi import FastAPI
import uvicorn
from src.config import settings
from src.cache.redis_client import get_redis_pool, close_redis_pool
from src.api.routes.auth import router as auth_router
from src.api.routes.users import router as users_router
from src.api.exception_handlers import add_exception_handlers
from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(app: FastAPI):
    await get_redis_pool()      # warm up Redis connection on startup
    yield
    await close_redis_pool()    # close cleanly on shutdown

app = FastAPI(
    title="Instant AI Backend",
    description="Instant AI Backend",
    version=settings.app_version,
    lifespan=lifespan,
)

# Register exception handlers
add_exception_handlers(app)

app.include_router(auth_router,prefix="/api/v1")
app.include_router(users_router,prefix="/api/v1")

@app.get("/")
def health():
    return {"status": "ok"}

@app.get("/health")
def health():
    return {"status": "ok", "env": settings.app_env}