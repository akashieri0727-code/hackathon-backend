import os

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth import FirebaseUser, get_firebase_user
from api.database import get_db
from api.deps import get_current_user
from api.models import Faculty, Item, Order, Spot, University, User
from api.schemas import (
    CampusMapResponse,
    CampusMapSpot,
    ItemResponse,
    OrderResponse,
    ProfileCreate,
    ProfileResponse,
)

router = APIRouter(prefix="/users/me", tags=["users"])


def is_university_email(email: str, domain: str) -> bool:
    """example@u-tokyo.ac.jp も example@g.ecc.u-tokyo.ac.jp も東大のメールとして扱う"""
    email_domain = email.lower().rsplit("@", 1)[-1]
    domain = domain.lower()
    return email_domain == domain or email_domain.endswith("." + domain)


def university_email_required() -> bool:
    # 審査員など大学メールを持たない人に試してもらうときだけ 0 にする
    return os.getenv("REQUIRE_UNIVERSITY_EMAIL", "1") != "0"


@router.post("", response_model=ProfileResponse, status_code=201)
async def create_profile(
    body: ProfileCreate,
    firebase_user: FirebaseUser = Depends(get_firebase_user),
    db: AsyncSession = Depends(get_db),
):
    if await db.scalar(select(User).where(User.firebase_uid == firebase_user.uid)):
        raise HTTPException(409, "プロフィールは登録済みです")

    university = await db.get(University, body.university_id)
    if university is None:
        raise HTTPException(422, "大学が見つかりません")
    if body.faculty_id is not None:
        faculty = await db.get(Faculty, body.faculty_id)
        if faculty is None or faculty.university_id != university.id:
            raise HTTPException(422, "学部が見つかりません")

    if university_email_required():
        if not is_university_email(firebase_user.email, university.email_domain):
            raise HTTPException(403, f"{university.name}のメールアドレスで登録してください")
        if not firebase_user.email_verified:
            raise HTTPException(403, "メールアドレスの確認を済ませてください")

    user = User(firebase_uid=firebase_user.uid, email=firebase_user.email, **body.model_dump())
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@router.get("", response_model=ProfileResponse)
async def get_profile(user: User = Depends(get_current_user)):
    return user


@router.get("/items", response_model=list[ItemResponse])
async def list_my_items(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    query = select(Item).where(Item.seller_id == user.id).order_by(Item.created_at.desc(), Item.id.desc())
    return (await db.scalars(query)).all()


@router.get("/orders", response_model=list[OrderResponse])
async def list_my_orders(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """自分が買った取引と、自分の出品が買われた取引"""
    query = (
        select(Order)
        .where(or_(Order.buyer_id == user.id, Order.seller_id == user.id))
        .order_by(Order.created_at.desc(), Order.id.desc())
    )
    return (await db.scalars(query)).all()


@router.get("/campus-map", response_model=CampusMapResponse)
async def get_campus_map(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """キャンパス図鑑: 自分が買い手か売り手として受け渡しを完了したスポット"""
    completed = (
        select(Order.spot_id, func.min(Order.completed_at).label("first_completed_at"))
        .where(Order.status == "completed")
        .where(or_(Order.buyer_id == user.id, Order.seller_id == user.id))
        .group_by(Order.spot_id)
        .subquery()
    )
    query = (
        select(Spot, completed.c.first_completed_at)
        .outerjoin(completed, completed.c.spot_id == Spot.id)
        .where(Spot.university_id == user.university_id)
        .order_by(Spot.id)
    )
    rows = (await db.execute(query)).all()

    spots = [
        CampusMapSpot(
            id=spot.id,
            campus=spot.campus,
            name=spot.name,
            description=spot.description,
            completed=first_completed_at is not None,
            first_completed_at=first_completed_at,
        )
        for spot, first_completed_at in rows
    ]
    completed_count = sum(s.completed for s in spots)
    return CampusMapResponse(
        spots=spots,
        completed_count=completed_count,
        total_count=len(spots),
        completion_rate=completed_count / len(spots) if spots else 0.0,
    )
