import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.database import AsyncSessionLocal, Base, engine
from api.routers import bundles, items, orders, public, users
from api.seed import seed


@asynccontextmanager
async def lifespan(app: FastAPI):
    # テーブルが無ければ作る（既存のテーブルは変更しない）
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    # 大学・学部・スポットが空なら初期データを入れる
    async with AsyncSessionLocal() as db:
        await seed(db)
    yield
    await engine.dispose()


app = FastAPI(title="引き継ぎフリマ API", lifespan=lifespan)

# フロントエンドのURL（Vercel の公開URLなど）をカンマ区切りで指定する
allowed_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (public.router, users.router, items.router, bundles.router, orders.router):
    app.include_router(router)


@app.get("/health")
async def health():
    return {"status": "ok"}
