import asyncio
import logging
from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    """
    Управляет активными WebSocket соединениями.

    Структура:
        rooms = {
            "general": {websocket1, websocket2, ...},
            "python":  {websocket3},
        }

    Важно: этот менеджер хранит соединения только одного инстанса.
    Для горизонтального масштабирования (несколько серверов) —
    рассылка идёт через Redis Pub/Sub, а не напрямую между менеджерами.
    """

    def __init__(self):
        self.rooms: dict[str, set[WebSocket]] = {}

    def connect(self, room: str, websocket: WebSocket) -> None:
        if room not in self.rooms:
            self.rooms[room] = set()
        self.rooms[room].add(websocket)
        logger.info(f"WS connected: room={room}, total={len(self.rooms[room])}")

    def disconnect(self, room: str, websocket: WebSocket) -> None:
        if room in self.rooms:
            self.rooms[room].discard(websocket)
            if not self.rooms[room]:
                del self.rooms[room]
        logger.info(f"WS disconnected: room={room}")

    async def broadcast(self, room: str, message: str) -> None:
        """Рассылаем сообщение всем в комнате. Сломанные соединения закрываем."""
        if room not in self.rooms:
            return

        dead = set()
        for ws in self.rooms[room].copy():
            try:
                await ws.send_text(message)
            except Exception:
                dead.add(ws)

        for ws in dead:
            self.rooms[room].discard(ws)

    def room_count(self, room: str) -> int:
        return len(self.rooms.get(room, set()))

    def stats(self) -> dict:
        return {room: len(conns) for room, conns in self.rooms.items()}


# Синглтон — один менеджер на весь процесс
manager = ConnectionManager()
