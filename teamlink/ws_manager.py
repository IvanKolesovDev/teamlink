from collections import defaultdict
from fastapi import WebSocket



class ConnectionManager:
    def __init__(self):
        # Все словари теперь живут здесь, внутри __init__!
        self.active_lobbies: dict[int, list[WebSocket]] = {}
        self.game_rooms: dict[int, set[WebSocket]] = defaultdict(set)
        self.dm_sockets: dict[int, set[WebSocket]] = defaultdict(set)

    # === МЕТОДЫ ДЛЯ ЛОББИ ===
    async def connect_lobby(self, lobby_id: int, websocket: WebSocket):
        await websocket.accept()
        if lobby_id not in self.active_lobbies:
            self.active_lobbies[lobby_id] = []
        self.active_lobbies[lobby_id].append(websocket)

    def disconnect_lobby(self, lobby_id: int, websocket: WebSocket):
        if lobby_id in self.active_lobbies:
            if websocket in self.active_lobbies[lobby_id]:
                self.active_lobbies[lobby_id].remove(websocket)
            if not self.active_lobbies[lobby_id]:
                del self.active_lobbies[lobby_id]

    async def broadcast_lobby(self, lobby_id: int, message: dict):
        if lobby_id in self.active_lobbies:
            for connection in self.active_lobbies[lobby_id]:
                await connection.send_json(message)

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
