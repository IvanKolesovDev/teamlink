import json
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, Depends
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import LobbyMember, LobbyMessage, User
from ws_manager import manager
from auth import decode_ws_token

router = APIRouter()


# Передаем db напрямую, чтобы не было ошибок с сессиями
async def get_room_members(lobby_id: int, db: AsyncSession):
    result = await db.execute(
        select(User)
        .join(LobbyMember, User.id == LobbyMember.user_id)
        .where(LobbyMember.lobby_id == lobby_id)
    )
    users = result.scalars().all()
    return [{"id": u.id, "display_name": u.display_name, "avatar_url": u.avatar_url} for u in users]


@router.websocket("/ws/lobby/{lobby_id}")
async def lobby_ws(
        websocket: WebSocket,
        lobby_id: int,
        token: str = Query(...),
        db: AsyncSession = Depends(get_db)
):
    print(f"\n--- [WS] ПОПЫТКА ВХОДА В ЛОББИ {lobby_id} ---")

    # 1. Проверяем токен
    user = await decode_ws_token(token)
    if not user:
        print("[WS] Ошибка: Неверный токен! Выгоняем.")
        await websocket.close(code=4001)
        return

    print(f"[WS] Юзер {user.username} прошел проверку токена.")

    # 2. Подключаем к сокету (ТОЛЬКО ОДИН РАЗ И ТОЛЬКО CONNECT_LOBBY)
    await manager.connect_lobby(lobby_id, websocket)
    print(f"[WS] Юзер {user.username} успешно подключен к чату!")

    # 3. Обновляем список участников
    members_list = await get_room_members(lobby_id, db)
    await manager.broadcast_lobby(lobby_id, {
        "type": "members_update",
        "members": members_list
    })

    try:
        # 4. БЕСКОНЕЧНЫЙ ЦИКЛ ЧАТА
        while True:
            data = await websocket.receive_text()
            payload = json.loads(data)
            text = payload.get("text", "").strip()[:2000]

            if not text:
                continue

            print(f"[WS] Сообщение от {user.username}: {text}")

            # Сохраняем сообщение в базу
            msg = LobbyMessage(lobby_id=lobby_id, author_id=user.id, text=text)
            db.add(msg)
            await db.commit()

            # Рассылаем всем
            await manager.broadcast_lobby(lobby_id, {
                "type": "chat_message",
                "author_id": user.id,
                "author": user.display_name or user.username,
                "text": text
            })

    except WebSocketDisconnect:
        print(f"[WS] Юзер {user.username} вышел из чата.")
        manager.disconnect_lobby(lobby_id, websocket)

        members_list = await get_room_members(lobby_id, db)
        await manager.broadcast_lobby(lobby_id, {
            "type": "members_update",
            "members": members_list
        })