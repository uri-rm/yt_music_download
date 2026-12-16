import secrets

from fastapi import Depends, Header, HTTPException, Request

from app.container import Container


def get_container(request: Request) -> Container:
    return request.app.state.container


async def require_api_key(
    container: Container = Depends(get_container),
    x_api_key: str | None = Header(default=None),
) -> None:
    expected = container.settings.api_key
    if expected and not (x_api_key and secrets.compare_digest(x_api_key, expected)):
        raise HTTPException(status_code=401, detail="API key inválida o ausente")
