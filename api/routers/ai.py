from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api import gemini, ml
from api.database import get_db
from api.deps import get_current_user
from api.models import BundleItem, Faculty, Item, Order, User
from api.routers.items import in_active_bundle
from api.schemas import (
    DescriptionRequest,
    DescriptionResponse,
    ItemResponse,
    PriceEstimateRequest,
    PriceEstimateResponse,
    Recommendation,
)

router = APIRouter(prefix="/ai", tags=["ai"])

CONDITION_LABELS = {
    "new": "新品・未使用",
    "like_new": "未使用に近い",
    "good": "目立った傷や汚れなし",
    "fair": "やや傷や汚れあり",
    "poor": "傷や汚れあり",
}
# 似ているとみなす下限（これより低い物はおすすめに出さない）
MIN_SIMILARITY = 0.25
# 同じグループの商品を少し優先する
SAME_GROUP_BONUS = 0.2
CANDIDATE_LIMIT = 300


@router.post("/price-estimate", response_model=PriceEstimateResponse)
async def estimate_price(body: PriceEstimateRequest, user: User = Depends(get_current_user)):
    """教師あり学習: 商品名・カテゴリ・状態から価格の目安を出す"""
    cluster = ml.assign_clusters([(body.title, body.category)])[0]
    return PriceEstimateResponse(
        predicted_price=ml.predict_price(body.title, body.category, body.item_condition),
        group_name=ml.group_name(cluster),
    )


@router.post("/description", response_model=DescriptionResponse)
async def draft_description(
    body: DescriptionRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    """Gemini: 出品の説明文を下書きする"""
    faculty = await db.get(Faculty, body.target_faculty_id) if body.target_faculty_id else None
    try:
        text = await gemini.draft_description(
            body.title, body.category, CONDITION_LABELS[body.item_condition], faculty.name if faculty else None
        )
    except gemini.GeminiUnavailable as error:
        raise HTTPException(503, f"AIで下書きを作れませんでした（{error.reason}）。時間をおいてもう一度お試しください")
    return DescriptionResponse(description=text)


async def on_sale_candidates(user: User, db: AsyncSession, exclude_item_id: int | None = None) -> list[Item]:
    """自分の大学で出品中、セットに入っていない、自分以外の出品"""
    query = select(Item).where(
        Item.university_id == user.university_id,
        Item.status == "on_sale",
        Item.seller_id != user.id,
        ~in_active_bundle(Item.id),
    )
    if exclude_item_id is not None:
        query = query.where(Item.id != exclude_item_id)
    query = query.order_by(Item.created_at.desc()).limit(CANDIDATE_LIMIT)
    return list((await db.scalars(query)).all())


def rank(seeds: list[Item], candidates: list[Item], limit: int) -> list[tuple[Item, Item]]:
    """教師なし学習の特徴で、seeds のどれかに似ている候補を似ている順に返す（候補, 一番似ていたseed）"""
    scores = ml.similarity([(s.title, s.category) for s in seeds], [(c.title, c.category) for c in candidates])
    ranked = []
    for j, candidate in enumerate(candidates):
        best = max(
            range(len(seeds)),
            key=lambda i: scores[i, j] + SAME_GROUP_BONUS * (seeds[i].cluster_id == candidate.cluster_id),
        )
        score = scores[best, j] + SAME_GROUP_BONUS * (seeds[best].cluster_id == candidate.cluster_id)
        if score >= MIN_SIMILARITY:
            ranked.append((score, candidate, seeds[best]))
    ranked.sort(key=lambda r: r[0], reverse=True)
    return [(candidate, seed) for _, candidate, seed in ranked[:limit]]


@router.get("/items/{item_id}/similar", response_model=list[ItemResponse])
async def similar_items(item_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """この商品に似ている出品中の商品"""
    item = await db.get(Item, item_id)
    if item is None or item.university_id != user.university_id:
        raise HTTPException(404, "商品が見つかりません")
    candidates = await on_sale_candidates(user, db, exclude_item_id=item.id)
    return [candidate for candidate, _ in rank([item], candidates, limit=4)]


@router.get("/recommendations", response_model=list[Recommendation])
async def recommendations(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """あなたへのおすすめ: 買った物に似ている物。まだ何も買っていなければ自分の学部向けの新着"""
    bought_ids = select(Order.item_id).where(Order.buyer_id == user.id, Order.status != "cancelled")
    bundle_item_ids = select(BundleItem.item_id).where(
        BundleItem.bundle_id.in_(
            select(Order.bundle_id).where(Order.buyer_id == user.id, Order.status != "cancelled")
        )
    )
    seeds = list(
        (await db.scalars(select(Item).where(or_(Item.id.in_(bought_ids), Item.id.in_(bundle_item_ids))).limit(20))).all()
    )
    candidates = await on_sale_candidates(user, db)

    results: list[Recommendation] = []
    if seeds:
        for candidate, seed in rank(seeds, candidates, limit=6):
            results.append(Recommendation(item=ItemResponse.model_validate(candidate), reason=f"「{seed.title}」を買ったあなたに"))
    if len(results) < 6 and user.faculty_id is not None:
        shown = {r.item.id for r in results}
        for candidate in candidates:
            if len(results) >= 6:
                break
            if candidate.id not in shown and candidate.target_faculty_id == user.faculty_id:
                results.append(Recommendation(item=ItemResponse.model_validate(candidate), reason="あなたの学部向け"))
    return results
