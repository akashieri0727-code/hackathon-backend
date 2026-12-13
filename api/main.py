import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy import or_, select

from api import ml
from api.database import AsyncSessionLocal, Base, engine
from api.models import Item
from api.routers import ai, bundles, items, orders, public, users
from api.seed import seed


async def backfill_ml(db) -> None:
    """機械学習を入れる前の出品にも、価格の目安とグループを付ける"""
    items = (await db.scalars(select(Item).where(or_(Item.cluster_id.is_(None), Item.predicted_price.is_(None))))).all()
    if not items:
        return
    clusters = ml.assign_clusters([(i.title, i.category) for i in items])
    for item, cluster in zip(items, clusters):
        item.cluster_id = cluster
        item.predicted_price = ml.predict_price(item.title, item.category, item.item_condition)
    await db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # テーブルが無ければ作る（既存のテーブルは変更しない）
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    # 大学・学部・スポットが空なら初期データを入れる
    async with AsyncSessionLocal() as db:
        await seed(db)
        await backfill_ml(db)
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

for router in (public.router, users.router, items.router, bundles.router, orders.router, ai.router):
    app.include_router(router)


@app.get("/health")
async def health():
    return {"status": "ok"}
