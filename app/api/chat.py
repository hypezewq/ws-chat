import asyncio
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, HTTPException

from app.core.models import ChatMessage, MessageType
from app.core.redis_client import publish_message, get_history, subscribe_to_room
from app.core.connection_manager import manager
from app.core.config import settings

logger = logging.getLogger(__name__)
router = APIRouter()

ALLOWED_ROOMS = {"general", "python", "random"}


@router.websocket("/ws/{room}")
async def websocket_endpoint(
    websocket: WebSocket,
    room: str,
    username: str = Query(..., min_length=2, max_length=30),
):
    if room not in ALLOWED_ROOMS:
        await websocket.close(code=4004, reason=f"Комната '{room}' не существует")
        return

    await websocket.accept()
    manager.connect(room, websocket)

    # 1. Отправляем историю новому участнику
    history = await get_history(room)
    for msg in history:
        await websocket.send_text(msg.model_dump_json())

    # 2. Уведомляем всех о входе
    join_msg = ChatMessage(type=MessageType.join, room=room, username=username,
                           text=f"{username} вошёл в чат")
    await publish_message(join_msg)

    # 3. Запускаем два параллельных таска:
    #    - слушаем Redis и рассылаем в WebSocket
    #    - слушаем WebSocket и публикуем в Redis
    redis_task = asyncio.create_task(_redis_to_ws(room, websocket))
    ws_task = asyncio.create_task(_ws_to_redis(room, username, websocket))

    try:
        # Ждём пока один из тасков завершится (обычно — разрыв соединения)
        done, pending = await asyncio.wait(
            [redis_task, ws_task],
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()
    except Exception as e:
        logger.error(f"WS error: {e}")
    finally:
        manager.disconnect(room, websocket)
        leave_msg = ChatMessage(type=MessageType.leave, room=room, username=username,
                                text=f"{username} покинул чат")
        await publish_message(leave_msg)


async def _redis_to_ws(room: str, websocket: WebSocket) -> None:
    """Получаем сообщения из Redis и отправляем в WebSocket."""
    async for raw in subscribe_to_room(room):
        try:
            await websocket.send_text(raw)
        except Exception:
            break


async def _ws_to_redis(room: str, username: str, websocket: WebSocket) -> None:
    """Получаем сообщения из WebSocket и публикуем в Redis."""
    async for data in websocket.iter_text():
        text = data.strip()
        if not text:
            continue
        if len(text) > settings.max_message_length:
            err = ChatMessage(type=MessageType.error, room=room, username="system",
                              text=f"Сообщение слишком длинное (макс. {settings.max_message_length} символов)")
            await websocket.send_text(err.model_dump_json())
            continue

        msg = ChatMessage(type=MessageType.message, room=room, username=username, text=text)
        await publish_message(msg)


@router.get("/rooms")
async def list_rooms():
    """Список доступных комнат и количество онлайн."""
    return {
        "rooms": [
            {"name": r, "online": manager.room_count(r)}
            for r in ALLOWED_ROOMS
        ]
    }


@router.get("/rooms/{room}/history")
async def room_history(room: str):
    """История последних сообщений комнаты."""
    if room not in ALLOWED_ROOMS:
        raise HTTPException(status_code=404, detail="Комната не найдена")
    history = await get_history(room)
    return {"room": room, "messages": [m.model_dump() for m in history]}
