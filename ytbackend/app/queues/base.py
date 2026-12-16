"""Cola fiable sobre Redis (patrón reliable-queue).

Claves (para una cola llamada ``name``):
  name:pending     LIST  - elementos esperando (LPUSH / se consume por la derecha => FIFO)
  name:processing  LIST  - elementos reservados pero aún sin ack
  name:delayed     ZSET  - reintentos programados (score = timestamp de disponibilidad)
  name:dead        LIST  - elementos que agotaron reintentos

reserve() mueve atómicamente pending -> processing (LMOVE/BLMOVE), de modo que un
crash del consumidor no pierde el elemento: requeue_processing() lo recupera.
"""
import json
import time
from typing import Any

from redis.asyncio import Redis


def serialize(payload: dict[str, Any]) -> str:
    # Serialización canónica: permite reconstruir el valor exacto para LREM/ack.
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


class ReliableQueue:
    def __init__(self, redis: Redis, name: str):
        self.redis = redis
        self.name = name
        self.pending_key = f"{name}:pending"
        self.processing_key = f"{name}:processing"
        self.delayed_key = f"{name}:delayed"
        self.dead_key = f"{name}:dead"

    async def enqueue(self, payload: dict[str, Any]) -> str:
        raw = serialize(payload)
        await self.redis.lpush(self.pending_key, raw)
        return raw

    async def reserve(self, timeout: int = 0) -> str | None:
        """timeout=0 -> no bloqueante; timeout>0 -> espera hasta ese número de segundos."""
        if timeout > 0:
            return await self.redis.blmove(self.pending_key, self.processing_key, timeout, src="RIGHT", dest="LEFT")
        return await self.redis.lmove(self.pending_key, self.processing_key, src="RIGHT", dest="LEFT")

    async def ack(self, raw: str) -> None:
        await self.redis.lrem(self.processing_key, 1, raw)

    async def retry(self, raw: str, new_payload: dict[str, Any], delay: float) -> None:
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.lrem(self.processing_key, 1, raw)
            pipe.zadd(self.delayed_key, {serialize(new_payload): time.time() + delay})
            await pipe.execute()

    async def dead(self, raw: str, payload: dict[str, Any] | None = None) -> None:
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.lrem(self.processing_key, 1, raw)
            pipe.lpush(self.dead_key, serialize(payload) if payload is not None else raw)
            await pipe.execute()

    async def requeue_processing(self) -> int:
        """Devuelve a pending lo que quedó reservado sin ack (recuperación tras crash)."""
        moved = 0
        while await self.redis.lmove(self.processing_key, self.pending_key, src="RIGHT", dest="RIGHT"):
            moved += 1
        return moved

    async def promote_due(self, now: float | None = None) -> int:
        now = time.time() if now is None else now
        promoted = 0
        for raw in await self.redis.zrangebyscore(self.delayed_key, "-inf", now):
            if await self.redis.zrem(self.delayed_key, raw):  # evita doble promoción
                await self.redis.lpush(self.pending_key, raw)
                promoted += 1
        return promoted

    async def sizes(self) -> dict[str, int]:
        return {
            "pending": await self.redis.llen(self.pending_key),
            "processing": await self.redis.llen(self.processing_key),
            "delayed": await self.redis.zcard(self.delayed_key),
            "dead": await self.redis.llen(self.dead_key),
        }
