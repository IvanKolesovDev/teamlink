#!/usr/bin/env python3
"""
builder.py — генератор проекта TeamLink (FastAPI + Vanilla JS)
Запуск: python builder.py
"""

import os
from pathlib import Path

ROOT = Path(__file__).parent / "teamlink"

FILES: dict[str, str] = {}

# ============================================================
# requirements.txt
# ============================================================
FILES["requirements.txt"] = """fastapi
uvicorn[standard]
sqlalchemy>=2.0
aiosqlite
python-jose[cryptography]
passlib[bcrypt]
python-multipart
jinja2
"""

# ============================================================
# database.py
# ============================================================
FILES["database.py"] = '''from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


engine = create_async_engine("sqlite+aiosqlite:///./app.db", echo=False)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncSession:
    async with SessionLocal() as session:
        yield session
'''

# ============================================================
# models.py
# ============================================================
FILES["models.py"] = '''from datetime import datetime
from sqlalchemy import String, Integer, Text, ForeignKey, DateTime, UniqueConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from database import Base


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    avatar_url: Mapped[str] = mapped_column(String(255), default="/static/avatars/default.png")
    bio: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    ratings_received: Mapped[list["Rating"]] = relationship(
        foreign_keys="Rating.target_id", back_populates="target"
    )
    ratings_given: Mapped[list["Rating"]] = relationship(
        foreign_keys="Rating.author_id", back_populates="author"
    )


class Game(Base):
    __tablename__ = "games"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(64))


class Rating(Base):
    __tablename__ = "ratings"
    id: Mapped[int] = mapped_column(primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    target_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    score: Mapped[int] = mapped_column(Integer)
    review_text: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    author: Mapped["User"] = relationship(foreign_keys=[author_id], back_populates="ratings_given")
    target: Mapped["User"] = relationship(foreign_keys=[target_id], back_populates="ratings_received")

    __table_args__ = (UniqueConstraint("author_id", "target_id", name="uq_author_target"),)


class GameChatMessage(Base):
    __tablename__ = "game_chat_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class DirectMessage(Base):
    __tablename__ = "direct_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    receiver_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    text: Mapped[str] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    __table_args__ = (Index("ix_dm_pair", "sender_id", "receiver_id"),)
'''

# ============================================================
# auth.py
# ============================================================
FILES["auth.py"] = '''import os
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db, SessionLocal
from models import User

SECRET_KEY = os.getenv("JWT_SECRET", "CHANGE_ME_IN_PROD_" + os.urandom(16).hex())
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

router = APIRouter(prefix="/api/auth", tags=["auth"])


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


async def _get_user_by_id(db: AsyncSession, user_id: int) -> User | None:
    return (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str | None = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = await _get_user_by_id(db, int(user_id))
    if user is None:
        raise credentials_exception
    return user


async def decode_ws_token(token: str) -> User | None:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str | None = payload.get("sub")
        if user_id is None:
            return None
    except JWTError:
        return None

    async with SessionLocal() as db:
        return await _get_user_by_id(db, int(user_id))


class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_]+$")
    display_name: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=6, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


@router.post("/register", response_model=TokenOut)
async def register(payload: RegisterIn, db: AsyncSession = Depends(get_db)):
    existing = (await db.execute(select(User).where(User.username == payload.username))).scalar_one_or_none()
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Username already taken")

    user = User(
        username=payload.username,
        display_name=payload.display_name,
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    token = create_access_token({"sub": str(user.id)})
    return TokenOut(access_token=token)


@router.post("/login", response_model=TokenOut)
async def login(form_data: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)):
    user = (await db.execute(select(User).where(User.username == form_data.username))).scalar_one_or_none()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token({"sub": str(user.id)})
    return TokenOut(access_token=token)


@router.get("/me")
async def read_me(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "avatar_url": user.avatar_url,
        "bio": user.bio,
    }
'''

# ============================================================
# routes/__init__.py
# ============================================================
FILES["routes/__init__.py"] = ""

# ============================================================
# routes/profile.py
# ============================================================
FILES["routes/profile.py"] = '''import re
import uuid
import os

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import User
from auth import get_current_user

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


@router.patch("/me")
async def update_profile(
    display_name: str | None = Form(None),
    username: str | None = Form(None),
    bio: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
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
    await db.commit()
    return {"ok": True}


@router.post("/me/avatar")
async def upload_avatar(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if file.content_type not in ("image/png", "image/jpeg", "image/webp"):
        raise HTTPException(400, "Unsupported image type")
    ext = file.filename.rsplit(".", 1)[-1]
    fname = f"{uuid.uuid4().hex}.{ext}"
    path = os.path.join(AVATAR_DIR, fname)
    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(400, "File too large (max 5MB)")
    with open(path, "wb") as f:
        f.write(content)
    user.avatar_url = f"/{path}"
    await db.commit()
    return {"avatar_url": user.avatar_url}
'''

# ============================================================
# routes/ratings.py
# ============================================================
FILES["routes/ratings.py"] = '''from fastapi import APIRouter, Depends, HTTPException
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
'''

# ============================================================
# ws_manager.py
# ============================================================
FILES["ws_manager.py"] = '''from fastapi import WebSocket
from collections import defaultdict


class ConnectionManager:
    def __init__(self):
        self.game_rooms: dict[int, set[WebSocket]] = defaultdict(set)
        self.dm_sockets: dict[int, set[WebSocket]] = defaultdict(set)

    async def join_game(self, game_id: int, ws: WebSocket):
        await ws.accept()
        self.game_rooms[game_id].add(ws)

    def leave_game(self, game_id: int, ws: WebSocket):
        self.game_rooms[game_id].discard(ws)

    async def broadcast_game(self, game_id: int, data: dict):
        dead = []
        for conn in self.game_rooms[game_id]:
            try:
                await conn.send_json(data)
            except Exception:
                dead.append(conn)
        for d in dead:
            self.game_rooms[game_id].discard(d)

    async def connect_dm(self, user_id: int, ws: WebSocket):
        await ws.accept()
        self.dm_sockets[user_id].add(ws)

    def disconnect_dm(self, user_id: int, ws: WebSocket):
        self.dm_sockets[user_id].discard(ws)

    async def send_dm(self, user_id: int, data: dict):
        dead = []
        for conn in self.dm_sockets.get(user_id, ()):
            try:
                await conn.send_json(data)
            except Exception:
                dead.append(conn)
        for d in dead:
            self.dm_sockets[user_id].discard(d)


manager = ConnectionManager()
'''

# ============================================================
# routes/ws.py
# ============================================================
FILES["routes/ws.py"] = '''from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query

from database import SessionLocal
from models import GameChatMessage, DirectMessage
from ws_manager import manager
from auth import decode_ws_token

router = APIRouter()


@router.websocket("/ws/game/{game_id}")
async def game_chat_ws(websocket: WebSocket, game_id: int, token: str = Query(...)):
    user = await decode_ws_token(token)
    if not user:
        await websocket.close(code=4001)
        return
    await manager.join_game(game_id, websocket)
    try:
        while True:
            raw = await websocket.receive_json()
            text = raw.get("text", "").strip()[:2000]
            if not text:
                continue
            async with SessionLocal() as db:
                msg = GameChatMessage(game_id=game_id, author_id=user.id, text=text)
                db.add(msg)
                await db.commit()
                await db.refresh(msg)
            await manager.broadcast_lobby(game_id, {
                "type": "message",
                "id": msg.id,
                "author_id": user.id,
                "author": user.display_name,
                "avatar": user.avatar_url,
                "text": text,
                "created_at": msg.created_at.isoformat(),
            })
    except WebSocketDisconnect:
        manager.leave_game(game_id, websocket)


@router.websocket("/ws/dm")
async def dm_ws(websocket: WebSocket, token: str = Query(...)):
    user = await decode_ws_token(token)
    if not user:
        await websocket.close(code=4001)
        return
    await manager.connect_dm(user.id, websocket)
    try:
        while True:
            raw = await websocket.receive_json()
            receiver_id = raw.get("receiver_id")
            text = raw.get("text", "").strip()[:2000]
            if not (receiver_id and text):
                continue
            async with SessionLocal() as db:
                msg = DirectMessage(sender_id=user.id, receiver_id=receiver_id, text=text)
                db.add(msg)
                await db.commit()
                await db.refresh(msg)
            payload = {
                "type": "dm",
                "id": msg.id,
                "sender_id": user.id,
                "receiver_id": receiver_id,
                "text": text,
                "created_at": msg.created_at.isoformat(),
            }
            await manager.send_dm(receiver_id, payload)
            await manager.send_dm(user.id, payload)
    except WebSocketDisconnect:
        manager.disconnect_lobby(user.id, websocket)
'''

