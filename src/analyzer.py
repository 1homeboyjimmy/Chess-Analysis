import chess
import chess.engine
import yaml
import chess.pgn
import os
import logging
from dotenv import load_dotenv

# Загружаем переменные окружения из .env
load_dotenv()

logger = logging.getLogger(__name__)

class StockfishAnalyzer:
    def __init__(self, config_path="config.yaml"):
        # Сначала пытаемся загрузить из .env, затем из config.yaml
        stockfish_path = os.getenv('STOCKFISH_PATH')
        depth = os.getenv('STOCKFISH_DEPTH')
        movetime = os.getenv('STOCKFISH_MOVETIME')
        
        if stockfish_path is None or depth is None or movetime is None:
            # Fallback на config.yaml
            try:
                with open(config_path, "r") as f:
                    self.config = yaml.safe_load(f)
                stockfish_path = stockfish_path or self.config.get('stockfish_path')
                movetime = movetime or self.config.get('analysis_time', 0.3)
            except FileNotFoundError:
                logger.warning(f"Config file {config_path} not found. Using defaults.")
                stockfish_path = stockfish_path or "stockfish-windows-x86-64-avx2.exe"
                movetime = movetime or 0.3
        
        self.stockfish_path = stockfish_path
        self.depth = int(depth) if depth else 15
        self.movetime = float(movetime) if movetime else 0.3
        
        logger.info(f"Initializing Stockfish: path={self.stockfish_path}, depth={self.depth}, movetime={self.movetime}")
        
        if not os.path.exists(self.stockfish_path):
            raise FileNotFoundError(f"Stockfish executable not found at: {self.stockfish_path}")
        
        try:
            self.engine = chess.engine.SimpleEngine.popen_uci(self.stockfish_path)
            logger.info("Stockfish engine initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Stockfish engine: {e}")
            raise

    def evaluate_position(self, board, time_limit=None, depth=None):
        if time_limit is None:
            time_limit = self.movetime
        if depth is None:
            depth = self.depth
        
        try:
            # Используем depth, если указан, иначе time_limit
            if depth > 0:
                limit = chess.engine.Limit(depth=depth)
            else:
                limit = chess.engine.Limit(time=time_limit)
            
            info = self.engine.analyse(board, limit)
            score = info["score"].white().score(mate_score=10000)
            logger.debug(f"Position evaluated: score={score}")
            return score
        except Exception as e:
            logger.error(f"Error evaluating position: {e}")
            raise

    def close(self):
        try:
            self.engine.quit()
            logger.info("Stockfish engine closed")
        except Exception as e:
            logger.error(f"Error closing engine: {e}")