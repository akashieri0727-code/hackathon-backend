import os
from collections.abc import AsyncGenerator

from sqlalchemy import URL
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase


def build_database_url() -> str | URL:
    """接続先を環境変数から組み立てる。

    - DATABASE_URL があればそれを使う（テストではSQLiteを指定する）
    - Cloud Run では MYSQL_HOST に「/cloudsql/接続名」を入れ、Unixソケットで Cloud SQL に繋ぐ
    - ローカルでは MYSQL_HOST に「db:3306」などを入れ、TCPで繋ぐ

    URL を文字列で組み立てると、パスワードに含まれる記号（+ や % など）の扱いで
    認証に失敗することがあるので、URL.create で部品ごとに渡す。
    """
    if url := os.getenv("DATABASE_URL"):
        return url

    host = os.environ["MYSQL_HOST"].strip()
    common = {
        "drivername": "mysql+asyncmy",
        "username": os.environ["MYSQL_USER"].strip(),
        # コンソールに貼り付けたときに紛れ込みやすい前後の空白・改行を落とす
        "password": os.environ["MYSQL_PWD"].strip(),
        "database": os.environ["MYSQL_DATABASE"].strip(),
    }

    if host.startswith("/cloudsql/"):
        return URL.create(**common, query={"unix_socket": host, "charset": "utf8mb4"})

    hostname, _, port = host.partition(":")
    return URL.create(**common, host=hostname, port=int(port) if port else None, query={"charset": "utf8mb4"})


engine = create_async_engine(build_database_url(), pool_pre_ping=True)

AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as db:
        yield db