# ============================================================
# main.py
# ============================================================
FILES["main.py"] = '''import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse

from database import engine, Base
from routes.profile import router as profile_router
from routes.ratings import router as ratings_router
from routes.ws import router as ws_router
from auth import router as auth_router

AVATAR_DIR = "static/avatars"


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs(AVATAR_DIR, exist_ok=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


app = FastAPI(title="TeamLink API", lifespan=lifespan)
templates = Jinja2Templates(directory="templates")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="static"), name="static")

app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(ratings_router)
app.include_router(ws_router)


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/user/{username}", response_class=HTMLResponse)
async def user_profile_page(request: Request, username: str):
    return templates.TemplateResponse("public_profile.html", {"request": request})


@app.get("/profile", response_class=HTMLResponse)
async def own_profile_page(request: Request):
    return templates.TemplateResponse("profile.html", {"request": request})


@app.get("/game/{game_id}", response_class=HTMLResponse)
async def game_chat_page(request: Request, game_id: str):
    return templates.TemplateResponse("game_chat.html", {"request": request})


@app.get("/dm/{user_id}", response_class=HTMLResponse)
async def dm_page(request: Request, user_id: int):
    return templates.TemplateResponse("dm.html", {"request": request})


@app.get("/health")
async def health():
    return {"status": "ok"}
'''

# ============================================================
# templates/index.html
# ============================================================
FILES["templates/index.html"] = '''<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>TEAMLINK — Найди свою команду</title>
<script src="https://cdn.tailwindcss.com"></script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Archivo+Black&family=Inter:wght@400;500;600;700;900&display=swap" rel="stylesheet">
<style>
  :root{
    --bg:#000000;
    --panel:#0a0a0b;
    --line:#1c1c1f;
    --acid:#d7ff3d;
    --text:#f4f4f5;
    --muted:#6b6b70;
  }
  *{box-sizing:border-box;}
  body{background:var(--bg);font-family:'Inter',sans-serif;}
  .font-display{font-family:'Archivo Black',sans-serif;}
  ::selection{background:var(--acid);color:#000;}
  .hairline{border-color:var(--line);}
  .glow-text{text-shadow:0 0 30px rgba(215,255,61,0.35);}
  .btn-acid{background:var(--acid);color:#000;transition:all .18s ease;}
  .btn-acid:hover{background:#000;color:var(--acid);box-shadow:inset 0 0 0 1.5px var(--acid), 0 0 24px rgba(215,255,61,0.35);}
  .rank-card{background:var(--panel);border:1px solid var(--line);transition:border-color .2s ease, transform .2s ease;}
  .rank-card:hover{border-color:#3a3a3f;transform:translateY(-3px);}
  .rank-num{font-family:'Archivo Black',sans-serif;-webkit-text-stroke:1px var(--line);color:transparent;}
  .rank-card:hover .rank-num{-webkit-text-stroke:1px var(--acid);}
  .search-input::placeholder{color:#5a5a5f;}
  .marquee-track{display:flex;width:max-content;animation:scroll 26s linear infinite;}
  @keyframes scroll{from{transform:translateX(0);}to{transform:translateX(-50%);}}
  @media (prefers-reduced-motion: reduce){.marquee-track{animation:none;}}
</style>
</head>
<body class="min-h-screen text-[var(--text)]">

<header class="sticky top-0 z-50 bg-black/90 backdrop-blur border-b hairline">
  <div class="max-w-7xl mx-auto px-5 md:px-8 h-16 flex items-center justify-between gap-4">
    <a href="/" class="font-display text-lg md:text-xl tracking-tight flex items-center gap-2 shrink-0">
      <span class="w-2.5 h-2.5 bg-[var(--acid)] inline-block"></span>
      TEAMLINK
    </a>
    <div class="hidden md:flex flex-1 max-w-md relative">
      <input type="text" placeholder="Поиск по нику или игре..."
        class="search-input w-full bg-[var(--panel)] border hairline text-sm px-4 py-2.5 pl-10 outline-none focus:border-[var(--acid)] transition-colors" />
      <svg class="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-[var(--muted)]" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
        <circle cx="11" cy="11" r="7"></circle><path d="M21 21l-4.35-4.35"></path>
      </svg>
    </div>
    <div class="flex items-center gap-3 shrink-0" id="auth-slot"></div>
  </div>
</header>

<section class="relative border-b hairline overflow-hidden">
  <div class="max-w-7xl mx-auto px-5 md:px-8 pt-20 pb-16 md:pt-28 md:pb-24 relative">
    <p class="font-display text-[11px] tracking-[0.3em] text-[var(--acid)] mb-5">СЕЙЧАС В СЕТИ: 12 480 ИГРОКОВ</p>
    <h1 class="font-display uppercase leading-[0.92] text-[13vw] sm:text-6xl md:text-7xl lg:text-8xl glow-text max-w-4xl">
      Соло — это
      <span class="block text-[var(--acid)]">не вариант.</span>
    </h1>
    <p class="mt-6 max-w-lg text-[var(--muted)] text-base md:text-lg font-medium">
      Находи тиммейтов по игре, рангу и стилю игры.
    </p>
    <div class="mt-10 max-w-xl">
      <div class="flex flex-col sm:flex-row gap-3 bg-[var(--panel)] border hairline p-2">
        <input type="text" placeholder="Введи игру: Valorant, CS2, Dota 2..."
          class="search-input flex-1 bg-transparent px-4 py-3.5 text-sm md:text-base outline-none" />
        <button class="btn-acid font-display text-sm px-8 py-3.5 whitespace-nowrap">НАЙТИ ТИМУ →</button>
      </div>
    </div>
  </div>
  <div class="border-t hairline overflow-hidden py-3 bg-[var(--panel)]">
    <div class="marquee-track font-display text-xs tracking-[0.25em] text-[var(--muted)]">
      <span class="px-6">RANKED UP</span><span class="px-6 text-[var(--acid)]">•</span>
      <span class="px-6">НАЙДИ ДУО</span><span class="px-6 text-[var(--acid)]">•</span>
      <span class="px-6">СОБЕРИ СКВАД</span><span class="px-6 text-[var(--acid)]">•</span>
      <span class="px-6">ЧЕСТНЫЕ ОТЗЫВЫ</span><span class="px-6 text-[var(--acid)]">•</span>
    </div>
  </div>
</section>

<section class="max-w-7xl mx-auto px-5 md:px-8 py-16 md:py-20">
  <h2 class="font-display uppercase text-3xl md:text-4xl mb-10">Топ игроков</h2>
  <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
    <div class="rank-card p-5 relative">
      <span class="rank-num absolute top-3 right-4 text-5xl select-none">01</span>
      <img src="https://api.dicebear.com/7.x/shapes/svg?seed=vortex&backgroundColor=0a0a0b" class="w-14 h-14 rounded-full border hairline mb-4" alt="">
      <h3 class="font-display text-lg mb-0.5">VORTEX_RAGE</h3>
      <p class="text-xs text-[var(--muted)] mb-4">@vortex_rage</p>
    </div>
  </div>
</section>

<footer class="border-t hairline">
  <div class="max-w-7xl mx-auto px-5 md:px-8 py-8 flex flex-col sm:flex-row items-center justify-between gap-4">
    <span class="font-display text-sm tracking-tight">TEAMLINK</span>
    <p class="text-xs text-[var(--muted)]">© 2026 TEAMLINK.</p>
  </div>
</footer>

<script src="/static/js/auth.js" defer></script>
</body>
</html>
'''

