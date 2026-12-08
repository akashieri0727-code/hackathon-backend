from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth import FirebaseUser, get_firebase_user
from api.database import get_db
from api.models import User


async def get_current_user(
    firebase_user: FirebaseUser = Depends(get_firebase_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    """ログイン済みで、プロフィール登録も済んでいるユーザー"""
    user = await db.scalar(select(User).where(User.firebase_uid == firebase_user.uid))
    if user is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "プロフィールを登録してください")
    return user
