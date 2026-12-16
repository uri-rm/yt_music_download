"""COLA 2 - Respaldo a Google Drive (cola global, independiente de la de entrega)."""
from redis.asyncio import Redis

from app.queues.base import ReliableQueue

BACKUP_QUEUE_NAME = "ytdl:backup"


def make_backup_queue(redis: Redis) -> ReliableQueue:
    return ReliableQueue(redis, BACKUP_QUEUE_NAME)