# ============================================================
# templates/profile.html
# ============================================================
FILES["templates/profile.html"] = '''<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Профиль — TEAMLINK</title>
<script src="https://cdn.tailwindcss.com"></script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Archivo+Black&family=Inter:wght@400;500;600;700;900&display=swap" rel="stylesheet">
<style>
  :root{ --bg:#000000; --panel:#0a0a0b; --line:#1c1c1f; --acid:#d7ff3d; --text:#f4f4f5; --muted:#6b6b70; }
  *{box-sizing:border-box;}
  body{background:var(--bg);font-family:'Inter',sans-serif;color:var(--text);}
  .font-display{font-family:'Archivo Black',sans-serif;}
  .hairline{border-color:var(--line);}
  .btn-acid{background:var(--acid);color:#000;transition:all .18s ease;}
  .btn-acid:hover{background:#000;color:var(--acid);box-shadow:inset 0 0 0 1.5px var(--acid), 0 0 24px rgba(215,255,61,0.35);}
  .btn-acid:disabled{opacity:.5;pointer-events:none;}
  .field-input{background:#000;border:1px solid var(--line);transition:border-color .15s ease;}
  .field-input:focus{outline:none;border-color:var(--acid);}
  .avatar-wrap{position:relative;cursor:pointer;}
  .avatar-overlay{position:absolute;inset:0;border-radius:9999px;background:rgba(0,0,0,.6);display:flex;align-items:center;justify-content:center;opacity:0;transition:opacity .15s ease;}
  .avatar-wrap:hover .avatar-overlay{opacity:1;}
</style>
</head>
<body class="min-h-screen">

<header class="sticky top-0 z-50 bg-black/90 backdrop-blur border-b hairline">
  <div class="max-w-5xl mx-auto px-5 md:px-8 h-16 flex items-center">
    <a href="/" class="font-display text-lg tracking-tight flex items-center gap-2">
      <span class="w-2.5 h-2.5 bg-[var(--acid)] inline-block"></span>
      TEAMLINK
    </a>
  </div>
</header>

<main class="max-w-3xl mx-auto px-5 md:px-8 py-14">
  <div id="profile-error" class="hidden text-xs text-red-400 mb-6 border border-red-900 bg-red-950/40 px-4 py-3"></div>
  <section class="bg-[var(--panel)] border hairline p-6 md:p-10">
    <div class="flex flex-col sm:flex-row items-center sm:items-start gap-6 mb-10">
      <div class="avatar-wrap w-24 h-24 shrink-0 rounded-full border hairline overflow-hidden" id="avatar-wrap">
        <img id="avatar-img" src="" alt="Аватар" class="w-full h-full object-cover" />
        <div class="avatar-overlay">
          <span class="font-display text-[10px] tracking-widest text-white text-center px-1">СМЕНИТЬ<br>ФОТО</span>
        </div>
        <input type="file" id="avatar-input" accept="image/png,image/jpeg,image/webp" class="hidden" />
      </div>
      <div class="text-center sm:text-left">
        <h1 id="profile-heading" class="font-display uppercase text-2xl md:text-3xl">—</h1>
        <p id="profile-username" class="text-sm text-[var(--muted)] mt-1">@—</p>
      </div>
    </div>
    <form id="profile-form" class="flex flex-col gap-5">
      <div>
        <label class="block text-[11px] font-display tracking-widest text-[var(--muted)] mb-2">ОТОБРАЖАЕМОЕ ИМЯ</label>
        <input type="text" name="display_name" id="input-display-name" maxlength="64" class="field-input w-full px-4 py-3 text-sm" />
      </div>
      <div>
        <label class="block text-[11px] font-display tracking-widest text-[var(--muted)] mb-2">USERNAME</label>
        <div class="relative">
          <span class="absolute left-4 top-1/2 -translate-y-1/2 text-[var(--muted)] text-sm">@</span>
          <input type="text" name="username" id="input-username" maxlength="32" class="field-input w-full pl-8 pr-4 py-3 text-sm" />
        </div>
      </div>
      <div>
        <label class="block text-[11px] font-display tracking-widest text-[var(--muted)] mb-2">О СЕБЕ</label>
        <textarea name="bio" id="input-bio" rows="4" maxlength="500" class="field-input w-full px-4 py-3 text-sm resize-none"></textarea>
      </div>
      <div id="save-error" class="hidden text-xs text-red-400 border border-red-900 bg-red-950/40 px-4 py-3"></div>
      <div id="save-success" class="hidden text-xs text-[var(--acid)] border border-[#2a3305] bg-[#1a1f03] px-4 py-3"></div>
      <button type="submit" id="save-btn" class="btn-acid font-display text-xs tracking-widest px-6 py-3.5 self-start">СОХРАНИТЬ ИЗМЕНЕНИЯ</button>
    </form>
  </section>
  <section class="grid grid-cols-2 gap-4 mt-6">
    <div class="bg-[var(--panel)] border hairline p-6 text-center">
      <p class="font-display text-3xl text-[var(--acid)]">—</p>
      <p class="text-[11px] font-display tracking-widest text-[var(--muted)] mt-2">СРЕДНИЙ РЕЙТИНГ</p>
    </div>
    <div class="bg-[var(--panel)] border hairline p-6 text-center">
      <p class="font-display text-3xl">—</p>
      <p class="text-[11px] font-display tracking-widest text-[var(--muted)] mt-2">ОТЗЫВОВ</p>
    </div>
  </section>
</main>

<script src="/static/js/profile.js" defer></script>
</body>
</html>
'''

