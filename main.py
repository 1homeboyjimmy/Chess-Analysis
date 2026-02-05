from src.fetcher import get_latest_game_pgn, get_recent_games
from src.lichess_fetcher import get_latest_classical_game_pgn, get_recent_games
from src.analyzer import StockfishAnalyzer
from src.evaluator import analyze_game
from src.chess_visualizer import generate_interactive_chess_report
from src.multi_report import generate_multi_game_report
import chess.pgn
import logging
import os
import sys
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()

def setup_logging():
    """Настраивает логирование на основе переменных окружения."""
    log_level = os.getenv('LOG_LEVEL', 'INFO').upper()
    log_file = os.getenv('LOG_FILE', 'chess_analyzer.log')
    
    # Создаём форматтер
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # Настраиваем корневой логгер
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level, logging.INFO))
    
    # Очищаем существующие обработчики
    root_logger.handlers.clear()
    
    # Консольный обработчик
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)
    
    # Файловый обработчик
    try:
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setLevel(getattr(logging, log_level, logging.INFO))
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)
    except Exception as e:
        print(f"⚠️ Не удалось настроить файловое логирование: {e}")
    
    return root_logger

def choose_source():
    """Запрашивает у пользователя выбор источника партий."""
    print("\nВыберите источник партий:")
    print("1. Chess.com")
    print("2. Lichess")
    
    while True:
        choice = input("Введите номер (1 или 2): ").strip()
        if choice == '1':
            return 'chesscom'
        elif choice == '2':
            return 'lichess'
        else:
            print("❌ Неверный выбор. Введите 1 или 2.")

def main():
    """Главная функция приложения."""
    logger = setup_logging()
    logger.info("=" * 60)
    logger.info("Chess Analyzer started")
    logger.info("=" * 60)
    
    try:
        # Выбор источника
        source = choose_source()
        source_name = "Chess.com" if source == 'chesscom' else "Lichess"
        
        username = input(f"\nВведите ваш ник на {source_name}: ").strip()
        
        if not username:
            print("❌ Имя пользователя не может быть пустым.")
            logger.error("Empty username provided")
            return
        
        logger.info(f"Processing request for user: {username} from {source_name}")
        
        # Получаем список последних партий
        try:
            print(f"\n📥 Загрузка списка последних партий с {source_name}...")
            if source == 'chesscom':
                games = get_recent_games(username, max_games=10)
            else:  # lichess
                games = get_recent_games(username, max_games=10)
            
            if not games:
                print(f"❌ Не найдено партий для пользователя '{username}' на {source_name}.")
                logger.error(f"No games found for user: {username}")
                return
            
            # Предоставляем выбор пользователю
            print(f"\n📋 Найдено {len(games)} последних партий:")
            for game in games:
                opponent = game['black'] if game['is_white'] else game['white']
                color = "Белые" if game['is_white'] else "Чёрные"
                mode_str = game.get('mode', '?')
                print(f"  {game['index']}. [{mode_str}] {color} vs {opponent} ({game['date']})")
            
            while True:
                try:
                    choice = input(f"\nВыберите номер партии для анализа (1-{len(games)}) или Enter для последней: ").strip()
                    if not choice:
                        selected_index = 0
                        break
                    selected_index = int(choice) - 1
                    if 0 <= selected_index < len(games):
                        break
                    else:
                        print(f"❌ Неверный номер. Введите число от 1 до {len(games)}.")
                except ValueError:
                    print("❌ Неверный ввод. Введите число или нажмите Enter.")
            
            selected_game = games[selected_index]
            pgn_str = selected_game['pgn']
            is_white = selected_game['is_white']
            
            print(f"✅ Выбрана партия #{selected_game['index']} ({'Белые' if is_white else 'Чёрные'} vs {selected_game['black'] if is_white else selected_game['white']})")
            logger.info(f"Game selected: #{selected_game['index']} from {source_name}. User plays as: {'White' if is_white else 'Black'}")
        except ValueError as e:
            print(f"❌ Ошибка при загрузке партии: {e}")
            logger.error(f"Failed to load game: {e}")
            return
        except Exception as e:
            print(f"❌ Неожиданная ошибка при загрузке партии: {e}")
            logger.exception("Unexpected error loading game")
            return

        # Инициализация анализатора
        try:
            analyzer = StockfishAnalyzer()
            logger.info("Stockfish analyzer initialized")
        except FileNotFoundError as e:
            print(f"❌ Ошибка: Stockfish не найден. Проверьте путь в .env или config.yaml")
            logger.error(f"Stockfish not found: {e}")
            return
        except Exception as e:
            print(f"❌ Ошибка при инициализации Stockfish: {e}")
            logger.exception("Failed to initialize Stockfish")
            return

        # Анализ игры
        try:
            results = analyze_game(pgn_str, analyzer, username)
            
            if not results:
                print("⚠️ Не удалось проанализировать ходы партии.")
                logger.warning("No results from game analysis")
                return
            
            print(f"\n📊 Анализ завершён. Проанализировано ходов: {len(results)}")
            print("\n📋 Краткая статистика:")
            
            # Подсчитываем статистику
            stats = {}
            for r in results:
                classification = r.get('classification', 'Unknown')
                stats[classification] = stats.get(classification, 0) + 1
            
            for classification, count in sorted(stats.items()):
                print(f"  {classification}: {count}")
            
            logger.info(f"Analysis complete. Total moves: {len(results)}")
            logger.debug(f"Statistics: {stats}")

            # Генерация агрегированного отчета по 10 партиям
            multi_report_path = None
            try:
                multi_output = "output/multi_report.html"
                def write_game_report(game, results):
                    out_dir = os.path.join("output", "games")
                    os.makedirs(out_dir, exist_ok=True)
                    out_file = os.path.join(out_dir, f"game_{game.get('index')}.html")
                    return generate_interactive_chess_report(
                        game.get('pgn', ''),
                        results,
                        output_file=out_file,
                        multi_report_path=multi_output,
                        open_browser=False
                    )
                multi_report_path = generate_multi_game_report(
                    games,
                    analyzer,
                    username,
                    output_file=multi_output,
                    report_writer=write_game_report
                )
                logger.info(f"Multi-game report generated: {multi_report_path}")
            except Exception as e:
                logger.warning(f"Failed to generate multi-game report: {e}")

            # Генерация отчета
            try:
                output_file = generate_interactive_chess_report(pgn_str, results, multi_report_path=multi_report_path)
                print(f"\n✅ Отчет сохранён: {output_file}")
                logger.info(f"Report generated: {output_file}")
            except Exception as e:
                print(f"❌ Ошибка при генерации отчета: {e}")
                logger.exception("Failed to generate report")
                return

        except Exception as e:
            print(f"❌ Ошибка при анализе игры: {e}")
            logger.exception("Error during game analysis")
            return
        finally:
            try:
                analyzer.close()
                logger.info("Stockfish analyzer closed")
            except Exception as e:
                logger.warning(f"Error closing analyzer: {e}")

    except KeyboardInterrupt:
        print("\n\n⚠️ Анализ прерван пользователем.")
        logger.info("Analysis interrupted by user")
    except Exception as e:
        print(f"\n❌ Критическая ошибка: {e}")
        logger.exception("Critical error in main")
    finally:
        logger.info("=" * 60)
        logger.info("Chess Analyzer finished")
        logger.info("=" * 60)


if __name__ == "__main__":
    main()