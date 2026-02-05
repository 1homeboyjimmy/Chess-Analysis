"""
Модуль для вычисления статистики по шахматной партии.
"""
import chess
import chess.pgn
import io
import logging

logger = logging.getLogger(__name__)


def count_pieces(board):
    """Подсчитывает количество фигур на доске (без королей)."""
    count = 0
    for square in chess.SQUARES:
        piece = board.piece_at(square)
        if piece and piece.piece_type != chess.KING:
            count += 1
    return count


def determine_game_phase(board):
    """
    Определяет фазу игры на основе количества фигур.
    Возвращает: 'opening', 'middlegame', 'endgame'
    """
    piece_count = count_pieces(board)
    
    if piece_count >= 20:
        return 'opening'  # Дебют: много фигур
    elif piece_count >= 10:
        return 'middlegame'  # Миттельшпиль: среднее количество фигур
    else:
        return 'endgame'  # Эндшпиль: мало фигур


def analyze_game_phases(pgn_str, results):
    """
    Анализирует партию по фазам и возвращает статистику ошибок по фазам.
    """
    logger.info("Analyzing game phases")
    
    pgn_reader = io.StringIO(pgn_str)
    game = chess.pgn.read_game(pgn_reader)
    
    if game is None:
        return None
    
    board = game.board()
    phase_stats = {
        'opening': {'moves': 0, 'mistakes': 0, 'blunders': 0, 'inaccuracies': 0},
        'middlegame': {'moves': 0, 'mistakes': 0, 'blunders': 0, 'inaccuracies': 0},
        'endgame': {'moves': 0, 'mistakes': 0, 'blunders': 0, 'inaccuracies': 0}
    }
    
    move_index = 0
    for node in game.mainline():
        if move_index >= len(results):
            break
            
        phase = determine_game_phase(board)
        result = results[move_index]
        classification = result.get('classification', '')
        
        phase_stats[phase]['moves'] += 1
        
        if classification == 'Mistake':
            phase_stats[phase]['mistakes'] += 1
        elif classification == 'Blunder':
            phase_stats[phase]['blunders'] += 1
        elif classification == 'Inaccuracy':
            phase_stats[phase]['inaccuracies'] += 1
        
        board.push(node.move)
        move_index += 1
    
    return phase_stats


def find_best_move(results):
    """Находит ход с наименьшим delta (самый точный ход)."""
    if not results:
        return None
    
    best_move = min(results, key=lambda x: x.get('delta', float('inf')))
    return best_move


def find_worst_move(results):
    """Находит ход с наибольшим delta (самая большая ошибка)."""
    if not results:
        return None
    
    worst_move = max(results, key=lambda x: x.get('delta', 0))
    return worst_move


def calculate_accuracy_by_color(pgn_str, results):
    """
    Вычисляет статистику точности ходов для белых и черных отдельно.
    """
    logger.info("Calculating accuracy by color")
    
    pgn_reader = io.StringIO(pgn_str)
    game = chess.pgn.read_game(pgn_reader)
    
    if game is None:
        return None
    
    board = game.board()
    stats = {
        'white': {'Best': 0, 'Excellent': 0, 'Good': 0, 'Inaccuracy': 0, 'Mistake': 0, 'Blunder': 0, 'total': 0, 'total_delta': 0},
        'black': {'Best': 0, 'Excellent': 0, 'Good': 0, 'Inaccuracy': 0, 'Mistake': 0, 'Blunder': 0, 'total': 0, 'total_delta': 0}
    }
    
    move_index = 0
    for node in game.mainline():
        if move_index >= len(results):
            break
        
        # Определяем, кто делает ход
        is_white = board.turn == chess.WHITE
        color = 'white' if is_white else 'black'
        
        result = results[move_index]
        classification = result.get('classification', '')
        delta = result.get('delta', 0)
        
        if classification in stats[color]:
            stats[color][classification] += 1
        stats[color]['total'] += 1
        stats[color]['total_delta'] += delta
        
        board.push(node.move)
        move_index += 1
    
    # Вычисляем среднюю точность, % точных ходов, % бландеров
    for color in ['white', 'black']:
        total = stats[color]['total']
        if total > 0:
            stats[color]['avg_delta'] = stats[color]['total_delta'] / total
            accurate = stats[color]['Best'] + stats[color]['Excellent']
            stats[color]['pct_accurate'] = round(100.0 * accurate / total, 1)
            stats[color]['pct_blunders'] = round(100.0 * stats[color]['Blunder'] / total, 1)
        else:
            stats[color]['avg_delta'] = 0
            stats[color]['pct_accurate'] = 0
            stats[color]['pct_blunders'] = 0
    
    return stats