# ============================================================
# templates/public_profile.html
# ============================================================
FILES["templates/public_profile.html"] = '''<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Профиль игрока — TEAMLINK</title>
<script src="https://cdn.tailwindcss.com"></script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Archivo+Black&family=Inter:wght@400;500;600;700;900&display=swap" rel="stylesheet">
<style>
  :root{ --bg:#000000; --panel:#0a0a0b; --line:#1c1c1f; --acid:#d7ff3d; --text:#f4f4f5; --muted:#6b6b70; }
  *{box-sizing:border-box;}
  body{background:var(--bg);font-family:'Inter',sans-serif;color:var(--text);}
  .font-display{font-family:'Archivo Black',sans-serif;}
  .hairline{border-color:var(--line);}
  .btn-acid{background:var(--acid);color:#000;transition:all .18s ease;}
  .btn-acid:hover{background:#000;color:var(--acid);box-shadow:inset 0 0 0 1.5px var(--acid), 0 0 24px rgba(215,255,61,0.35);}
  .btn-acid:disabled{opacity:.5;pointer-events:none;}
  .field-input{background:#000;border:1px solid var(--line);transition:border-color .15s ease;}
  .field-input:focus{outline:none;border-color:var(--acid);}
  .star-btn{color:var(--line);transition:color .12s ease,transform .12s ease;cursor:pointer;}
  .star-btn.active,.star-btn:hover{color:var(--acid);}
  .star-btn:hover{transform:scale(1.1);}
  .review-star{color:var(--acid);}
  .review-star.empty{color:var(--line);}
  .skeleton{background:linear-gradient(90deg,var(--line) 25%,#242428 37%,var(--line) 63%);background-size:400% 100%;animation:sk 1.4s ease infinite;}
  @keyframes sk{0%{background-position:100% 50%}100%{background-position:0 50%}}
</style>
</head>
<body class="min-h-screen">

<header class="sticky top-0 z-50 bg-black/90 backdrop-blur border-b hairline">
  <div class="max-w-4xl mx-auto px-5 md:px-8 h-16 flex items-center">
    <a href="/" class="font-display text-lg tracking-tight flex items-center gap-2">
      <span class="w-2.5 h-2.5 bg-[var(--acid)] inline-block"></span>
      TEAMLINK
    </a>
  </div>
</header>

<main class="max-w-4xl mx-auto px-5 md:px-8 py-14">
  <div id="load-error" class="hidden text-xs text-red-400 mb-6 border border-red-900 bg-red-950/40 px-4 py-3"></div>

  <section id="profile-header" class="bg-[var(--panel)] border hairline p-6 md:p-10 flex flex-col sm:flex-row gap-6 items-center sm:items-start text-center sm:text-left">
    <img id="avatar-img" src="" alt="" class="w-24 h-24 rounded-full border hairline object-cover shrink-0 skeleton" />
    <div class="flex-1">
      <h1 id="display-name" class="font-display uppercase text-2xl md:text-3xl skeleton h-8 w-48 rounded"></h1>
      <p id="username-label" class="text-sm text-[var(--muted)] mt-2">@—</p>
      <p id="bio-text" class="text-sm text-[var(--text)] mt-4 max-w-xl leading-relaxed"></p>
    </div>
  </section>

  <section class="grid grid-cols-2 gap-4 mt-6">
    <div class="bg-[var(--panel)] border hairline p-6 text-center">
      <p id="stat-average" class="font-display text-4xl text-[var(--acid)]">—</p>
      <p class="text-[11px] font-display tracking-widest text-[var(--muted)] mt-2">СРЕДНИЙ РЕЙТИНГ</p>
    </div>
    <div class="bg-[var(--panel)] border hairline p-6 text-center">
      <p id="stat-count" class="font-display text-4xl">—</p>
      <p class="text-[11px] font-display tracking-widest text-[var(--muted)] mt-2">ОТЗЫВОВ</p>
    </div>
  </section>

  <section id="review-form-section" class="bg-[var(--panel)] border hairline p-6 md:p-8 mt-6 hidden">
    <h2 class="font-display text-sm tracking-widest text-[var(--muted)] mb-5">ОСТАВИТЬ ОТЗЫВ</h2>
    <form id="review-form" class="flex flex-col gap-4">
      <div>
        <label class="block text-[11px] font-display tracking-widest text-[var(--muted)] mb-2">ОЦЕНКА</label>
        <div id="star-picker" class="flex gap-2 text-3xl leading-none">
          <span class="star-btn" data-score="1">★</span>
          <span class="star-btn" data-score="2">★</span>
          <span class="star-btn" data-score="3">★</span>
          <span class="star-btn" data-score="4">★</span>
          <span class="star-btn" data-score="5">★</span>
        </div>
        <input type="hidden" id="score-input" value="0" />
      </div>
      <div>
        <label class="block text-[11px] font-display tracking-widest text-[var(--muted)] mb-2">КОММЕНТАРИЙ</label>
        <textarea id="review-text" rows="3" maxlength="1000" class="field-input w-full px-4 py-3 text-sm resize-none" placeholder="Как прошла игра?"></textarea>
      </div>
      <div id="review-error" class="hidden text-xs text-red-400 border border-red-900 bg-red-950/40 px-4 py-3"></div>
      <button type="submit" id="review-submit-btn" class="btn-acid font-display text-xs tracking-widest px-6 py-3.5 self-start">ОПУБЛИКОВАТЬ</button>
    </form>
  </section>

  <div id="login-prompt" class="bg-[var(--panel)] border hairline p-6 mt-6 text-sm text-[var(--muted)] text-center hidden">
    Войдите, чтобы оставить отзыв.
  </div>

  <section class="mt-10">
    <h2 class="font-display text-sm tracking-widest text-[var(--muted)] mb-5">ОТЗЫВЫ</h2>
    <div id="reviews-list" class="flex flex-col gap-3"></div>
    <p id="reviews-empty" class="hidden text-sm text-[var(--muted)]">Пока нет отзывов.</p>
  </section>
</main>

<script src="/static/js/public_profile.js" defer></script>
</body>
</html>
'''

# ============================================================
# templates/game_chat.html
# ============================================================
FILES["templates/game_chat.html"] = '''<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Игровой чат — TEAMLINK</title>
<script src="https://cdn.tailwindcss.com"></script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Archivo+Black&family=Inter:wght@400;500;600;700;900&display=swap" rel="stylesheet">
<style>
  :root{ --bg:#000000; --panel:#0a0a0b; --line:#1c1c1f; --acid:#d7ff3d; --text:#f4f4f5; --muted:#6b6b70; }
  *{box-sizing:border-box;}
  html,body{height:100%;}
  body{background:var(--bg);font-family:'Inter',sans-serif;color:var(--text);}
  .font-display{font-family:'Archivo Black',sans-serif;}
  .hairline{border-color:var(--line);}
  .btn-acid{background:var(--acid);color:#000;transition:all .18s ease;}
  .btn-acid:hover{background:#000;color:var(--acid);box-shadow:inset 0 0 0 1.5px var(--acid), 0 0 24px rgba(215,255,61,0.35);}
  .btn-acid:disabled{opacity:.4;pointer-events:none;}
  .field-input{background:#000;border:1px solid var(--line);transition:border-color .15s ease;}
  .field-input:focus{outline:none;border-color:var(--acid);}
  .field-input:disabled{opacity:.4;}
  #messages{scrollbar-width:none;-ms-overflow-style:none;}
  #messages::-webkit-scrollbar{display:none;}
  .status-dot{width:7px;height:7px;border-radius:9999px;}
  .status-dot.connecting{background:#6b6b70;animation:pulse 1s ease infinite;}
  .status-dot.online{background:var(--acid);}
  .status-dot.offline{background:#7f1d1d;}
  @keyframes pulse{0%,100%{opacity:.3}50%{opacity:1}}
  .msg-row{animation:msgIn .15s ease;}
  @keyframes msgIn{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:translateY(0)}}
</style>
</head>
<body class="flex flex-col h-screen">

<header class="shrink-0 bg-black/95 border-b hairline">
  <div class="max-w-4xl mx-auto px-5 md:px-8 h-16 flex items-center justify-between">
    <div class="flex items-center gap-3">
      <a href="/" class="text-[var(--muted)] hover:text-white transition-colors" aria-label="Назад">
        <svg class="w-5 h-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path d="M15 18l-6-6 6-6"></path>
        </svg>
      </a>
      <h1 id="game-title" class="font-display uppercase text-base tracking-wide">— LOBBY</h1>
    </div>
    <div class="flex items-center gap-2 text-[11px] text-[var(--muted)]">
      <span id="status-dot" class="status-dot connecting"></span>
      <span id="status-label">Подключение...</span>
    </div>
  </div>
</header>

<main class="flex-1 overflow-hidden max-w-4xl w-full mx-auto flex flex-col">
  <div id="messages" class="flex-1 overflow-y-auto px-5 md:px-8 py-6 flex flex-col gap-3"></div>
</main>

<footer class="shrink-0 border-t hairline bg-black/95">
  <div class="max-w-4xl mx-auto px-5 md:px-8 py-4">
    <div id="auth-notice" class="hidden text-xs text-red-400 mb-3 border border-red-900 bg-red-950/40 px-4 py-2.5">Войдите для общения</div>
    <form id="chat-form" class="flex gap-3">
      <input type="text" id="chat-input" autocomplete="off" maxlength="2000" placeholder="Написать в чат..." class="field-input flex-1 px-4 py-3 text-sm" />
      <button type="submit" id="send-btn" class="btn-acid font-display text-xs tracking-widest px-6 py-3">ОТПРАВИТЬ</button>
    </form>
  </div>
</footer>

<script src="/static/js/game_chat.js" defer></script>
</body>
</html>
'''

