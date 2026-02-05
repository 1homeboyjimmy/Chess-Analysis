import chess
import chess.pgn
import io
import logging

logger = logging.getLogger(__name__)


def classify_move(delta, before_score=None):
    """
    Улучшенная классификация ходов с учетом контекста позиции.
    Ошибка в проигранной позиции может быть менее значима.
    """
    # Адаптивные пороги в зависимости от оценки позиции
    # Если позиция уже проиграна (очень отрицательная оценка), 
    # ошибки менее критичны
    context_factor = 1.0
    if before_score is not None:
        abs_score = abs(before_score)
        # Если позиция сильно проиграна (>500 cp), увеличиваем пороги
        if abs_score > 500:
            context_factor = 1.5
        elif abs_score > 300:
            context_factor = 1.2
    
    adjusted_delta = delta / context_factor
    
    if adjusted_delta <= 10:
        return "Best"
    elif adjusted_delta <= 30:
        return "Excellent"
    elif adjusted_delta <= 50:
        return "Good"
    elif adjusted_delta <= 100:
        return "Inaccuracy"
    elif adjusted_delta <= 300:
        return "Mistake"
    else:
        return "Blunder"


def analyze_game(pgn_str, analyzer, username):
    """
    Анализирует игру и возвращает результаты для каждого хода.
    """
    logger.info(f"Starting game analysis for user: {username}")
    
    try:
        pgn_reader = io.StringIO(pgn_str)
        game = chess.pgn.read_game(pgn_reader)
        
        if game is None:
            raise ValueError("Failed to parse PGN. Invalid format.")
        
        board = game.board()
        results = []
        move_number = 0

        for node in game.mainline():
            move = node.move
            move_number += 1

            try:
                # Получаем SAN до хода
                san = board.san(move)

                # Оценка до хода
                before_score = analyzer.evaluate_position(board)
                logger.debug(f"Move {move_number} ({san}): before_score={before_score}")

                # Делаем ход
                board.push(move)

                # Оценка после хода
                after_score = analyzer.evaluate_position(board)
                logger.debug(f"Move {move_number} ({san}): after_score={after_score}")

                # Игрок, который сделал ход — тот, кто был "на очереди" до этого
                player_is_white = not board.turn

                # Вычисляем разницу в пользу того, кто сделал ход
                if player_is_white:
                    score_diff = before_score - after_score
                else:
                    score_diff = after_score - before_score

                # Используем улучшенную классификацию с учетом контекста
                classification = classify_move(max(0, score_diff), before_score)

                results.append({
                    "move_uci": move.uci(),
                    "san": san,
                    "classification": classification,
                    "delta": max(0, score_diff),
                    "before_score": before_score,
                    "after_score": after_score,
                    "move_number": move_number
                })
                
                logger.debug(f"Move {move_number} classified as: {classification} (delta={score_diff:.1f})")

            except Exception as e:
                logger.error(f"Error analyzing move {move_number}: {e}")
                # Продолжаем анализ даже при ошибке на одном ходе
                results.append({
                    "move_uci": move.uci() if move else "unknown",
                    "san": "error",
                    "classification": "Error",
                    "delta": 0,
                    "before_score": 0,
                    "after_score": 0,
                    "move_number": move_number
                })
                if move:
                    board.push(move)

        logger.info(f"Analysis complete. Total moves analyzed: {len(results)}")
        return results
        
    except Exception as e:
        logger.error(f"Critical error in analyze_game: {e}")
        raise