def calculate_phase_accuracy(pgn_str, results):
    """
    Вычисляет среднюю точность ходов (средний delta) для каждого игрока по фазам.
    """
    logger.info("Calculating phase accuracy")
    
    pgn_reader = io.StringIO(pgn_str)
    game = chess.pgn.read_game(pgn_reader)
    
    if game is None:
        return None
    
    board = game.board()
    phase_accuracy = {
        'opening': {'white': {'total': 0, 'delta_sum': 0}, 'black': {'total': 0, 'delta_sum': 0}},
        'middlegame': {'white': {'total': 0, 'delta_sum': 0}, 'black': {'total': 0, 'delta_sum': 0}},
        'endgame': {'white': {'total': 0, 'delta_sum': 0}, 'black': {'total': 0, 'delta_sum': 0}}
    }
    
    move_index = 0
    for node in game.mainline():
        if move_index >= len(results):
            break
        
        phase = determine_game_phase(board)
        is_white = board.turn == chess.WHITE
        color = 'white' if is_white else 'black'
        
        result = results[move_index]
        delta = result.get('delta', 0)
        
        phase_accuracy[phase][color]['total'] += 1
        phase_accuracy[phase][color]['delta_sum'] += delta
        
        board.push(node.move)
        move_index += 1
    
    # Вычисляем средние значения
    for phase in ['opening', 'middlegame', 'endgame']:
        for color in ['white', 'black']:
            total = phase_accuracy[phase][color]['total']
            if total > 0:
                phase_accuracy[phase][color]['avg_delta'] = phase_accuracy[phase][color]['delta_sum'] / total
            else:
                phase_accuracy[phase][color]['avg_delta'] = 0
    
    return phase_accuracy


def extract_player_info(pgn_str):
    """
    Извлекает информацию об игроках из PGN (ник, рейтинг).
    """
    logger.info("Extracting player info from PGN")
    
    pgn_reader = io.StringIO(pgn_str)
    game = chess.pgn.read_game(pgn_reader)
    
    if game is None:
        return None
    
    white_name = game.headers.get('White', 'Unknown')
    black_name = game.headers.get('Black', 'Unknown')
    white_elo = game.headers.get('WhiteElo', '?')
    black_elo = game.headers.get('BlackElo', '?')
    
    # Пытаемся преобразовать рейтинг в число
    try:
        white_elo_int = int(white_elo) if white_elo != '?' else None
    except (ValueError, TypeError):
        white_elo_int = None
    
    try:
        black_elo_int = int(black_elo) if black_elo != '?' else None
    except (ValueError, TypeError):
        black_elo_int = None
    
    return {
        'white': {'name': white_name, 'elo': white_elo_int, 'elo_str': str(white_elo)},
        'black': {'name': black_name, 'elo': black_elo_int, 'elo_str': str(black_elo)}
    }


def calculate_compact_distribution(pgn_str, results):
    """
    Считает компактное распределение ходов по категориям Good/Bad и по классам.
    Возвращает структуру с подсчетами для белых и черных.
    """
    logger.info("Calculating compact distribution")

    pgn_reader = io.StringIO(pgn_str)
    game = chess.pgn.read_game(pgn_reader)

    if game is None:
        return None

    board = game.board()
    distribution = {
        'white': {
            'good_total': 0,
            'bad_total': 0,
            'by_class': {}
        },
        'black': {
            'good_total': 0,
            'bad_total': 0,
            'by_class': {}
        }
    }

    good_classes = {'Best', 'Excellent', 'Good'}
    bad_classes = {'Inaccuracy', 'Mistake', 'Blunder'}

    move_index = 0
    for node in game.mainline():
        if move_index >= len(results):
            break

        is_white = board.turn == chess.WHITE
        color = 'white' if is_white else 'black'
        classification = results[move_index].get('classification', 'Unknown')

        distribution[color]['by_class'][classification] = (
            distribution[color]['by_class'].get(classification, 0) + 1
        )

        if classification in good_classes:
            distribution[color]['good_total'] += 1
        elif classification in bad_classes:
            distribution[color]['bad_total'] += 1

        board.push(node.move)
        move_index += 1

    return distribution
