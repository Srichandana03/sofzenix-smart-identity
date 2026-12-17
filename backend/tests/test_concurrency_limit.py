"""No more API requests in progress than database connections (app/core/concurrency.py): measured under 40 visitors,
requests otherwise held connections while waiting for a thread and the pool timed out after 30 s."""
import asyncio

import httpx
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from app.core.concurrency import ConcurrencyLimit
from app.core.config import Settings
from app.main import app as main_app


def _counting_app():
    state = {"now": 0, "max": 0}

    async def slow(_request):
        state["now"] += 1
        state["max"] = max(state["max"], state["now"])
        await asyncio.sleep(0.05)
        state["now"] -= 1
        return PlainTextResponse("ok")

    return Starlette(routes=[Route("/api/v1/x", slow), Route("/api/v1/health", slow)]), state


async def _burst(app, path, n):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        return await asyncio.gather(*(c.get(path) for _ in range(n)))


def test_requests_beyond_the_limit_wait_and_all_succeed():
    inner, state = _counting_app()
    limited = ConcurrencyLimit(inner, limit=3, exempt=("/api/v1/health",))
    responses = asyncio.run(_burst(limited, "/api/v1/x", 20))
    assert all(r.status_code == 200 for r in responses)
    assert state["max"] == 3


def test_health_is_not_queued():
    inner, state = _counting_app()
    limited = ConcurrencyLimit(inner, limit=2, exempt=("/api/v1/health",))
    asyncio.run(_burst(limited, "/api/v1/health", 8))
    assert state["max"] == 8


def test_the_limit_follows_the_connection_pool():
    assert Settings(_env_file=None, db_pool_size=5, db_max_overflow=5).request_limit == 10
    assert Settings(_env_file=None, max_concurrent_requests=4).request_limit == 4
    mw = [m for m in main_app.user_middleware if m.cls is ConcurrencyLimit]
    assert len(mw) == 1 and main_app.user_middleware[0].cls is ConcurrencyLimit  # outermost