# ============================================================
# templates/dm.html
# ============================================================
FILES["templates/dm.html"] = '''<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Личные сообщения — TEAMLINK</title>
<script src="https://cdn.tailwindcss.com"></script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Archivo+Black&family=Inter:wght@400;500;600;700;900&display=swap" rel="stylesheet">
<style>
  :root{ --bg:#000000; --panel:#0a0a0b; --line:#1c1c1f; --acid:#d7ff3d; --text:#f4f4f5; --muted:#6b6b70; }
  *{box-sizing:border-box;}
  html,body{height:100%;}
  body{background:var(--bg);font-family:'Inter',sans-serif;color:var(--text);}
  .font-display{font-family:'Archivo Black',sans-serif;}
  .hairline{border-color:var(--line);}
  .btn-acid{background:var(--acid);color:#000;transition:all .18s ease;}
  .btn-acid:hover{background:#000;color:var(--acid);box-shadow:inset 0 0 0 1.5px var(--acid), 0 0 24px rgba(215,255,61,0.35);}
  .btn-acid:disabled{opacity:.4;pointer-events:none;}
  .field-input{background:#000;border:1px solid var(--line);transition:border-color .15s ease;}
  .field-input:focus{outline:none;border-color:var(--acid);}
  .field-input:disabled{opacity:.4;}
  #messages{scrollbar-width:none;-ms-overflow-style:none;}
  #messages::-webkit-scrollbar{display:none;}
  .status-dot{width:7px;height:7px;border-radius:9999px;}
  .status-dot.connecting{background:#6b6b70;animation:pulse 1s ease infinite;}
  .status-dot.online{background:var(--acid);}
  .status-dot.offline{background:#7f1d1d;}
  @keyframes pulse{0%,100%{opacity:.3}50%{opacity:1}}
  .msg-row{animation:msgIn .15s ease;max-width:70%;}
  @keyframes msgIn{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:translateY(0)}}
  .bubble-in{background:var(--panel);border:1px solid var(--line);color:var(--text);}
  .bubble-out{background:#000;border:1px solid var(--acid);color:#fff;}
  .skeleton{background:linear-gradient(90deg,var(--line) 25%,#242428 37%,var(--line) 63%);background-size:400% 100%;animation:sk 1.4s ease infinite;}
  @keyframes sk{0%{background-position:100% 50%}100%{background-position:0 50%}}
</style>
</head>
<body class="flex flex-col h-screen">

<header class="shrink-0 bg-black/95 border-b hairline">
  <div class="max-w-3xl mx-auto px-5 md:px-8 h-16 flex items-center justify-between">
    <div class="flex items-center gap-3 min-w-0">
      <a href="/" class="text-[var(--muted)] hover:text-white transition-colors shrink-0" aria-label="Назад">
        <svg class="w-5 h-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path d="M15 18l-6-6 6-6"></path>
        </svg>
      </a>
      <img id="peer-avatar" src="" alt="" class="w-8 h-8 rounded-full border hairline object-cover shrink-0 skeleton" />
      <h1 id="peer-name" class="font-display text-sm tracking-wide truncate skeleton h-4 w-28 rounded"></h1>
    </div>
    <div class="flex items-center gap-2 text-[11px] text-[var(--muted)] shrink-0">
      <span id="status-dot" class="status-dot connecting"></span>
      <span id="status-label">Подключение...</span>
    </div>
  </div>
</header>

<main class="flex-1 overflow-hidden max-w-3xl w-full mx-auto flex flex-col">
  <div id="messages" class="flex-1 overflow-y-auto px-5 md:px-8 py-6 flex flex-col gap-3"></div>
</main>

<footer class="shrink-0 border-t hairline bg-black/95">
  <div class="max-w-3xl mx-auto px-5 md:px-8 py-4">
    <div id="auth-notice" class="hidden text-xs text-red-400 mb-3 border border-red-900 bg-red-950/40 px-4 py-2.5">Войдите для общения</div>
    <form id="dm-form" class="flex gap-3">
      <input type="text" id="dm-input" autocomplete="off" maxlength="2000" placeholder="Написать сообщение..." class="field-input flex-1 px-4 py-3 text-sm" />
      <button type="submit" id="send-btn" class="btn-acid font-display text-xs tracking-widest px-6 py-3">ОТПРАВИТЬ</button>
    </form>
  </div>
</footer>

<script src="/static/js/dm.js" defer></script>
</body>
</html>
'''

# ============================================================
# static/js/auth.js
# ============================================================
FILES["static/js/auth.js"] = '''(() => {
  const API_BASE = "http://localhost:8000";
  const TOKEN_KEY = "teamlink_token";

  const state = { token: localStorage.getItem(TOKEN_KEY) || null, user: null };

  async function apiRegister(username, displayName, password) {
    const res = await fetch(`${API_BASE}/api/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, display_name: displayName, password }),
    });
    if (!res.ok) throw new Error((await safeJson(res))?.detail || "Ошибка регистрации");
    return res.json();
  }

  async function apiLogin(username, password) {
    const form = new URLSearchParams();
    form.append("username", username);
    form.append("password", password);
    const res = await fetch(`${API_BASE}/api/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: form,
    });
    if (!res.ok) throw new Error((await safeJson(res))?.detail || "Неверный логин или пароль");
    return res.json();
  }

  async function apiMe() {
    const res = await fetch(`${API_BASE}/api/auth/me`, { headers: { Authorization: `Bearer ${state.token}` } });
    if (!res.ok) throw new Error("Сессия истекла");
    return res.json();
  }

  async function safeJson(res) { try { return await res.json(); } catch { return null; } }

  function setToken(token) { state.token = token; localStorage.setItem(TOKEN_KEY, token); }
  function clearSession() { state.token = null; state.user = null; localStorage.removeItem(TOKEN_KEY); renderLoggedOut(); }

  async function tryRestoreSession() {
    if (!state.token) return;
    try { state.user = await apiMe(); renderLoggedIn(state.user); } catch { clearSession(); }
  }

  let modalMode = "login";

  function buildModal() {
    const overlay = document.createElement("div");
    overlay.id = "auth-overlay";
    overlay.className = "fixed inset-0 z-[999] bg-black/80 backdrop-blur-sm flex items-center justify-center px-4 hidden";
    overlay.innerHTML = `
      <div class="w-full max-w-sm bg-[#0a0a0b] border border-[#1c1c1f] p-6 relative">
        <button id="auth-close" class="absolute top-4 right-4 text-[#6b6b70] hover:text-white text-xl leading-none">&times;</button>
        <div class="flex gap-2 mb-6 font-display">
          <button id="tab-login" class="flex-1 text-xs tracking-widest py-2 border border-[#1c1c1f]">ВХОД</button>
          <button id="tab-register" class="flex-1 text-xs tracking-widest py-2 border border-[#1c1c1f]">РЕГИСТРАЦИЯ</button>
        </div>
        <div id="auth-error" class="hidden text-xs text-red-400 mb-4 border border-red-900 bg-red-950/40 px-3 py-2"></div>
        <form id="auth-form" class="flex flex-col gap-3">
          <div id="field-display-name" class="hidden">
            <input type="text" name="display_name" placeholder="Отображаемое имя" class="w-full bg-black border border-[#1c1c1f] px-3 py-2.5 text-sm outline-none focus:border-[#d7ff3d]" />
          </div>
          <input type="text" name="username" placeholder="@username" required class="w-full bg-black border border-[#1c1c1f] px-3 py-2.5 text-sm outline-none focus:border-[#d7ff3d]" />
          <input type="password" name="password" placeholder="Пароль" required minlength="6" class="w-full bg-black border border-[#1c1c1f] px-3 py-2.5 text-sm outline-none focus:border-[#d7ff3d]" />
          <button type="submit" id="auth-submit" class="mt-2 bg-[#d7ff3d] text-black font-display text-xs tracking-widest py-3 hover:bg-black hover:text-[#d7ff3d] hover:shadow-[inset_0_0_0_1.5px_#d7ff3d] transition-all">ВОЙТИ</button>
        </form>
      </div>
    `;
    document.body.appendChild(overlay);
    return overlay;
  }

  function setModalMode(mode) {
    modalMode = mode;
    const overlay = document.getElementById("auth-overlay");
    const tabLogin = overlay.querySelector("#tab-login");
    const tabRegister = overlay.querySelector("#tab-register");
    const fieldDisplayName = overlay.querySelector("#field-display-name");
    const submitBtn = overlay.querySelector("#auth-submit");
    const error = overlay.querySelector("#auth-error");
    error.classList.add("hidden");
    const active = "border-[#d7ff3d] text-[#d7ff3d]";
    const inactive = "border-[#1c1c1f] text-[#6b6b70]";
    if (mode === "login") {
      tabLogin.className = `flex-1 text-xs tracking-widest py-2 border ${active}`;
      tabRegister.className = `flex-1 text-xs tracking-widest py-2 border ${inactive}`;
      fieldDisplayName.classList.add("hidden");
      fieldDisplayName.querySelector("input").required = false;
      submitBtn.textContent = "ВОЙТИ";
    } else {
      tabRegister.className = `flex-1 text-xs tracking-widest py-2 border ${active}`;
      tabLogin.className = `flex-1 text-xs tracking-widest py-2 border ${inactive}`;
      fieldDisplayName.classList.remove("hidden");
      fieldDisplayName.querySelector("input").required = true;
      submitBtn.textContent = "СОЗДАТЬ АККАУНТ";
    }
  }

  function openModal(mode = "login") {
    document.getElementById("auth-overlay").classList.remove("hidden");
    setModalMode(mode);
  }

  function closeModal() {
    document.getElementById("auth-overlay").classList.add("hidden");
    document.getElementById("auth-form").reset();
    document.getElementById("auth-error").classList.add("hidden");
  }

  function showError(message) {
    const error = document.getElementById("auth-error");
    error.textContent = message;
    error.classList.remove("hidden");
  }

  function attachModalEvents() {
    const overlay = document.getElementById("auth-overlay");
    overlay.querySelector("#auth-close").addEventListener("click", closeModal);
    overlay.addEventListener("click", (e) => { if (e.target === overlay) closeModal(); });
    overlay.querySelector("#tab-login").addEventListener("click", () => setModalMode("login"));
    overlay.querySelector("#tab-register").addEventListener("click", () => setModalMode("register"));

    overlay.querySelector("#auth-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const username = fd.get("username").trim();
      const password = fd.get("password");
      try {
        let tokenData;
        if (modalMode === "register") {
          const displayName = fd.get("display_name").trim();
          tokenData = await apiRegister(username, displayName, password);
        } else {
          tokenData = await apiLogin(username, password);
        }
        setToken(tokenData.access_token);
        state.user = await apiMe();
        renderLoggedIn(state.user);
        closeModal();
      } catch (err) {
        showError(err.message);
      }
    });
  }

  function renderLoggedOut() {
    const slot = document.getElementById("auth-slot");
    if (!slot) return;
    slot.innerHTML = `<button id="login-btn" class="btn-acid font-display text-xs px-4 py-2.5">ВОЙТИ</button>`;
    document.getElementById("login-btn").addEventListener("click", () => openModal("login"));
  }

  function renderLoggedIn(user) {
    const slot = document.getElementById("auth-slot");
    if (!slot) return;
    slot.innerHTML = `
      <div class="relative">
        <button id="user-menu-btn" class="w-9 h-9 rounded-full overflow-hidden border border-[#1c1c1f]">
          <img src="${user.avatar_url}" class="w-full h-full object-cover" alt="${user.display_name}" />
        </button>
        <div id="user-menu" class="hidden absolute right-0 mt-2 w-44 bg-[#0a0a0b] border border-[#1c1c1f] text-xs">
          <div class="px-4 py-3 border-b border-[#1c1c1f] text-[#6b6b70]">@${user.username}</div>
          <a href="/profile" class="block px-4 py-3 hover:text-[#d7ff3d]">Мой профиль</a>
          <button id="logout-btn" class="w-full text-left px-4 py-3 hover:text-[#d7ff3d]">Выйти</button>
        </div>
      </div>
    `;
    const menuBtn = document.getElementById("user-menu-btn");
    const menu = document.getElementById("user-menu");
    menuBtn.addEventListener("click", () => menu.classList.toggle("hidden"));
    document.getElementById("logout-btn").addEventListener("click", clearSession);
    document.addEventListener("click", (e) => {
      if (!menuBtn.contains(e.target) && !menu.contains(e.target)) menu.classList.add("hidden");
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    let slot = document.getElementById("auth-slot");
    if (!slot) {
      const navRight = document.querySelector("header .flex.items-center.gap-3");
      if (navRight) {
        slot = document.createElement("div");
        slot.id = "auth-slot";
        navRight.prepend(slot);
      }
    }
    buildModal();
    attachModalEvents();
    renderLoggedOut();
    tryRestoreSession();
  });
})();
'''

