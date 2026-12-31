"""Initialize the bundled gateway database before migrations."""

import os

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

DATABASE = "litellm"


async def ensure_database(database_url: str) -> bool:
    url = make_url(database_url)
    engine = create_async_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        async with engine.connect() as connection:
            found = await connection.scalar(text("SELECT 1 FROM pg_database WHERE datname = :name"),
                                            {"name": DATABASE})
            if found:
                return False
            await connection.execute(text(f'CREATE DATABASE "{DATABASE}"'))
            return True
    finally:
        await engine.dispose()


if __name__ == "__main__":
    import asyncio

    created = asyncio.run(ensure_database(os.environ["DATABASE_URL"]))
    print(f"litellm database {'created' if created else 'present'}")
