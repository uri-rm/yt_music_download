"""COLA 1 - Entrega pendiente al teléfono (una cola por dispositivo)."""
from redis.asyncio import Redis

from app.queues.base import ReliableQueue

DELIVERY_PREFIX = "ytdl:delivery"


class DeliveryQueues:
    def __init__(self, redis: Redis, prefix: str = DELIVERY_PREFIX):
        self.redis = redis
        self.prefix = prefix

    def for_device(self, device_id: str) -> ReliableQueue:
        return ReliableQueue(self.redis, f"{self.prefix}:{device_id}")