# ============================================================
# static/js/profile.js
# ============================================================
FILES["static/js/profile.js"] = '''(() => {
  const API_BASE = "http://localhost:8000";
  const TOKEN_KEY = "teamlink_token";
  const token = localStorage.getItem(TOKEN_KEY);

  const els = {
    error: document.getElementById("profile-error"),
    avatarImg: document.getElementById("avatar-img"),
    avatarWrap: document.getElementById("avatar-wrap"),
    avatarInput: document.getElementById("avatar-input"),
    heading: document.getElementById("profile-heading"),
    usernameLabel: document.getElementById("profile-username"),
    form: document.getElementById("profile-form"),
    displayName: document.getElementById("input-display-name"),
    username: document.getElementById("input-username"),
    bio: document.getElementById("input-bio"),
    saveBtn: document.getElementById("save-btn"),
    saveError: document.getElementById("save-error"),
    saveSuccess: document.getElementById("save-success"),
  };

  function redirectHome() { window.location.href = "/"; }

  if (!token) { redirectHome(); return; }

  function authHeaders(extra = {}) { return { Authorization: `Bearer ${token}`, ...extra }; }

  function showFatalError(message) {
    els.error.textContent = message;
    els.error.classList.remove("hidden");
  }

  function fillProfile(user) {
    els.avatarImg.src = user.avatar_url;
    els.heading.textContent = user.display_name;
    els.usernameLabel.textContent = `@${user.username}`;
    els.displayName.value = user.display_name || "";
    els.username.value = user.username || "";
    els.bio.value = user.bio || "";
  }

  async function loadMe() {
    let res;
    try {
      res = await fetch(`${API_BASE}/api/auth/me`, { headers: authHeaders() });
    } catch {
      showFatalError("Не удалось связаться с сервером");
      return;
    }
    if (res.status === 401 || res.status === 403) {
      localStorage.removeItem(TOKEN_KEY);
      redirectHome();
      return;
    }
    if (!res.ok) { showFatalError("Не удалось загрузить профиль"); return; }
    const user = await res.json();
    fillProfile(user);
  }

  function resetSaveMessages() {
    els.saveError.classList.add("hidden");
    els.saveSuccess.classList.add("hidden");
  }

  els.form.addEventListener("submit", async (e) => {
    e.preventDefault();
    resetSaveMessages();
    els.saveBtn.disabled = true;
    els.saveBtn.textContent = "СОХРАНЕНИЕ...";

    const fd = new FormData();
    fd.append("display_name", els.displayName.value.trim());
    fd.append("username", els.username.value.trim());
    fd.append("bio", els.bio.value.trim());

    try {
      const res = await fetch(`${API_BASE}/api/profile/me`, { method: "PATCH", headers: authHeaders(), body: fd });
      if (res.status === 401 || res.status === 403) {
        localStorage.removeItem(TOKEN_KEY);
        redirectHome();
        return;
      }
      if (!res.ok) {
        const data = await res.json().catch(() => null);
        throw new Error(data?.detail || "Не удалось сохранить изменения");
      }
      els.saveSuccess.textContent = "Изменения сохранены";
      els.saveSuccess.classList.remove("hidden");
      els.heading.textContent = els.displayName.value.trim();
      els.usernameLabel.textContent = `@${els.username.value.trim()}`;
    } catch (err) {
      els.saveError.textContent = err.message;
      els.saveError.classList.remove("hidden");
    } finally {
      els.saveBtn.disabled = false;
      els.saveBtn.textContent = "СОХРАНИТЬ ИЗМЕНЕНИЯ";
    }
  });

  els.avatarWrap.addEventListener("click", () => els.avatarInput.click());

  els.avatarInput.addEventListener("change", async () => {
    const file = els.avatarInput.files[0];
    if (!file) return;
    const prevSrc = els.avatarImg.src;
    els.avatarImg.style.opacity = "0.4";
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await fetch(`${API_BASE}/api/profile/me/avatar`, { method: "POST", headers: authHeaders(), body: fd });
      if (res.status === 401 || res.status === 403) {
        localStorage.removeItem(TOKEN_KEY);
        redirectHome();
        return;
      }
      if (!res.ok) {
        const data = await res.json().catch(() => null);
        throw new Error(data?.detail || "Не удалось загрузить аватар");
      }
      const data = await res.json();
      els.avatarImg.src = data.avatar_url;
    } catch (err) {
      els.avatarImg.src = prevSrc;
      els.saveError.textContent = err.message;
      els.saveError.classList.remove("hidden");
    } finally {
      els.avatarImg.style.opacity = "1";
      els.avatarInput.value = "";
    }
  });

  loadMe();
})();
'''

