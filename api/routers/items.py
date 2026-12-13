from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api import ml
from api.database import get_db
from api.deps import get_current_user
from api.models import Bundle, BundleItem, Faculty, Item, Order, User
from api.schemas import HistoryEntry, ItemCreate, ItemDetail, ItemResponse, SellerResponse

router = APIRouter(prefix="/items", tags=["items"])

# 引き継ぎ履歴をさかのぼる上限（循環していても止まるように）
MAX_HISTORY = 10


def in_active_bundle(item_id_column):
    """出品中のセットに入っている商品は、単品では買えない"""
    return exists().where(
        BundleItem.item_id == item_id_column,
        BundleItem.bundle_id == Bundle.id,
        Bundle.status == "on_sale",
    )


async def check_faculty(faculty_id: int | None, university_id: int, db: AsyncSession) -> None:
    if faculty_id is None:
        return
    faculty = await db.get(Faculty, faculty_id)
    if faculty is None or faculty.university_id != university_id:
        raise HTTPException(422, "学部が見つかりません")


async def bought_by(item_id: int, user_id: int, db: AsyncSession) -> bool:
    """その商品を（単品かセットで）買って、受け取りまで済ませたか"""
    query = select(Order.id).where(
        Order.buyer_id == user_id,
        Order.status == "completed",
        or_(
            Order.item_id == item_id,
            Order.bundle_id.in_(select(BundleItem.bundle_id).where(BundleItem.item_id == item_id)),
        ),
    )
    return await db.scalar(query.limit(1)) is not None


@router.get("", response_model=list[ItemResponse])
async def list_items(
    faculty_id: int | None = None,
    category: str | None = None,
    q: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """自分の大学の出品中の商品。学部で絞ると「全学部向け」の商品も含める"""
    query = select(Item).where(
        Item.university_id == user.university_id,
        Item.status == "on_sale",
        ~in_active_bundle(Item.id),
    )
    if faculty_id is not None:
        query = query.where(or_(Item.target_faculty_id == faculty_id, Item.target_faculty_id.is_(None)))
    if category:
        query = query.where(Item.category == category)
    if q:
        query = query.where(or_(Item.title.contains(q, autoescape=True), Item.description.contains(q, autoescape=True)))
    query = query.order_by(Item.created_at.desc(), Item.id.desc()).limit(100)
    return (await db.scalars(query)).all()


@router.get("/{item_id}", response_model=ItemDetail)
async def get_item(item_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    item = await db.get(Item, item_id)
    if item is None or item.university_id != user.university_id:
        raise HTTPException(404, "商品が見つかりません")
    seller = await db.get(User, item.seller_id)

    history: list[HistoryEntry] = []
    previous_id = item.previous_item_id
    while previous_id is not None and len(history) < MAX_HISTORY:
        previous = await db.get(Item, previous_id)
        if previous is None:
            break
        previous_seller = await db.get(User, previous.seller_id)
        history.append(
            HistoryEntry(
                item_id=previous.id,
                seller_faculty_id=previous_seller.faculty_id,
                seller_grade=previous_seller.grade,
                created_at=previous.created_at,
            )
        )
        previous_id = previous.previous_item_id

    return ItemDetail(
        **ItemResponse.model_validate(item).model_dump(),
        seller=SellerResponse.model_validate(seller),
        history=history,
        group_name=ml.group_name(item.cluster_id),
    )


@router.post("", response_model=ItemResponse, status_code=201)
async def create_item(body: ItemCreate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await check_faculty(body.target_faculty_id, user.university_id, db)
    if body.previous_item_id is not None and not await bought_by(body.previous_item_id, user.id, db):
        raise HTTPException(422, "引き継ぎ元には、自分が受け取った商品だけを指定できます")

    item = Item(
        seller_id=user.id,
        university_id=user.university_id,
        # 機械学習: 価格の目安（教師あり）とグループ（教師なし）を出品時に記録する
        predicted_price=ml.predict_price(body.title, body.category, body.item_condition),
        cluster_id=ml.assign_clusters([(body.title, body.category)])[0],
        **body.model_dump(),
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item
