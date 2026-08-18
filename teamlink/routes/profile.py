import re
import uuid
import os
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import User
from auth import get_current_user

# Обрати внимание: префикс уже стоит, поэтому пути пишутся без /api/profile
router = APIRouter(prefix="/api/profile", tags=["profile"])
USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{3,32}$")
AVATAR_DIR = "static/avatars"


@router.get("/id/{user_id}")
async def get_profile_by_id(user_id: int, db: AsyncSession = Depends(get_db)):
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(404, "User not found")
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "avatar_url": user.avatar_url,
        "bio": user.bio,
    }


@router.get("/{username}")
async def get_profile(username: str, db: AsyncSession = Depends(get_db)):
    user = (await db.execute(select(User).where(User.username == username))).scalar_one_or_none()
    if not user:
        raise HTTPException(404, "User not found")
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "avatar_url": user.avatar_url,
        "bio": user.bio,
    }


# ==========================================
# ОБЪЕДИНЕННЫЙ МАРШРУТ (Текст + Аватарка)
# ==========================================
@router.post("/update")
async def update_profile(
        display_name: Optional[str] = Form(None),
        username: Optional[str] = Form(None),
        bio: Optional[str] = Form(None),
        avatar: Optional[UploadFile] = File(None),
        db: AsyncSession = Depends(get_db),
        user: User = Depends(get_current_user),
):
    # 1. Обновляем текстовые данные
    if username and username != user.username:
        if not USERNAME_RE.match(username):
            raise HTTPException(400, "Invalid username format")
        exists = (await db.execute(select(User).where(User.username == username))).scalar_one_or_none()
        if exists:
            raise HTTPException(409, "Username already taken")
        user.username = username

    if display_name:
        user.display_name = display_name[:64]

    if bio is not None:
        user.bio = bio[:500]

    # 2. Обрабатываем аватарку, если она прикреплена
    if avatar:
        if avatar.content_type not in ("image/png", "image/jpeg", "image/webp"):
            raise HTTPException(400, "Unsupported image type")

        ext = avatar.filename.rsplit(".", 1)[-1]
        # Генерируем уникальное имя файла, чтобы избежать проблем с кэшем браузера
        fname = f"user_{user.id}_{uuid.uuid4().hex[:8]}.{ext}"
        path = os.path.join(AVATAR_DIR, fname)

        content = await avatar.read()
        if len(content) > 5 * 1024 * 1024:
            raise HTTPException(400, "File too large (max 5MB)")

        with open(path, "wb") as f:
            f.write(content)

        user.avatar_url = f"/{path}"

    await db.commit()

    return {
        "status": "success",
        "message": "Профиль успешно обновлен",
        "new_avatar_url": user.avatar_url
    }