from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession
from models import Lobby, LobbyMember, Game, User, LobbyMessage
from database import get_db
from models import Lobby, LobbyMember, Game, User
from auth import get_current_user
from fastapi import WebSocket, WebSocketDisconnect, Query
import json
import jwt
from auth import SECRET_KEY, ALGORITHM
from models import User, LobbyMessage
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, Query, HTTPException

# Менеджер подключений для живого чата
class ConnectionManager:
    def __init__(self):
        # Храним подключения в формате { id_комнаты: [сокет1, сокет2...] }
        self.active_connections: dict[int, list[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, lobby_id: int):
        await websocket.accept()
        if lobby_id not in self.active_connections:
            self.active_connections[lobby_id] = []
        self.active_connections[lobby_id].append(websocket)

    def disconnect(self, websocket: WebSocket, lobby_id: int):
        if lobby_id in self.active_connections:
            self.active_connections[lobby_id].remove(websocket)

    async def broadcast(self, message: dict, lobby_id: int):
        # Рассылаем сообщение ВСЕМ, кто сейчас в этой комнате
        if lobby_id in self.active_connections:
            for connection in self.active_connections[lobby_id]:
                await connection.send_json(message)

manager = ConnectionManager()
router = APIRouter()
templates = Jinja2Templates(directory="templates")


class LobbyCreateRequest(BaseModel):
    game_slug: str
    mode: str
    description: str = ""


@router.post("/api/lobbies/create")
async def create_lobby(
        request: LobbyCreateRequest,
        user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db)
):
    # 1. Находим игру в базе
    result = await db.execute(select(Game).where(Game.slug == request.game_slug))
    game = result.scalars().first()

    if not game:
        raise HTTPException(status_code=404, detail="Игра не найдена")

    # ==========================================
    # 2. МАТЧМЕЙКИНГ: ИЩЕМ СВОБОДНУЮ КОМНАТУ
    # ==========================================
    # Вытаскиваем все лобби для этой игры и нужного режима
    lobbies_result = await db.execute(
        select(Lobby).where(Lobby.game_id == game.id, Lobby.mode == request.mode)
    )
    existing_lobbies = lobbies_result.scalars().all()

    for lobby in existing_lobbies:
        # Считаем, сколько игроков уже сидит в этой комнате
        members_result = await db.execute(select(LobbyMember).where(LobbyMember.lobby_id == lobby.id))
        members = members_result.scalars().all()

        # Проверка: если этот игрок УЖЕ сидит в этой комнате, просто пускаем его обратно (защита от двойного входа)
        if any(m.user_id == user.id for m in members):
            return {"status": "success", "message": "Возвращаем в лобби", "lobby_id": lobby.id}

        # Если в комнате есть свободное место — добавляем игрока к другим!
        if len(members) < lobby.max_slots:
            new_member = LobbyMember(lobby_id=lobby.id, user_id=user.id)
            db.add(new_member)
            await db.commit()
            return {"status": "success", "message": "Найдена команда!", "lobby_id": lobby.id}

    # ==========================================
    # 3. ЕСЛИ МЕСТ НЕТ: СОЗДАЕМ НОВОЕ ЛОББИ
    # ==========================================
    slots = 2 if request.mode == "teammate" else 5

    new_lobby = Lobby(
        game_id=game.id,
        owner_id=user.id,
        mode=request.mode,
        description=request.description,
        max_slots=slots
    )
    db.add(new_lobby)
    await db.flush()  # Получаем ID новой комнаты

    # Записываем создателя как первого участника
    member = LobbyMember(lobby_id=new_lobby.id, user_id=user.id)
    db.add(member)
    await db.commit()

    return {
        "status": "success",
        "message": "Создано новое лобби",
        "lobby_id": new_lobby.id
    }


# ==========================================
# 2. МАРШРУТ ДЛЯ ОТОБРАЖЕНИЯ СТРАНИЦЫ (GET)
# ==========================================
@router.get("/lobby/{lobby_id}", response_class=HTMLResponse)
async def get_lobby_page(
        request: Request,
        lobby_id: int,
        db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Lobby).where(Lobby.id == lobby_id))
    lobby = result.scalars().first()

    if not lobby:
        raise HTTPException(status_code=404, detail="Лобби не найдено")

    game_result = await db.execute(select(Game).where(Game.id == lobby.game_id))
    game = game_result.scalars().first()

    # Участники комнаты
    members_result = await db.execute(
        select(User)
        .join(LobbyMember, User.id == LobbyMember.user_id)
        .where(LobbyMember.lobby_id == lobby_id)
    )
    members = members_result.scalars().all()

    # ==========================================
    # НОВОЕ: ИСТОРИЯ ЧАТА
    # ==========================================
    # Вытаскиваем сообщения вместе с профилями авторов, сортируем по времени (от старых к новым)
    messages_result = await db.execute(
        select(LobbyMessage, User)
        .join(User, User.id == LobbyMessage.author_id)
        .where(LobbyMessage.lobby_id == lobby_id)
        .order_by(LobbyMessage.created_at)
    )
    chat_history = messages_result.all()  # Получаем список пар (сообщение, автор)

    return templates.TemplateResponse(
        "lobby.html",
        {
            "request": request,
            "lobby": lobby,
            "game": game,
            "members": members,
            "chat_history": chat_history  # Прокидываем историю в HTML!
        }
    )


# ==========================================
# 3. МАРШРУТ ДЛЯ ВЫХОДА ИЗ ЛОББИ (POST)
# ==========================================
@router.post("/api/lobbies/{lobby_id}/leave")
async def leave_lobby(
        lobby_id: int,
        user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db)
):
    # Ищем запись об участии в базе
    result = await db.execute(
        select(LobbyMember).where(LobbyMember.lobby_id == lobby_id, LobbyMember.user_id == user.id)
    )
    member = result.scalars().first()

    if member:
        await db.delete(member)  # Удаляем игрока из комнаты
        await db.commit()

    return {"status": "success"}


@router.post("/api/lobbies/{lobby_id}/leave")
async def leave_lobby(
        lobby_id: int,
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db)
):
    # 1. Проверяем, состоит ли вообще юзер в этом лобби
    result = await db.execute(
        select(LobbyMember).where(
            LobbyMember.lobby_id == lobby_id,
            LobbyMember.user_id == current_user.id
        )
    )
    member = result.scalars().first()

    if not member:
        raise HTTPException(status_code=400, detail="Вы не состоите в этом лобби")

    # 2. Удаляем участника из комнаты
    await db.delete(member)

    # 3. Проверяем, остались ли еще люди в комнате
    members_result = await db.execute(
        select(LobbyMember).where(LobbyMember.lobby_id == lobby_id)
    )
    remaining_members = members_result.scalars().all()

    # Если комната опустела — удаляем её полностью, чтобы не засорять базу
    if not remaining_members:
        lobby_result = await db.execute(select(Lobby).where(Lobby.id == lobby_id))
        lobby = lobby_result.scalars().first()
        if lobby:
            await db.delete(lobby)

    await db.commit()

    return {"status": "success", "message": "Вы успешно покинули лобби"}

