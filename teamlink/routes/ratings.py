from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from database import get_db
from models import Rating, User
from auth import get_current_user

router = APIRouter(prefix="/api/ratings", tags=["ratings"])


class RatingIn(BaseModel):
    target_id: int
    score: int = Field(ge=1, le=5)
    review_text: str = Field(default="", max_length=1000)


@router.post("")
async def rate_user(payload: RatingIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    if payload.target_id == user.id:
        raise HTTPException(400, "Cannot rate yourself")
    existing = (await db.execute(
        select(Rating).where(Rating.author_id == user.id, Rating.target_id == payload.target_id)
    )).scalar_one_or_none()
    if existing:
        existing.score = payload.score
        existing.review_text = payload.review_text
    else:
        db.add(Rating(author_id=user.id, target_id=payload.target_id,
                       score=payload.score, review_text=payload.review_text))
    await db.commit()
    return {"ok": True}


@router.get("/{user_id}")
async def get_ratings(user_id: int, db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(
        select(Rating).where(Rating.target_id == user_id).order_by(Rating.created_at.desc())
    )).scalars().all()
    avg = (await db.execute(
        select(func.avg(Rating.score), func.count(Rating.id)).where(Rating.target_id == user_id)
    )).first()
    return {
        "average": round(avg[0], 2) if avg[0] else 0,
        "count": avg[1],
        "reviews": [
            {
                "author_id": r.author_id,
                "score": r.score,
                "text": r.review_text,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }
