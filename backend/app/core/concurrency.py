"""At most N API requests in progress per worker process; the rest wait in an asyncio queue.

Why: FastAPI runs every synchronous dependency, the endpoint and the dependency clean-up as separate hops on a thread
pool (40 threads). A request can hold a database connection from one hop (e.g. the session lookup) while it waits for
a free thread for the next. Under load all 40 threads could wait for a connection while every connection (pool size +
overflow) was held by requests waiting for a thread: nothing moved until the pool timeout (30 s) and the requests
failed. With no more requests in progress than there are connections, every request in progress can always get its
connection. Waiting requests hold neither a thread nor a connection, only a few kilobytes.
"""
import asyncio

from starlette.types import ASGIApp, Receive, Scope, Send


class ConcurrencyLimit:
    def __init__(self, app: ASGIApp, limit: int, exempt: tuple[str, ...] = ()) -> None:
        self.app, self.limit, self.exempt = app, max(1, limit), exempt
        self._sem: asyncio.Semaphore | None = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in self.exempt:
            await self.app(scope, receive, send)
            return
        if self._sem is None:  # created inside the running event loop
            self._sem = asyncio.Semaphore(self.limit)
        async with self._sem:
            await self.app(scope, receive, send)
