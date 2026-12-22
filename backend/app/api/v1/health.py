from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    """Verifica saude da API e conectividade com o banco de dados."""
    await db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}