# ============================================================
# static/js/public_profile.js
# ============================================================
FILES["static/js/public_profile.js"] = '''(() => {
  const API_BASE = "http://localhost:8000";
  const TOKEN_KEY = "teamlink_token";
  const token = localStorage.getItem(TOKEN_KEY);

  const username = decodeURIComponent(window.location.pathname.replace(/^\\/user\\//, "").replace(/\\/$/, ""));

  const els = {
    loadError: document.getElementById("load-error"),
    avatarImg: document.getElementById("avatar-img"),
    displayName: document.getElementById("display-name"),
    usernameLabel: document.getElementById("username-label"),
    bioText: document.getElementById("bio-text"),
    statAverage: document.getElementById("stat-average"),
    statCount: document.getElementById("stat-count"),
    formSection: document.getElementById("review-form-section"),
    loginPrompt: document.getElementById("login-prompt"),
    form: document.getElementById("review-form"),
    starPicker: document.getElementById("star-picker"),
    scoreInput: document.getElementById("score-input"),
    reviewText: document.getElementById("review-text"),
    reviewError: document.getElementById("review-error"),
    submitBtn: document.getElementById("review-submit-btn"),
    reviewsList: document.getElementById("reviews-list"),
    reviewsEmpty: document.getElementById("reviews-empty"),
  };

  let targetUserId = null;

  function showLoadError(message) {
    els.loadError.textContent = message;
    els.loadError.classList.remove("hidden");
  }

  function starsMarkup(score) {
    let html = "";
    for (let i = 1; i <= 5; i++) html += `<span class="review-star ${i > score ? "empty" : ""}">★</span>`;
    return html;
  }

  function formatDate(iso) {
    const d = new Date(iso);
    return d.toLocaleDateString("ru-RU", { day: "2-digit", month: "short", year: "numeric" });
  }

  function renderReview(r) {
    const card = document.createElement("div");
    card.className = "bg-[var(--panel)] border hairline p-5";
    card.innerHTML = `
      <div class="flex items-center justify-between mb-2">
        <div class="flex gap-0.5 text-sm">${starsMarkup(r.score)}</div>
        <span class="text-[11px] text-[var(--muted)]">${formatDate(r.created_at)}</span>
      </div>
      <p class="text-sm text-[var(--text)] leading-relaxed">${r.text ? escapeHtml(r.text) : ""}</p>
    `;
    return card;
  }

  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
  }

  function renderReviewsList(reviews) {
    els.reviewsList.innerHTML = "";
    if (!reviews.length) { els.reviewsEmpty.classList.remove("hidden"); return; }
    els.reviewsEmpty.classList.add("hidden");
    reviews.forEach((r) => els.reviewsList.appendChild(renderReview(r)));
  }

  async function loadProfile() {
    let res;
    try {
      res = await fetch(`${API_BASE}/api/profile/${encodeURIComponent(username)}`);
    } catch { showLoadError("Не удалось связаться с сервером"); return; }
    if (res.status === 404) { showLoadError("Пользователь не найден"); return; }
    if (!res.ok) { showLoadError("Не удалось загрузить профиль"); return; }

    const user = await res.json();
    targetUserId = user.id;

    els.avatarImg.src = user.avatar_url;
    els.avatarImg.classList.remove("skeleton");
    els.displayName.textContent = user.display_name;
    els.displayName.classList.remove("skeleton", "h-8", "w-48", "rounded");
    els.usernameLabel.textContent = `@${user.username}`;
    els.bioText.textContent = user.bio || "";

    setupReviewForm();
    await loadRatings();
  }

  async function loadRatings() {
    if (!targetUserId) return;
    let res;
    try { res = await fetch(`${API_BASE}/api/ratings/${targetUserId}`); } catch { return; }
    if (!res.ok) return;
    const data = await res.json();
    els.statAverage.textContent = data.average ? data.average.toFixed(2) : "0.00";
    els.statCount.textContent = data.count ?? 0;
    renderReviewsList(data.reviews || []);
  }

  function setupReviewForm() {
    if (!token) { els.loginPrompt.classList.remove("hidden"); return; }
    els.formSection.classList.remove("hidden");
  }

  function setSelectedStars(score) {
    els.scoreInput.value = score;
    [...els.starPicker.children].forEach((star) => {
      star.classList.toggle("active", Number(star.dataset.score) <= score);
    });
  }

  els.starPicker.addEventListener("click", (e) => {
    const star = e.target.closest(".star-btn");
    if (!star) return;
    setSelectedStars(Number(star.dataset.score));
  });

  els.form.addEventListener("submit", async (e) => {
    e.preventDefault();
    els.reviewError.classList.add("hidden");
    const score = Number(els.scoreInput.value);
    if (!score) {
      els.reviewError.textContent = "Выберите оценку от 1 до 5";
      els.reviewError.classList.remove("hidden");
      return;
    }
    els.submitBtn.disabled = true;
    els.submitBtn.textContent = "ПУБЛИКАЦИЯ...";
    try {
      const res = await fetch(`${API_BASE}/api/ratings`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ target_id: targetUserId, score, review_text: els.reviewText.value.trim() }),
      });
      if (res.status === 401 || res.status === 403) {
        localStorage.removeItem(TOKEN_KEY);
        els.reviewError.textContent = "Сессия истекла, войдите снова";
        els.reviewError.classList.remove("hidden");
        return;
      }
      if (!res.ok) {
        const data = await res.json().catch(() => null);
        throw new Error(data?.detail || "Не удалось опубликовать отзыв");
      }
      els.reviewText.value = "";
      setSelectedStars(0);
      await loadRatings();
    } catch (err) {
      els.reviewError.textContent = err.message;
      els.reviewError.classList.remove("hidden");
    } finally {
      els.submitBtn.disabled = false;
      els.submitBtn.textContent = "ОПУБЛИКОВАТЬ";
    }
  });

  loadProfile();
})();
'''

