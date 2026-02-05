import requests
import chess.pgn
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

def get_recent_games(username, max_games=10):
    """
    Получает список последних партий пользователя с Chess.com.
    Возвращает список словарей с информацией о партиях.
    """
    logger.info(f"Fetching recent games for user: {username}")
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (compatible; Chess Analyzer Bot 1.0)'
    }

    try:
        url = f"https://api.chess.com/pub/player/{username}/games/archives"
        logger.debug(f"Requesting archives from: {url}")
        response = requests.get(url, headers=headers, timeout=10)

        if response.status_code == 404:
            error_msg = f"User '{username}' not found on Chess.com."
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

        try:
            archives_data = response.json()
        except requests.exceptions.JSONDecodeError as e:
            error_msg = f"API did not return valid JSON. Response: {response.text[:200]}"
            logger.error(error_msg)
            raise ValueError(error_msg) from e

        archives = archives_data.get('archives')

        if not archives:
            error_msg = f"No archives found for user '{username}'."
            logger.error(error_msg)
            raise ValueError(error_msg)

        # Получаем игры из последних архивов (начиная с самого свежего)
        all_games = []
        for archive_url in reversed(archives[-3:]):  # Последние 3 месяца
            try:
                games_response = requests.get(archive_url, headers=headers, timeout=10)
                if games_response.status_code == 200:
                    games_data = games_response.json()
                    games = games_data.get('games', [])
                    all_games.extend(games)
                    if len(all_games) >= max_games:
                        break
            except Exception as e:
                logger.warning(f"Error fetching games from {archive_url}: {e}")
                continue

        if not all_games:
            error_msg = f"No games found for user '{username}'."
            logger.error(error_msg)
            raise ValueError(error_msg)

        # Берем последние max_games игр
        recent_games = all_games[-max_games:]
        
        # Сопоставление time_class Chess.com с читаемыми названиями
        TIME_CLASS_NAMES = {
            'blitz': 'Блиц',
            'rapid': 'Рапид',
            'bullet': 'Пуля',
            'daily': 'Дневные',
        }

        # Форматируем информацию о партиях
        game_list = []
        for i, game in enumerate(reversed(recent_games), 1):
            white = game.get('white', {}).get('username', 'Unknown')
            black = game.get('black', {}).get('username', 'Unknown')
            end_time = game.get('end_time', 0)
            time_class = game.get('time_class', '')
            time_control = game.get('time_control', '')
            
            # Режим игры: time_class + time_control (напр. "10+0")
            mode = TIME_CLASS_NAMES.get(time_class, time_class or '?')
            if time_control:
                # "600" -> "10+0", "60" -> "1+0", "60+1" -> "1+1", "1/86400" -> daily
                try:
                    tc = str(time_control).strip()
                    if '/' in tc:
                        mode = f"{mode} (daily)"
                    else:
                        parts = tc.split('+')
                        sec = int(parts[0])
                        inc = int(parts[1]) if len(parts) > 1 else 0
                        mode = f"{mode} {sec // 60}+{inc}"
                except (ValueError, IndexError, TypeError):
                    mode = f"{mode} {time_control}"
            
            # Форматируем дату
            date_str = "Unknown"
            if end_time:
                try:
                    dt = datetime.fromtimestamp(end_time)
                    date_str = dt.strftime("%Y-%m-%d %H:%M")
                except Exception:
                    pass
            
            game_list.append({
                'index': i,
                'pgn': game.get('pgn', ''),
                'white': white,
                'black': black,
                'date': date_str,
                'mode': mode,
                'is_white': white.lower() == username.lower()
            })
        
        logger.info(f"Found {len(game_list)} recent games")
        return game_list
        
    except requests.exceptions.RequestException as e:
        error_msg = f"Network error while fetching game data: {e}"
        logger.error(error_msg)
        raise ValueError(error_msg) from e
    except Exception as e:
        logger.error(f"Unexpected error in get_recent_games: {e}")
        raise


def get_latest_game_pgn(username):
    """
    Загружает PGN последней партии пользователя с Chess.com.
    """
    games = get_recent_games(username, max_games=1)
    if not games:
        raise ValueError(f"No games found for user '{username}'.")
    
    game = games[0]
    return game['pgn'], game['is_white']