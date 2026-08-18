import os
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import engine, Base, get_db
from models import Game, Lobby, User

# Импорты роутеров
from auth import router as auth_router
from routes import lobbies
from routes.profile import router as profile_router
from routes.ratings import router as ratings_router
from routes.ws import router as ws_router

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

# 👇 ГЛАВНАЯ СТРАНИЦА (Вернули адрес "/" и оставили ДО роутеров) 👇
@app.get("/")
async def index(request: Request, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).limit(4))
    top_users = result.scalars().all()

    # МАГИЧЕСКИЙ БЛОК: Если база пустая, создаем фейкового игрока
    if not top_users:
        new_user = User(
            username="vortex_pro",
            display_name="VORTEX RAGE",
            hashed_password="fake_password"
        )
        db.add(new_user)
        await db.commit()
        await db.refresh(new_user)
        top_users = [new_user]

    return templates.TemplateResponse("index.html", {
        "request": request,
        "top_users": top_users
    })
# 👆 ======================================================== 👆

# Подключаем остальные роутеры ПОСЛЕ главной страницы:
app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(ratings_router)
app.include_router(ws_router)
app.include_router(lobbies.router)


@app.get("/catalog", response_class=HTMLResponse)
async def catalog_page(
        request: Request,
        game: Optional[str] = None,
        db: AsyncSession = Depends(get_db)
):
    games_result = await db.execute(select(Game))
    games = games_result.scalars().all()

    # Достаем лобби ВМЕСТЕ с информацией об игре (сразу 2 таблицы)
    query = select(Lobby, Game).join(Game, Lobby.game_id == Game.id)
    if game:
        query = query.where(Game.slug == game)

    lobbies_result = await db.execute(query)
    lobbies_data = lobbies_result.all()

    return templates.TemplateResponse(
        "catalog.html",
        {
            "request": request,
            "games": games,
            "lobbies_data": lobbies_data,
            "current_filter": game
        }
    )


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