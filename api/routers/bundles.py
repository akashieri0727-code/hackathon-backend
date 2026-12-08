from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.deps import get_current_user
from api.models import Bundle, BundleItem, Item, User
from api.routers.items import check_faculty, in_active_bundle
from api.schemas import BundleCreate, BundleDetail, BundleResponse, ItemResponse

router = APIRouter(prefix="/bundles", tags=["bundles"])


async def bundle_items(bundle_id: int, db: AsyncSession) -> list[Item]:
    query = select(Item).join(BundleItem, BundleItem.item_id == Item.id).where(BundleItem.bundle_id == bundle_id)
    return list((await db.scalars(query.order_by(Item.id))).all())


def to_detail(bundle: Bundle, items: list[Item]) -> BundleDetail:
    return BundleDetail(
        **BundleResponse.model_validate(bundle).model_dump(),
        items=[ItemResponse.model_validate(i) for i in items],
        items_total=sum(i.price for i in items),
    )


@router.get("", response_model=list[BundleResponse])
async def list_bundles(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    query = (
        select(Bundle)
        .where(Bundle.university_id == user.university_id, Bundle.status == "on_sale")
        .order_by(Bundle.created_at.desc(), Bundle.id.desc())
        .limit(100)
    )
    return (await db.scalars(query)).all()


@router.get("/{bundle_id}", response_model=BundleDetail)
async def get_bundle(bundle_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    bundle = await db.get(Bundle, bundle_id)
    if bundle is None or bundle.university_id != user.university_id:
        raise HTTPException(404, "セットが見つかりません")
    return to_detail(bundle, await bundle_items(bundle.id, db))


@router.post("", response_model=BundleDetail, status_code=201)
async def create_bundle(body: BundleCreate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await check_faculty(body.target_faculty_id, user.university_id, db)

    item_ids = set(body.item_ids)
    if len(item_ids) < 2:
        raise HTTPException(422, "セットには2つ以上の商品を入れてください")
    query = select(Item).where(
        Item.id.in_(item_ids),
        Item.seller_id == user.id,
        Item.status == "on_sale",
        ~in_active_bundle(Item.id),
    )
    items = list((await db.scalars(query)).all())
    if len(items) != len(item_ids):
        raise HTTPException(422, "自分が出品中で、ほかのセットに入っていない商品だけをまとめられます")

    bundle = Bundle(
        seller_id=user.id,
        university_id=user.university_id,
        **body.model_dump(exclude={"item_ids"}),
    )
    db.add(bundle)
    await db.flush()
    db.add_all(BundleItem(bundle_id=bundle.id, item_id=i.id) for i in items)
    await db.commit()
    await db.refresh(bundle)
    return to_detail(bundle, sorted(items, key=lambda i: i.id))
