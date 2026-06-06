# 💬 WS Chat

Real-time чат на WebSocket + Redis Pub/Sub. Поддерживает несколько комнат и горизонтальное масштабирование.

## Архитектура

```
Клиент A ──WS──┐
               ├── FastAPI ──publish──► Redis channel: chat:general
Клиент B ──WS──┘       │
                        └──subscribe──► рассылает всем клиентам
```

Ключевая идея: FastAPI не рассылает сообщения напрямую между соединениями.
Вместо этого каждое сообщение идёт через Redis — это позволяет запустить
несколько инстансов API и они всё равно будут в синхроне.

## Стек

- **FastAPI + WebSockets** — async WS соединения
- **Redis Pub/Sub** — рассылка между клиентами
- **Redis List** — хранение истории (последние 50 сообщений)
- **asyncio.create_task** — параллельное чтение WS и Redis

## Комнаты

- `general` — общий чат
- `python` — про Python
- `random` — флуд

## Запуск без Docker

```bash
# Нужен запущенный Redis
# Windows: https://github.com/microsoftarchive/redis/releases
# macOS:   brew install redis && brew services start redis
# Linux:   sudo apt install redis-server

pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Открой http://localhost:8000 — там встроенный чат-клиент.

## Запуск через Docker

```bash
docker compose up --build
```

## API

| Метод | URL | Описание |
|---|---|---|
| WS | /api/ws/{room}?username=X | Подключиться к комнате |
| GET | /api/rooms | Список комнат и онлайн |
| GET | /api/rooms/{room}/history | История сообщений |
| GET | /health | Статус и статистика |

## Что показывает этот проект

- WebSocket lifecycle (accept → send/receive → close)
- Redis Pub/Sub для рассылки между соединениями
- asyncio.wait + create_task для параллельных задач
- Горизонтальное масштабирование через брокер
- Автопереподключение на клиенте
