# Автотесты «Задач»

Перед каждой публикацией — оба набора, оба должны закончиться строкой `ИТОГО:  все проверки пройдены`.

- `test_ui.py` — интерфейс (телефон и ПК, часы теста зафиксированы).
- `test_sync.py` — синхронизация и выгрузка для бота на имитации GitHub (`ghmock.py`, токен `test-token`, настоящий GitHub не трогается).

## Запуск

```
pip install playwright --break-system-packages && python3 -m playwright install chromium
pkill -f ghmock.py; pkill -f http.server
python3 tests/test_ui.py
pkill -f ghmock.py; pkill -f http.server
python3 tests/test_sync.py
```

Тесты сами поднимают сервер на порту 8765 (раздаёт папку на уровень выше репозитория, приложение открывается по `/<имя папки>/`) и имитацию GitHub на 8771. Скриншоты и временные файлы — в `tests/_shots/` (в репозиторий не попадают).
