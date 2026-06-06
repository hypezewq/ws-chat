import json
import asyncio
import logging
from redis.asyncio import Redis, ConnectionPool
from app.core.config import settings
from app.core.models import ChatMessage

logger = logging.getLogger(__name__)

# Глобальный пул соединений — создаётся один раз при старте
_pool: ConnectionPool | None = None


def get_pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool.from_url(settings.redis_url, decode_responses=True)
    return _pool


def get_redis() -> Redis:
    return Redis(connection_pool=get_pool())


async def publish_message(msg: ChatMessage) -> None:
    """Публикуем сообщение в Redis канал комнаты."""
    async with get_redis() as r:
        channel = f"chat:{msg.room}"
        await r.publish(channel, msg.model_dump_json())

        # Сохраняем в историю (Redis List, последние N сообщений)
        if msg.type == "message":
            history_key = f"history:{msg.room}"
            await r.rpush(history_key, msg.model_dump_json())
            # Обрезаем до max_history элементов
            await r.ltrim(history_key, -settings.max_history, -1)
            # TTL 24 часа — история не хранится вечно
            await r.expire(history_key, 86400)


async def get_history(room: str) -> list[ChatMessage]:
    """Загружаем историю сообщений комнаты."""
    async with get_redis() as r:
        raw = await r.lrange(f"history:{room}", 0, -1)
    return [ChatMessage.model_validate_json(item) for item in raw]


async def subscribe_to_room(room: str):
    """
    Async генератор — подписываемся на канал комнаты
    и отдаём сообщения по одному.

    Использование:
        async for msg in subscribe_to_room("general"):
            await websocket.send_text(msg)
    """
    redis = get_redis()
    pubsub = redis.pubsub()
    await pubsub.subscribe(f"chat:{room}")

    try:
        async for raw_msg in pubsub.listen():
            if raw_msg["type"] == "message":
                yield raw_msg["data"]
    finally:
        await pubsub.unsubscribe(f"chat:{room}")
        await pubsub.aclose()
        await redis.aclose()
