"""ログインしなくても見られる情報（大学・学部・スポット）"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.models import Faculty, Spot, University
from api.schemas import FacultyResponse, SpotResponse, UniversityResponse

router = APIRouter(prefix="/universities", tags=["universities"])


async def get_university_or_404(university_id: int, db: AsyncSession) -> University:
    university = await db.get(University, university_id)
    if university is None:
        raise HTTPException(404, "大学が見つかりません")
    return university


@router.get("", response_model=list[UniversityResponse])
async def list_universities(db: AsyncSession = Depends(get_db)):
    return (await db.scalars(select(University).order_by(University.id))).all()


@router.get("/{university_id}/faculties", response_model=list[FacultyResponse])
async def list_faculties(university_id: int, db: AsyncSession = Depends(get_db)):
    await get_university_or_404(university_id, db)
    query = select(Faculty).where(Faculty.university_id == university_id).order_by(Faculty.id)
    return (await db.scalars(query)).all()


@router.get("/{university_id}/spots", response_model=list[SpotResponse])
async def list_spots(university_id: int, db: AsyncSession = Depends(get_db)):
    await get_university_or_404(university_id, db)
    query = select(Spot).where(Spot.university_id == university_id).order_by(Spot.id)
    return (await db.scalars(query)).all()