# ============================================================
# static/js/game_chat.js
# ============================================================
FILES["static/js/game_chat.js"] = '''(() => {
  const WS_HOST = "localhost:8000";
  const TOKEN_KEY = "teamlink_token";
  const token = localStorage.getItem(TOKEN_KEY);

  const gameId = window.location.pathname.replace(/^\\/game\\//, "").replace(/\\/$/, "");

  const els = {
    gameTitle: document.getElementById("game-title"),
    statusDot: document.getElementById("status-dot"),
    statusLabel: document.getElementById("status-label"),
    messages: document.getElementById("messages"),
    authNotice: document.getElementById("auth-notice"),
    form: document.getElementById("chat-form"),
    input: document.getElementById("chat-input"),
    sendBtn: document.getElementById("send-btn"),
  };

  els.gameTitle.textContent = `${gameId.toUpperCase()} LOBBY`;

  let ws = null;
  let reconnectAttempts = 0;
  let reconnectTimer = null;

  function setStatus(state, label) {
    els.statusDot.className = `status-dot ${state}`;
    els.statusLabel.textContent = label;
  }

  function lockInput(message) {
    els.input.disabled = true;
    els.sendBtn.disabled = true;
    els.input.placeholder = message;
  }

  function unlockInput() {
    els.input.disabled = false;
    els.sendBtn.disabled = false;
    els.input.placeholder = "Написать в чат...";
  }

  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
  }

  function formatTime(iso) {
    const d = new Date(iso);
    return d.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
  }

  function isNearBottom() {
    const el = els.messages;
    return el.scrollHeight - el.scrollTop - el.clientHeight < 120;
  }

  function scrollToBottom() { els.messages.scrollTop = els.messages.scrollHeight; }

  function renderMessage(m) {
    const shouldStick = isNearBottom();
    const row = document.createElement("div");
    row.className = "msg-row flex gap-2.5 items-start";
    row.innerHTML = `
      <img src="${m.avatar}" alt="${escapeHtml(m.author)}" class="w-8 h-8 rounded-full border hairline object-cover shrink-0" />
      <div class="min-w-0">
        <div class="flex items-baseline gap-2">
          <span class="text-[13px] text-[var(--muted)] font-medium">${escapeHtml(m.author)}</span>
          <span class="text-[10px] text-[var(--muted)]/60">${formatTime(m.created_at)}</span>
        </div>
        <p class="text-sm text-[var(--text)] leading-snug break-words">${escapeHtml(m.text)}</p>
      </div>
    `;
    els.messages.appendChild(row);
    if (shouldStick) scrollToBottom();
  }

  function connect() {
    if (!token) {
      lockInput("Войдите для общения");
      els.authNotice.classList.remove("hidden");
      setStatus("offline", "Не авторизован");
      return;
    }
    setStatus("connecting", "Подключение...");
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    ws = new WebSocket(`${protocol}//${WS_HOST}/ws/game/${encodeURIComponent(gameId)}?token=${encodeURIComponent(token)}`);

    ws.onopen = () => { reconnectAttempts = 0; setStatus("online", "В сети"); unlockInput(); };

    ws.onmessage = (event) => {
      let data;
      try { data = JSON.parse(event.data); } catch { return; }
      if (data.type === "message") renderMessage(data);
    };

    ws.onclose = (event) => {
      if (event.code === 4001) {
        setStatus("offline", "Ошибка авторизации");
        lockInput("Сессия недействительна");
        return;
      }
      setStatus("offline", "Соединение потеряно");
      lockInput("Переподключение...");
      scheduleReconnect();
    };

    ws.onerror = () => { ws.close(); };
  }

  function scheduleReconnect() {
    clearTimeout(reconnectTimer);
    reconnectAttempts += 1;
    const delay = Math.min(1000 * 2 ** reconnectAttempts, 15000);
    reconnectTimer = setTimeout(connect, delay);
  }

  els.form.addEventListener("submit", (e) => {
    e.preventDefault();
    const text = els.input.value.trim();
    if (!text || !ws || ws.readyState !== WebSocket.OPEN) return;
    ws.send(JSON.stringify({ text }));
    els.input.value = "";
  });

  connect();
})();
'''

# ============================================================
# static/js/dm.js
# ============================================================
FILES["static/js/dm.js"] = '''(() => {
  const API_BASE = "http://localhost:8000";
  const WS_HOST = "localhost:8000";
  const TOKEN_KEY = "teamlink_token";
  const token = localStorage.getItem(TOKEN_KEY);

  const receiverId = Number(window.location.pathname.replace(/^\\/dm\\//, "").replace(/\\/$/, ""));

  const els = {
    peerAvatar: document.getElementById("peer-avatar"),
    peerName: document.getElementById("peer-name"),
    statusDot: document.getElementById("status-dot"),
    statusLabel: document.getElementById("status-label"),
    messages: document.getElementById("messages"),
    authNotice: document.getElementById("auth-notice"),
    form: document.getElementById("dm-form"),
    input: document.getElementById("dm-input"),
    sendBtn: document.getElementById("send-btn"),
  };

  let myId = null;
  let ws = null;
  let reconnectAttempts = 0;
  let reconnectTimer = null;

  function setStatus(state, label) {
    els.statusDot.className = `status-dot ${state}`;
    els.statusLabel.textContent = label;
  }

  function lockInput(message) {
    els.input.disabled = true;
    els.sendBtn.disabled = true;
    els.input.placeholder = message;
  }

  function unlockInput() {
    els.input.disabled = false;
    els.sendBtn.disabled = false;
    els.input.placeholder = "Написать сообщение...";
  }

  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
  }

  function formatTime(iso) {
    const d = new Date(iso);
    return d.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
  }

  function isNearBottom() {
    const el = els.messages;
    return el.scrollHeight - el.scrollTop - el.clientHeight < 120;
  }

  function scrollToBottom() { els.messages.scrollTop = els.messages.scrollHeight; }

  function renderMessage(m) {
    const shouldStick = isNearBottom();
    const isMine = m.sender_id === myId;
    const row = document.createElement("div");
    row.className = `msg-row flex flex-col ${isMine ? "items-end self-end" : "items-start self-start"}`;
    row.innerHTML = `
      <div class="px-4 py-2.5 rounded-lg text-sm leading-snug break-words ${isMine ? "bubble-out" : "bubble-in"}">
        ${escapeHtml(m.text)}
      </div>
      <span class="text-[10px] text-[var(--muted)]/60 mt-1 px-1">${formatTime(m.created_at)}</span>
    `;
    els.messages.appendChild(row);
    if (shouldStick) scrollToBottom();
  }

  async function loadMe() {
    if (!token) return null;
    try {
      const res = await fetch(`${API_BASE}/api/auth/me`, { headers: { Authorization: `Bearer ${token}` } });
      if (!res.ok) return null;
      return await res.json();
    } catch { return null; }
  }

  async function loadPeerProfile() {
    try {
      const res = await fetch(`${API_BASE}/api/profile/id/${receiverId}`);
      if (!res.ok) throw new Error();
      const user = await res.json();
      els.peerAvatar.src = user.avatar_url;
      els.peerAvatar.classList.remove("skeleton");
      els.peerName.textContent = user.display_name || `@${user.username}`;
      els.peerName.classList.remove("skeleton", "h-4", "w-28", "rounded");
    } catch {
      els.peerAvatar.classList.remove("skeleton");
      els.peerName.textContent = `Пользователь #${receiverId}`;
      els.peerName.classList.remove("skeleton", "h-4", "w-28", "rounded");
    }
  }

  function connect() {
    if (!token) {
      lockInput("Войдите для общения");
      els.authNotice.classList.remove("hidden");
      setStatus("offline", "Не авторизован");
      return;
    }
    setStatus("connecting", "Подключение...");
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    ws = new WebSocket(`${protocol}//${WS_HOST}/ws/dm?token=${encodeURIComponent(token)}`);

    ws.onopen = () => { reconnectAttempts = 0; setStatus("online", "В сети"); unlockInput(); };

    ws.onmessage = (event) => {
      let data;
      try { data = JSON.parse(event.data); } catch { return; }
      if (data.type !== "dm") return;
      const belongsToThread =
        (data.sender_id === receiverId && data.receiver_id === myId) ||
        (data.sender_id === myId && data.receiver_id === receiverId);
      if (belongsToThread) renderMessage(data);
    };

    ws.onclose = (event) => {
      if (event.code === 4001) {
        setStatus("offline", "Ошибка авторизации");
        lockInput("Сессия недействительна");
        return;
      }
      setStatus("offline", "Соединение потеряно");
      lockInput("Переподключение...");
      scheduleReconnect();
    };

    ws.onerror = () => { ws.close(); };
  }

  function scheduleReconnect() {
    clearTimeout(reconnectTimer);
    reconnectAttempts += 1;
    const delay = Math.min(1000 * 2 ** reconnectAttempts, 15000);
    reconnectTimer = setTimeout(connect, delay);
  }

  els.form.addEventListener("submit", (e) => {
    e.preventDefault();
    const text = els.input.value.trim();
    if (!text || !ws || ws.readyState !== WebSocket.OPEN) return;
    ws.send(JSON.stringify({ receiver_id: receiverId, text }));
    els.input.value = "";
  });

  (async () => {
    const me = await loadMe();
    if (me) myId = me.id;
    await loadPeerProfile();
    connect();
  })();
})();
'''


def build():
    for rel_path, content in FILES.items():
        full_path = ROOT / rel_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(content, encoding="utf-8")

    avatars_dir = ROOT / "static" / "avatars"
    avatars_dir.mkdir(parents=True, exist_ok=True)
    default_avatar = avatars_dir / "default.png"
    if not default_avatar.exists():
        default_avatar.write_bytes(
            bytes.fromhex(
                "89504e470d0a1a0a0000000d494844520000000100000001080600000"
                "01f15c4890000000a49444154789c6360000002000155a2415d000000"
                "0049454e44ae426082"
            )
        )


if __name__ == "__main__":
    build()