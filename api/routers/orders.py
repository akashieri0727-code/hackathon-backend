from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.deps import get_current_user
from api.models import Bundle, BundleItem, Item, Order, Spot, User, utcnow
from api.routers.items import in_active_bundle
from api.schemas import OrderCreate, OrderResponse, OrderUpdate

router = APIRouter(prefix="/orders", tags=["orders"])


async def set_bundle_items_status(bundle_id: int, status: str, db: AsyncSession) -> None:
    item_ids = select(BundleItem.item_id).where(BundleItem.bundle_id == bundle_id)
    await db.execute(update(Item).where(Item.id.in_(item_ids)).values(status=status))


@router.post("", response_model=OrderResponse, status_code=201)
async def create_order(body: OrderCreate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """購入（決済はしない）。受け渡しのスポットと日時を決めて予約する"""
    spot = await db.get(Spot, body.spot_id)
    if spot is None or spot.university_id != user.university_id:
        raise HTTPException(422, "受け渡しスポットが見つかりません")

    handover_at = body.handover_at
    if handover_at.tzinfo is not None:
        handover_at = handover_at.astimezone(timezone.utc).replace(tzinfo=None)
    if handover_at <= utcnow():
        raise HTTPException(422, "受け渡し日時は今より後にしてください")

    # 同時に2人が買えないよう、対象の行をロックしてから状態を確かめる（MySQL の SELECT ... FOR UPDATE）
    if body.item_id is not None:
        target = await db.scalar(
            select(Item).where(Item.id == body.item_id, ~in_active_bundle(Item.id)).with_for_update()
        )
        not_found = "商品が見つかりません"
    else:
        target = await db.scalar(select(Bundle).where(Bundle.id == body.bundle_id).with_for_update())
        not_found = "セットが見つかりません"

    if target is None or target.university_id != user.university_id:
        raise HTTPException(404, not_found)
    if target.seller_id == user.id:
        raise HTTPException(422, "自分の出品は買えません")
    if target.status != "on_sale":
        raise HTTPException(409, "すでに売り切れています")

    target.status = "sold"
    if body.bundle_id is not None:
        await set_bundle_items_status(target.id, "sold", db)

    order = Order(
        buyer_id=user.id,
        seller_id=target.seller_id,
        item_id=body.item_id,
        bundle_id=body.bundle_id,
        price=target.price,
        spot_id=spot.id,
        handover_at=handover_at,
    )
    db.add(order)
    await db.commit()
    await db.refresh(order)
    return order


@router.patch("/{order_id}", response_model=OrderResponse)
async def update_order(
    order_id: int,
    body: OrderUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """受け渡し完了（買い手が受け取ったら押す）か、取り消し（どちらからでも）"""
    order = await db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None or user.id not in (order.buyer_id, order.seller_id):
        raise HTTPException(404, "取引が見つかりません")
    if order.status != "reserved":
        raise HTTPException(409, "この取引はもう終わっています")

    if body.status == "completed":
        if user.id != order.buyer_id:
            raise HTTPException(403, "受け取り完了は買い手が押してください")
        order.status = "completed"
        order.completed_at = utcnow()
    else:
        order.status = "cancelled"
        # 取り消したら、また出品中に戻す
        if order.item_id is not None:
            await db.execute(update(Item).where(Item.id == order.item_id).values(status="on_sale"))
        else:
            await db.execute(update(Bundle).where(Bundle.id == order.bundle_id).values(status="on_sale"))
            await set_bundle_items_status(order.bundle_id, "on_sale", db)

    await db.commit()
    await db.refresh(order)
    return order
