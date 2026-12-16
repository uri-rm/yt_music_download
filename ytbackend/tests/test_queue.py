import json
import time

from app.queues.base import ReliableQueue


async def test_fifo_order(redis):
    q = ReliableQueue(redis, "t:q")
    await q.enqueue({"n": 1})
    await q.enqueue({"n": 2})
    assert json.loads(await q.reserve())["n"] == 1
    assert json.loads(await q.reserve())["n"] == 2
    assert await q.reserve() is None


async def test_ack_removes_from_processing(redis):
    q = ReliableQueue(redis, "t:q")
    await q.enqueue({"n": 1})
    raw = await q.reserve()
    assert (await q.sizes())["processing"] == 1
    await q.ack(raw)
    assert (await q.sizes())["processing"] == 0


async def test_requeue_processing_recovers_unacked(redis):
    q = ReliableQueue(redis, "t:q")
    await q.enqueue({"n": 1})
    await q.reserve()  # el consumidor "se cae" sin ack
    assert await q.requeue_processing() == 1
    sizes = await q.sizes()
    assert sizes["pending"] == 1 and sizes["processing"] == 0


async def test_retry_is_delayed_until_due(redis):
    q = ReliableQueue(redis, "t:q")
    await q.enqueue({"id": 1})
    raw = await q.reserve()
    await q.retry(raw, {"id": 1, "attempt": 1}, delay=30)
    sizes = await q.sizes()
    assert sizes["delayed"] == 1 and sizes["processing"] == 0 and sizes["pending"] == 0

    assert await q.promote_due(now=time.time()) == 0
    assert await q.promote_due(now=time.time() + 31) == 1
    assert (await q.sizes())["pending"] == 1


async def test_dead_letter(redis):
    q = ReliableQueue(redis, "t:q")
    await q.enqueue({"id": 1})
    raw = await q.reserve()
    await q.dead(raw)
    sizes = await q.sizes()
    assert sizes["dead"] == 1 and sizes["processing"] == 0


async def test_queues_are_isolated(redis):
    a, b = ReliableQueue(redis, "t:a"), ReliableQueue(redis, "t:b")
    await a.enqueue({"x": 1})
    assert await b.reserve() is None
