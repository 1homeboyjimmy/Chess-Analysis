# Chess Analyzer

Python‑приложение для анализа шахматных партий с Chess.com и Lichess.  
Генерирует интерактивные HTML‑отчёты с кастомной доской, графиком оценки, статистикой и удобной навигацией.  
Есть веб‑интерфейс (Flask) с выбором платформы, ником пользователя и списком партий.

## Возможности

- Анализ партий Stockfish (с настраиваемой глубиной/временем).
- Интерактивный HTML‑отчёт:
  - кастомная шахматная доска (без внешних библиотек),
  - график оценки с кликами по ходам,
  - подсветка ходов, стрелки, отметка мата,
  - карточки игроков и статистика точности.
- Выбор партии из последних игр (Chess.com / Lichess).
- Общий отчёт по последним партиям.
- Веб‑интерфейс для выбора платформы и запуска анализа.

## Требования

- Python 3.10+
- Stockfish (exe/бинарник)
- Доступ в интернет (для Chess.com / Lichess API)

## Установка

```bash
pip install -r requirements.txt
```

## Настройка

Создай `.env` (пример см. в `.env.example`):

```
STOCKFISH_PATH=stockfish-windows-x86-64-avx2.exe
STOCKFISH_DEPTH=15
STOCKFISH_MOVETIME=0.3
LOG_LEVEL=INFO
LOG_FILE=chess_analyzer.log
```

## Запуск (веб‑интерфейс)

```bash
python -m src.web_app
```

Открой в браузере:
```
http://127.0.0.1:5000
```

## Запуск (CLI)

```bash
python main.py
```

## Где лежат отчёты

- `output/` — основной отчёт и сводный отчёт
- `output/games/` — отчёты по конкретным партиям

## Публикация на GitHub (шаги)

1. Инициализируй git (если ещё не сделал):
   ```bash
   git init
   ```
2. Добавь файлы:
   ```bash
   git add .
   git commit -m "Initial commit"
   ```
3. Создай репозиторий на GitHub.
4. Привяжи и запушь:
   ```bash
   git remote add origin https://github.com/<user>/<repo>.git
   git branch -M main
   git push -u origin main
   ```

## Важно

- Не коммить `.env` (в репозитории он игнорируется).
- `node_modules/`, `output/`, логи и кэш также игнорируются.

