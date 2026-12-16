from app.domain.models import DeliveryStatus


async def _ready_download(container, device="phone-1"):
    d = await container.download_service.create("https://youtu.be/abc", device)
    await container.download_service.process(d.id)
    return d


async def test_fetch_pending_returns_queued_items(container):
    d = await _ready_download(container)
    items = await container.delivery_service.fetch_pending("phone-1")
    assert [i.id for i in items] == [d.id]


async def test_unacked_items_are_redelivered(container):
    d = await _ready_download(container)
    first = await container.delivery_service.fetch_pending("phone-1")
    second = await container.delivery_service.fetch_pending("phone-1")  # sin ack
    assert [i.id for i in first] == [i.id for i in second] == [d.id]


async def test_ack_marks_delivered_and_stops_resending(container):
    d = await _ready_download(container)
    await container.delivery_service.fetch_pending("phone-1")
    acked = await container.delivery_service.acknowledge(d.id)

    assert acked.delivery_status == DeliveryStatus.DELIVERED
    assert acked.delivered_at is not None
    assert await container.delivery_service.fetch_pending("phone-1") == []
    assert (await container.delivery_queues.for_device("phone-1").sizes())["processing"] == 0


async def test_ack_is_idempotent(container):
    d = await _ready_download(container)
    await container.delivery_service.acknowledge(d.id)
    again = await container.delivery_service.acknowledge(d.id)
    assert again.delivery_status == DeliveryStatus.DELIVERED


async def test_queues_are_per_device(container):
    await _ready_download(container, "phone-1")
    assert await container.delivery_service.fetch_pending("phone-2") == []


async def test_batch_limit(container):
    for _ in range(3):
        await _ready_download(container)
    items = await container.delivery_service.fetch_pending("phone-1", limit=2)
    assert len(items) == 2
