from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.services.seed import seed_initial_admin

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Executa rotinas de inicializacao da API (seed do administrador inicial)."""
    async with AsyncSessionLocal() as session:
        await seed_initial_admin(session, settings)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_V1_PREFIX)
