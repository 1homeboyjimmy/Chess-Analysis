import requests
import chess.pgn
import logging
import json
from datetime import datetime

logger = logging.getLogger(__name__)

def get_recent_games(username, max_games=10):
    """
    Получает список последних партий пользователя с Lichess.
    Возвращает список словарей с информацией о партиях.
    """
    logger.info(f"Fetching recent games for user: {username}")
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (compatible; Chess Analyzer Bot 1.0)',
        'Accept': 'application/x-ndjson'
    }

    try:
        # Загружаем последние партии всех режимов (без perfType), чтобы показывать режим
        url = f"https://lichess.org/api/games/user/{username}?max={max_games}&pgnInJson=true"
        logger.debug(f"Requesting games from: {url}")
        response = requests.get(url, headers=headers, timeout=30, stream=True)

        if response.status_code == 404:
            error_msg = f"User '{username}' not found on Lichess."
            logger.error(error_msg)
            raise ValueError(error_msg)
        elif response.status_code == 403:
            error_msg = f"Access forbidden. API rate limit or account restriction for user '{username}'."
            logger.error(error_msg)
            raise ValueError(error_msg)
        elif response.status_code != 200:
            error_msg = f"API returned status code: {response.status_code}. Response: {response.text[:200]}"
            logger.error(error_msg)
            raise ValueError(error_msg)

        # Lichess API возвращает NDJSON (newline-delimited JSON)
        lines = []
        for raw in response.iter_lines(chunk_size=8192, decode_unicode=True):
            if not raw:
                continue
            line = raw.strip()
            if not line:
                continue
            lines.append(line)
            if len(lines) >= max_games:
                break

        if not lines:
            error_msg = f"No games found for user '{username}'."
            logger.error(error_msg)
            raise ValueError(error_msg)

        game_list = []
        for i, line in enumerate(lines[:max_games], 1):
            try:
                game_data = json.loads(line)
                
                # Извлекаем PGN
                pgn = game_data.get('pgn', '')
                if not pgn:
                    continue
                
                # Определяем игроков
                players = game_data.get('players', {})
                white_player = players.get('white', {})
                black_player = players.get('black', {})
                
                white_username = ''
                if isinstance(white_player, dict):
                    user_info = white_player.get('user', {})
                    if isinstance(user_info, dict):
                        white_username = user_info.get('name', '')
                    elif isinstance(user_info, str):
                        white_username = user_info
                
                black_username = ''
                if isinstance(black_player, dict):
                    user_info = black_player.get('user', {})
                    if isinstance(user_info, dict):
                        black_username = user_info.get('name', '')
                    elif isinstance(user_info, str):
                        black_username = user_info
                
                # Дата партии
                created_at = game_data.get('createdAt', 0)
                date_str = "Unknown"
                if created_at:
                    try:
                        dt = datetime.fromtimestamp(created_at / 1000)  # Lichess использует миллисекунды
                        date_str = dt.strftime("%Y-%m-%d %H:%M")
                    except Exception:
                        pass

                # Режим игры: speed / perf
                speed = game_data.get('speed', '') or ''
                perf = game_data.get('perf') or {}
                if isinstance(perf, dict):
                    perf_name = perf.get('name', '') or perf.get('key', '')
                else:
                    perf_name = str(perf) if perf else ''
                mode = perf_name or speed or '?'
                SPEED_NAMES = {
                    'ultrabullet': 'Ультрапуля', 'bullet': 'Пуля', 'blitz': 'Блиц',
                    'rapid': 'Рапид', 'classical': 'Классика', 'correspondence': 'Переписка'
                }
                mode = SPEED_NAMES.get(str(mode).lower(), mode) if mode else '?'
                
                is_white = white_username.lower() == username.lower() if white_username else False
                
                game_list.append({
                    'index': i,
                    'pgn': pgn,
                    'white': white_username or 'Unknown',
                    'black': black_username or 'Unknown',
                    'date': date_str,
                    'mode': mode,
                    'is_white': is_white
                })
            except json.JSONDecodeError as e:
                logger.warning(f"Failed to parse game {i}: {e}")
                continue
        
        if not game_list:
            error_msg = f"No valid games found for user '{username}'."
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        logger.info(f"Found {len(game_list)} recent games")
        return game_list
        
    except requests.exceptions.RequestException as e:
        error_msg = f"Network error while fetching game data from Lichess: {e}"
        logger.error(error_msg)
        raise ValueError(error_msg) from e
    except Exception as e:
        logger.error(f"Unexpected error in get_recent_games: {e}")
        raise


def get_recent_classical_games(username, max_games=10):
    """
    Backward-compatible wrapper (returns all modes, not only classical).
    """
    return get_recent_games(username, max_games=max_games)


def get_latest_classical_game_pgn(username):
    """
    Загружает PGN последней классической партии пользователя с Lichess.
    """
    games = get_recent_games(username, max_games=1)
    if not games:
        raise ValueError(f"No games found for user '{username}'.")
    
    game = games[0]
    return game['pgn'], game['is_white']
