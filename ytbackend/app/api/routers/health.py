from fastapi import APIRouter, Depends

from app.api.deps import get_container
from app.container import Container

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(container: Container = Depends(get_container)):
    await container.redis.ping()
    return {"status": "ok"}
