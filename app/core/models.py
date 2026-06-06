from pydantic import BaseModel, Field
from datetime import datetime, timezone
from enum import Enum


class MessageType(str, Enum):
    message = "message"    # обычное сообщение
    join = "join"          # пользователь вошёл
    leave = "leave"        # пользователь вышел
    error = "error"        # ошибка
    history = "history"    # история при подключении


class ChatMessage(BaseModel):
    type: MessageType
    room: str
    username: str
    text: str = ""
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
