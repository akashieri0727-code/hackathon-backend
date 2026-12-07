import os
from collections.abc import AsyncGenerator
from urllib.parse import quote_plus

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase


def build_database_url() -> str:
    """接続先を環境変数から組み立てる。

    - DATABASE_URL があればそれを使う（テストではSQLiteを指定する）
    - Cloud Run では MYSQL_HOST に「/cloudsql/接続名」を入れ、Unixソケットで Cloud SQL に繋ぐ
    - ローカルでは MYSQL_HOST に「db:3306」などを入れ、TCPで繋ぐ
    """
    if url := os.getenv("DATABASE_URL"):
        return url

    user = os.environ["MYSQL_USER"]
    password = quote_plus(os.environ["MYSQL_PWD"])
    host = os.environ["MYSQL_HOST"]
    database = os.environ["MYSQL_DATABASE"]

    if host.startswith("/cloudsql/"):
        return f"mysql+asyncmy://{user}:{password}@/{database}?unix_socket={host}&charset=utf8mb4"
    return f"mysql+asyncmy://{user}:{password}@{host}/{database}?charset=utf8mb4"


engine = create_async_engine(build_database_url(), pool_pre_ping=True)

AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as db:
        yield db
