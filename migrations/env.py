"""Alembic environment. Uses the same DATABASE_URL as the rest of AgentGate (local Postgres or Supabase).
Async (asyncpg) on purpose: one driver for the whole project."""
import asyncio
import os

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

DEFAULT_URL = "postgresql://postgres@localhost:55432/postgres"


def _url():
    url = os.environ.get("DATABASE_URL") or DEFAULT_URL
    for old in ("postgresql://", "postgres://"):
        if url.startswith(old):
            url = "postgresql+asyncpg://" + url[len(old):]
    return url


def _connect_args(url):
    args = {}
    if "pooler" in url:
        args["statement_cache_size"] = 0
    if "supabase" in url and "localhost" not in url:
        args["ssl"] = "require"
    return args


def _migrate(connection):
    context.configure(connection=connection, target_metadata=None)
    with context.begin_transaction():
        context.run_migrations()


async def _run():
    url = _url()
    engine = create_async_engine(url, connect_args=_connect_args(url))
    async with engine.connect() as conn:
        await conn.run_sync(_migrate)
    await engine.dispose()


if context.is_offline_mode():
    raise SystemExit("offline mode is not used in AgentGate")
asyncio.run(_run())
