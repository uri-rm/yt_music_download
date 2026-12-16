import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.routers import devices, downloads, health
from app.container import Container, build_container
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import setup_logging

setup_logging(get_settings().log_level)


def create_app(container: Container | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        owns_container = app.state.container is None
        if owns_container:
            app.state.container = await build_container(get_settings())
        svc = app.state.container.download_service

        # Reanuda descargas que quedaron a medias si el proceso se reinició.
        tasks: set[asyncio.Task] = set()
        for download_id in await svc.incomplete_ids():
            task = asyncio.create_task(svc.process(download_id))
            tasks.add(task)
            task.add_done_callback(tasks.discard)

        cleaner = app.state.container.storage_cleaner
        if cleaner:
            cleaner.sweep()
            async def periodic_sweep():
                while True:
                    await asyncio.sleep(600)
                    cleaner.sweep()
            sweep_task = asyncio.create_task(periodic_sweep())
        else:
            sweep_task = None

        yield
        if sweep_task:
            sweep_task.cancel()
        if owns_container:
            await app.state.container.close()

    app = FastAPI(title="YT Local Backend", version="1.0.0", lifespan=lifespan)
    app.state.container = container

    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    app.include_router(health.router)
    app.include_router(downloads.router)
    app.include_router(devices.router)
    return app


app = create_app()
