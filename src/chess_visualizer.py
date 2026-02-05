import chess
import io
import os
import json
import re
import math
import webbrowser
import logging
import urllib.parse
from src.statistics import (
    calculate_accuracy_by_color,
    extract_player_info,
    calculate_compact_distribution
)

logger = logging.getLogger(__name__)


def generate_interactive_chess_report(
    pgn_str,
    results,
    output_file="output/chess_report.html",
    multi_report_path=None,
    back_link=None,
    open_browser=True,
):
    """
    Генерирует интерактивный HTML-отчет с кастомной доской и графиком оценки.
    """
    logger.info(f"Generating interactive chess report: {output_file}")

    try:
        os.makedirs(os.path.dirname(output_file), exist_ok=True)

        pgn_reader = io.StringIO(pgn_str)
        game = chess.pgn.read_game(pgn_reader)

        if game is None:
            raise ValueError("Failed to parse PGN")

        accuracy_stats = calculate_accuracy_by_color(pgn_str, results)
        player_info = extract_player_info(pgn_str)
        compact_distribution = calculate_compact_distribution(pgn_str, results)
        phase_details = _calculate_phase_details(pgn_str, results)

        best_move_uci = ""
        if results:
            best_move = min(results, key=lambda r: r.get("delta", 0))
            best_move_uci = best_move.get("move_uci", "")

        piece_sets = {
            "merida": _load_piece_svgs("merida"),
            "staunton": _load_piece_svgs("wikipedia"),
            "alpha": _load_piece_svgs("alpha"),
        }

        analysis_username = os.getenv("ANALYSIS_USERNAME", "").strip()
        white_name = player_info.get("white", {}).get("name", "")
        black_name = player_info.get("black", {}).get("name", "")
        analysis_side = "white"
        if analysis_username:
            if analysis_username.lower() == white_name.lower():
                analysis_side = "white"
            elif analysis_username.lower() == black_name.lower():
                analysis_side = "black"

        # Плашки оценки ходов (как на Chess.com)
        CLASSIFICATION_TO_BADGE = {
            "Best": "!",
            "Excellent": "",
            "Good": "",
            "Inaccuracy": "?!",
            "Mistake": "?",
            "Blunder": "??",
            "Strange": "?!",
            "Clown": "??",
            "Error": "",
        }

        def material_count(board, color):
            values = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
            total = 0
            for sq in chess.SQUARES:
                piece = board.piece_at(sq)
                if piece and piece.color == color:
                    total += values.get(piece.piece_type, 0)
            return total

        def parse_clock_seconds(comment):
            if not comment:
                return None
            if isinstance(comment, (list, tuple)):
                comment = " ".join([str(c) for c in comment if c])
            match = re.search(r"\[%clk\s+([0-9:]+)\]", str(comment))
            if not match:
                return None
            parts = match.group(1).split(":")
            try:
                if len(parts) == 3:
                    h, m, s = parts
                    return int(h) * 3600 + int(m) * 60 + int(s)
                if len(parts) == 2:
                    m, s = parts
                    return int(m) * 60 + int(s)
                if len(parts) == 1:
                    return int(parts[0])
            except Exception:
                return None
            return None

        # Формируем FEN после каждого хода и фиксируем потери материала
        board = game.board()
        fens_after = []
        material_losses = []
        clocks_after = []
        checkmate_flags = []
        mated_colors = []
        for node in game.mainline():
            mover_color = board.turn
            before_mat = material_count(board, mover_color)
            board.push(node.move)
            after_mat = material_count(board, mover_color)
            material_losses.append(max(0, before_mat - after_mat))
            fens_after.append(board.fen())
            comment_text = getattr(node, "comment", None)
            if comment_text is None and hasattr(node, "comments"):
                comment_text = node.comments
            clocks_after.append(parse_clock_seconds(comment_text))
            if board.is_checkmate():
                checkmate_flags.append(True)
                mated_colors.append("white" if board.turn == chess.WHITE else "black")
            else:
                checkmate_flags.append(False)
                mated_colors.append(None)

        # Преобразуем результаты в JSON-безопасный формат
        safe_results = []
        for idx, r in enumerate(results):
            cl = r.get("classification", "Unknown")
            move_number = r.get("move_number", 0)
            is_theory = (
                move_number <= 10
                and cl in ("Best", "Excellent", "Good")
                and r.get("delta", 0) <= 30
            )
            loss = material_losses[idx] if idx < len(material_losses) else 0
            is_brilliant = (
                loss >= 1
                and cl in ("Best", "Excellent")
                and r.get("delta", 0) <= 20
            )
            safe_result = {
                "move_uci": r.get("move_uci", ""),
                "san": r.get("san", ""),
                "classification": cl,
                "badge": "!!" if is_brilliant else CLASSIFICATION_TO_BADGE.get(cl, ""),
                "delta": r.get("delta", 0),
                "move_number": move_number,
                "move_color": "white" if move_number % 2 == 1 else "black",
                "is_theory": is_theory,
                "is_brilliant": is_brilliant,
                "best_move_uci": r.get("best_move_uci", ""),
                "clock": clocks_after[idx] if idx < len(clocks_after) else None,
                "checkmate": checkmate_flags[idx] if idx < len(checkmate_flags) else False,
                "mated_color": mated_colors[idx] if idx < len(mated_colors) else None,
                "fen_after": fens_after[idx] if idx < len(fens_after) else (fens_after[-1] if fens_after else "")
            }
            if 'after_score' in r:
                safe_result["after_score"] = r['after_score'] / 100.0
            else:
                safe_result["after_score"] = 0.0
            safe_results.append(safe_result)

        multi_link = ""
        if multi_report_path:
            try:
                rel = os.path.relpath(multi_report_path, os.path.dirname(output_file)).replace("\\\\", "/")
                multi_link = f"<a class='btn' href='{rel}'>Общий анализ 10 партий</a>"
            except Exception:
                multi_link = ""
        back_link_html = f"<a class='btn' href='{back_link}'>← Назад к списку</a>" if back_link else ""

        html = f"""
    <!DOCTYPE html>
    <html lang="ru">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Шахматный анализ - Chess Analyzer</title>
        <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
        <style>
            * {{
                margin: 0;
                padding: 0;
                box-sizing: border-box;
            }}

            body {{
                font-family: 'Segoe UI', Arial, sans-serif;
                font-size: 20px;
                background: linear-gradient(135deg, #1a1a1a 0%, #2d2d2d 100%);
                color: #e8e8e8;
                padding: 20px;
                min-height: 100vh;
            }}

            body.theme-dark {{
                --light-square: #c49a6c;
                --dark-square: #7a5230;
                --accent: #f0d9b5;
            }}

            body.theme-light {{
                --light-square: #f0d9b5;
                --dark-square: #b58863;
                --accent: #b58863;
            }}

            .container {{
                max-width: 1400px;
                margin: 0 auto;
                background: #252525;
                border-radius: 12px;
                padding: 30px;
                box-shadow: 0 8px 32px rgba(0, 0, 0, 0.5);
            }}

            h1 {{
                color: #f0d9b5;
                text-align: center;
                margin-bottom: 20px;
                font-size: 2.6em;
                text-shadow: 2px 2px 4px rgba(0, 0, 0, 0.5);
            }}

            h2 {{
                color: #f0d9b5;
                margin: 20px 0 10px;
                font-size: 1.35em;
            }}

            .layout {{
                display: grid;
                grid-template-columns: 520px 1fr;
                gap: 30px;
                align-items: start;
            }}

            .board-wrapper {{
                background: #1f1f1f;
                border-radius: 12px;
                padding: 15px;
                box-shadow: 0 4px 16px rgba(0, 0, 0, 0.3);
            }}

            .board-row {{
                display: flex;
                gap: 12px;
                align-items: stretch;
            }}

            .board-frame {{
                position: relative;
                width: min(520px, 90vw);
                aspect-ratio: 1 / 1;
                border-radius: 8px;
                overflow: hidden;
                border: 1px solid #3d3d3d;
            }}

            .eval-scale {{
                width: 36px;
                position: relative;
                border-radius: 6px;
                background: #151515;
                border: 1px solid #3d3d3d;
            }}

            .eval-track {{
                position: absolute;
                inset: 6px;
                border-radius: 4px;
                background: #0f0f0f;
                overflow: hidden;
            }}

            .eval-fill {{
                position: absolute;
                left: 0;
                width: 100%;
                background: #f2f2f2;
                transition: height 0.18s ease, top 0.18s ease;
            }}

            .eval-fill.black {{
                background: #0f0f0f;
            }}

            .eval-marker {{
                position: absolute;
                left: 4px;
                right: 4px;
                height: 6px;
                background: #f0d9b5;
                border-radius: 4px;
                box-shadow: 0 0 6px rgba(240, 217, 181, 0.7);
                transform: translateY(-50%);
                transition: top 0.18s ease;
            }}

            .eval-label {{
                position: absolute;
                left: 50%;
                transform: translate(-50%, -50%);
                font-size: 13px;
                padding: 2px 4px;
                border-radius: 4px;
                background: rgba(0,0,0,0.6);
                color: #fff;
                white-space: nowrap;
                transition: top 0.18s ease;
            }}

            .eval-tick {{
                position: absolute;
                left: 50%;
                transform: translateX(-50%);
                font-size: 11px;
                color: #bfbfbf;
            }}

            #board {{
                width: 100%;
                height: 100%;
                display: grid;
                grid-template-columns: repeat(8, 1fr);
                grid-template-rows: repeat(8, 1fr);
            }}

            #arrow-layer {{
                position: absolute;
                inset: 0;
                width: 100%;
                height: 100%;
                pointer-events: none;
            }}

            .square {{
                display: flex;
                align-items: center;
                justify-content: center;
                font-size: clamp(22px, 4vw, 44px);
                position: relative;
                user-select: none;
            }}

            .square.light {{ background: var(--light-square); }}
            .square.dark {{ background: var(--dark-square); }}
            .square.highlight-from {{ box-shadow: inset 0 0 0 999px rgba(255, 235, 59, 0.35); }}
            .square.highlight-to {{ box-shadow: inset 0 0 0 999px rgba(255, 235, 59, 0.55); }}
            .square.king-mated {{ box-shadow: inset 0 0 0 999px rgba(244, 67, 54, 0.55); }}

            .piece {{
                width: 100%;
                height: 100%;
                display: flex;
                align-items: center;
                justify-content: center;
            }}

            .piece img {{
                width: 80%;
                height: 80%;
                filter: drop-shadow(0 2px 2px rgba(0,0,0,0.4));
                user-select: none;
                pointer-events: none;
            }}

            .piece-badge {{
                position: absolute;
                top: 4px;
                left: 4px;
                background: rgba(0, 0, 0, 0.55);
                color: #fff;
                font-size: 12px;
                padding: 2px 4px;
                border-radius: 4px;
            }}

            .square .coord {{
                position: absolute;
                font-size: 10px;
                color: rgba(0, 0, 0, 0.55);
                bottom: 2px;
                right: 4px;
                pointer-events: none;
            }}

            .square.dark .coord {{
                color: rgba(255, 255, 255, 0.7);
            }}

            .moves-container {{
                margin-top: 15px;
                display: grid;
                grid-template-columns: repeat(auto-fill, minmax(110px, 1fr));
                gap: 8px;
            }}

            .move {{
                padding: 8px 10px;
                border: 1px solid #4a4a4a;
                border-radius: 6px;
                cursor: pointer;
                text-align: center;
                font-weight: 600;
                background: #2d2d2d;
                transition: all 0.2s ease;
            }}

            .move:hover {{
                background: #3a3a3a;
            }}

            .move.active {{
                border-color: #f0d9b5;
                box-shadow: 0 0 10px rgba(240, 217, 181, 0.4);
            }}

            .move.best {{ color: #4caf50; }}
            .move.excellent {{ color: #8bc34a; }}
            .move.good {{ color: #cddc39; }}
            .move.inaccuracy {{ color: #ff9800; }}
            .move.mistake {{ color: #f44336; }}
            .move.blunder {{ color: #d32f2f; }}
            .move.theory {{ color: #a8742a; }}
            .move.brilliant {{ color: #00e5ff; }}

            .move .move-badge {{
                font-size: 0.85em;
                margin-left: 2px;
                opacity: 0.9;
            }}

            .move .move-badge.theory {{
                color: #a8742a;
            }}

            .chart-card {{
                background: #2d2d2d;
                border-radius: 10px;
                padding: 15px;
                margin-top: 20px;
                border: 1px solid #3d3d3d;
            }}

            .controls {{
                display: flex;
                gap: 12px;
                align-items: center;
                margin-bottom: 10px;
                flex-wrap: wrap;
            }}

            .control-label {{
                font-size: 15px;
                color: #bfbfbf;
            }}

            select, .btn {{
                background: #2d2d2d;
                color: #f0d9b5;
                border: 1px solid #4a4a4a;
                border-radius: 6px;
                padding: 6px 10px;
                cursor: pointer;
            }}

            .nav-buttons {{
                margin-top: 10px;
                display: flex;
                gap: 8px;
                flex-wrap: wrap;
            }}

            .nav-btn {{
                background: #f0c34a;
                color: #2b1e05;
                border: 1px solid #d1a73b;
                border-radius: 10px;
                padding: 6px 12px;
                font-weight: 700;
                cursor: pointer;
                box-shadow: inset 0 -2px 0 rgba(0, 0, 0, 0.2);
            }}

            .phase-row.active {{
                background: rgba(240, 217, 181, 0.12);
            }}

            .phase-row.hidden {{
                display: none;
            }}

            .chart-container {{
                height: 260px;
            }}

            .player-info {{
                display: grid;
                grid-template-columns: 1fr 1fr;
                gap: 16px;
                margin-bottom: 15px;
            }}

            .player-card {{
                background: #2d2d2d;
                padding: 14px;
                border-radius: 8px;
                border: 1px solid #4a4a4a;
            }}

            .player-card h3 {{
                color: #f0d9b5;
                margin-bottom: 8px;
                font-size: 1.2em;
            }}

            .player-card .elo {{
                color: #8bc34a;
                font-weight: bold;
                font-size: 1.1em;
            }}

            .player-card .metric {{
                margin-top: 4px;
                color: #cfd8dc;
                font-size: 1.05em;
            }}

            .value {{
                color: #f0d9b5;
                font-weight: 700;
            }}

            .analysis-row {{
                display: flex;
                justify-content: space-between;
                align-items: center;
                padding: 6px 0;
                border-bottom: 1px dashed #3d3d3d;
            }}

            .analysis-row:last-child {{
                border-bottom: none;
            }}

            .analysis-list {{
                margin: 6px 0 0 16px;
                color: #cfd8dc;
                font-size: 0.95em;
            }}

            .distribution {{
                display: grid;
                grid-template-columns: 1fr 1fr;
                gap: 12px;
                margin-top: 10px;
            }}

            .dist-card {{
                background: #2d2d2d;
                padding: 12px;
                border-radius: 8px;
                border: 1px solid #3d3d3d;
            }}

            .dist-row {{
                display: flex;
                justify-content: space-between;
                align-items: center;
                padding: 6px 0;
                border-bottom: 1px dashed #3d3d3d;
            }}

            .dist-row:last-child {{
                border-bottom: none;
            }}

            .icon {{
                display: inline-block;
                width: 10px;
                height: 10px;
                border-radius: 50%;
                margin-right: 6px;
            }}

            .icon.good {{ background: #4caf50; }}
            .icon.bad {{ background: #e53935; }}
            .icon.best {{ background: #8bc34a; }}
            .icon.excellent {{ background: #cddc39; }}
            .icon.inaccuracy {{ background: #ff9800; }}
            .icon.mistake {{ background: #f44336; }}
            .icon.blunder {{ background: #d32f2f; }}
            .icon.strange {{ background: #9c27b0; }}
            .icon.clown {{ background: #00bcd4; }}

            @media (max-width: 1100px) {{
                .layout {{
                    grid-template-columns: 1fr;
                }}
                #board {{
                    width: 100%;
                    height: 100%;
                    aspect-ratio: 1 / 1;
                }}
            }}
        </style>
    </head>
    <body>
        <div class="container">
            <h1>♔ Анализ шахматной партии ♚</h1>

            <div class="controls">
                <span class="control-label">Стиль фигур:</span>
                <select id="piece-style">
                    <option value="merida">Merida</option>
                    <option value="staunton">Staunton</option>
                    <option value="alpha">Alpha</option>
                </select>
                <span class="control-label">Перспектива:</span>
                <select id="analysis-side">
                    <option value="white">Белые — {player_info.get("white", {}).get("name", "")}</option>
                    <option value="black">Чёрные — {player_info.get("black", {}).get("name", "")}</option>
                </select>
                <button id="flip-board" class="btn">Перевернуть</button>
                {back_link_html}
                {multi_link}
                <button id="toggle-theme" class="btn">Тема</button>
            </div>

            {_generate_player_cards_html(player_info, accuracy_stats, compact_distribution)}

            <div class="layout">
                <div class="board-wrapper">
                    <div class="board-row">
                        <div class="board-frame">
                            <div id="board"></div>
                            <svg id="arrow-layer" viewBox="0 0 100 100" preserveAspectRatio="none">
                                <defs>
                                    <filter id="arrowShadow" x="-50%" y="-50%" width="200%" height="200%">
                                        <feDropShadow dx="0" dy="1" stdDeviation="1.5" flood-color="rgba(0,0,0,0.45)"/>
                                    </filter>
                                    <marker id="arrowhead-green" markerWidth="7" markerHeight="7" refX="5" refY="3.5" orient="auto">
                                        <path d="M0,0 L7,3.5 L0,7 Z" fill="#8bc34a"></path>
                                    </marker>
                                    <marker id="arrowhead-yellow" markerWidth="7" markerHeight="7" refX="5" refY="3.5" orient="auto">
                                        <path d="M0,0 L7,3.5 L0,7 Z" fill="#ffeb3b"></path>
                                    </marker>
                                </defs>
                            </svg>
                        </div>
                        <div class="eval-scale" id="eval-scale">
                        <div class="eval-track">
                            <div class="eval-fill" id="eval-fill-white"></div>
                            <div class="eval-fill black" id="eval-fill-black"></div>
                        </div>
                            <div class="eval-marker" id="eval-marker"></div>
                            <div class="eval-label" id="eval-label">0.00</div>
                            <div class="eval-tick" style="top: 6px;">+10</div>
                            <div class="eval-tick" style="top: 50%;">0</div>
                            <div class="eval-tick" style="bottom: 6px;">-10</div>
                        </div>
                    </div>
                    <div class="nav-buttons">
                        <button id="show-best" class="btn">Показать лучший ход</button>
                        <button id="clear-arrows" class="btn">Очистить стрелки</button>
                        <button id="nav-start" class="nav-btn">«</button>
                        <button id="nav-prev" class="nav-btn">‹</button>
                        <button id="nav-next" class="nav-btn">›</button>
                        <button id="nav-end" class="nav-btn">»</button>
                    </div>
                    <div class="moves-container" id="moves-container"></div>
                </div>

                <div>
                    <div class="chart-card">
                        <h2>График оценки партии</h2>
                        <div class="chart-container">
                            <canvas id="evalChart"></canvas>
                        </div>
                    </div>

                    <div class="chart-card">
                        <h2>Компактное распределение ходов</h2>
                        {_generate_compact_distribution_html(compact_distribution)}
                    </div>

                    <div class="chart-card">
                        <h2>Фазы игры (глубокий анализ)</h2>
                        {_generate_phase_details_html(phase_details)}
                    </div>

                    <div class="chart-card">
                        <h2>Дополнительный анализ</h2>
                        <div class="analysis-row">
                            <span>Конверсия преимущества</span>
                            <span class="value" id="adv-conversion">—</span>
                        </div>
                        <div class="analysis-row">
                            <span>Критические моменты</span>
                            <span class="value">топ‑5</span>
                        </div>
                        <ul class="analysis-list" id="critical-moments"></ul>
                        <div class="analysis-row">
                            <span>Лучшие продолжения (топ точных)</span>
                            <span class="value">3 хода</span>
                        </div>
                        <ul class="analysis-list" id="best-lines"></ul>
                        <div class="analysis-row">
                            <span>Стабильность игры (Δ по отрезкам)</span>
                            <span class="value">10 ходов</span>
                        </div>
                        <ul class="analysis-list" id="stability"></ul>
                        <div class="analysis-row">
                            <span>Точность по фазам (выбранная сторона)</span>
                            <span class="value">%</span>
                        </div>
                        <ul class="analysis-list" id="phase-summary"></ul>
                    </div>
                </div>
            </div>
        </div>

        <script>
            const moves = {json.dumps(safe_results)};
            const bestMoveUci = "{best_move_uci}";
            const pieceSets = {json.dumps(piece_sets)};
            const phaseDetails = {json.dumps(phase_details)};
            let analysisSide = "{analysis_side}";
            let currentMoveIndex = -1;

            const START_FEN = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
            const boardElement = document.getElementById('board');
            const arrowLayer = document.getElementById('arrow-layer');
            const squares = [];
            const pieceSpans = [];
            const squareIndexMap = {{}};
            let currentFen = START_FEN;
            let boardState = {{}};
            let currentStyle = 'merida';
            let isFlipped = false;

            function svgForPiece(ch) {{
                const set = pieceSets[currentStyle] || {{}};
                return set[ch] || '';
            }}

            function buildBoard() {{
                boardElement.innerHTML = '';
                squares.length = 0;
                pieceSpans.length = 0;
                Object.keys(squareIndexMap).forEach(k => delete squareIndexMap[k]);
                const files = isFlipped ? 'hgfedcba' : 'abcdefgh';
                const ranks = isFlipped ? [1,2,3,4,5,6,7,8] : [8,7,6,5,4,3,2,1];
                for (let r = 0; r < ranks.length; r++) {{
                    const rank = ranks[r];
                    for (let f = 0; f < 8; f++) {{
                        const fileChar = files[f];
                        const fileIndex = 'abcdefgh'.indexOf(fileChar);
                        const square = document.createElement('div');
                        const isDark = (rank + fileIndex) % 2 === 1; // a1 dark
                        square.className = `square ${{isDark ? 'dark' : 'light'}}`;
                        square.dataset.square = `${{fileChar}}${{rank}}`;

                        const pieceSpan = document.createElement('span');
                        pieceSpan.className = 'piece';
                        square.appendChild(pieceSpan);

                        if (r === ranks.length - 1 || f === 0) {{
                            const coord = document.createElement('span');
                            coord.className = 'coord';
                            coord.textContent = r === ranks.length - 1 ? fileChar : rank;
                            square.appendChild(coord);
                        }}

                        boardElement.appendChild(square);
                        squares.push(square);
                        pieceSpans.push(pieceSpan);
                        squareIndexMap[square.dataset.square] = squares.length - 1;
                    }}
                }}
            }}

            function renderBoardFromFen(fen) {{
                const placement = (fen || START_FEN).split(' ')[0];
                currentFen = fen || START_FEN;
                const rows = placement.split('/');
                for (let i = 0; i < 64; i++) {{
                    pieceSpans[i].innerHTML = '';
                    const badge = squares[i].querySelector('.piece-badge');
                    if (badge) badge.remove();
                    squares[i].classList.remove('king-mated');
                }}
                boardState = {{}};
                const files = 'abcdefgh';
                for (let r = 0; r < 8; r++) {{
                    const rank = 8 - r;
                    const row = rows[r] || '';
                    let fileIndex = 0;
                    for (const ch of row) {{
                        if (fileIndex >= 8) break;
                        if (ch >= '1' && ch <= '8') {{
                            fileIndex += parseInt(ch, 10);
                        }} else {{
                            const file = files[fileIndex];
                            const squareName = `${{file}}${{rank}}`;
                            const idx = squareIndexMap[squareName];
                            if (idx !== undefined) {{
                                const img = document.createElement('img');
                                img.src = svgForPiece(ch);
                                img.alt = ch;
                                pieceSpans[idx].appendChild(img);
                                boardState[squareName] = ch;
                            }}
                            fileIndex += 1;
                        }}
                    }}
                }}
            }}

            function clearHighlights() {{
                squares.forEach(sq => {{
                    sq.classList.remove('highlight-from', 'highlight-to');
                }});
            }}

            function highlightMoveSquares(moveUci) {{
                clearHighlights();
                if (!moveUci || moveUci.length < 4) return;
                const from = moveUci.slice(0, 2);
                const to = moveUci.slice(2, 4);
                const fromIdx = squareIndexMap[from];
                const toIdx = squareIndexMap[to];
                if (fromIdx !== undefined) squares[fromIdx].classList.add('highlight-from');
                if (toIdx !== undefined) squares[toIdx].classList.add('highlight-to');
            }}

            function applyMoveBadge(move) {{
                if (!move || !move.badge) return;
                const uci = move.move_uci || '';
                if (uci.length < 4) return;
                const to = uci.slice(2, 4);
                const idx = squareIndexMap[to];
                if (idx === undefined) return;
                const badge = document.createElement('span');
                badge.className = 'piece-badge';
                badge.textContent = move.badge;
                squares[idx].appendChild(badge);
            }}

            function highlightCheckmate(move) {{
                if (!move || !move.checkmate) return;
                const kingChar = move.mated_color === 'white' ? 'K' : 'k';
                let targetSquare = null;
                Object.keys(boardState).forEach(sq => {{
                    if (boardState[sq] === kingChar) targetSquare = sq;
                }});
                if (!targetSquare) return;
                const idx = squareIndexMap[targetSquare];
                if (idx !== undefined) {{
                    squares[idx].classList.add('king-mated');
                }}
            }}

            function perspectiveEval(raw) {{
                const value = raw || 0;
                return analysisSide === 'white' ? value : -value;
            }}

            const evalBarMax = 10;
            const evalMarker = document.getElementById('eval-marker');
            const evalLabel = document.getElementById('eval-label');
            const evalFillWhite = document.getElementById('eval-fill-white');
            const evalFillBlack = document.getElementById('eval-fill-black');

            function updateEvalScale(index) {{
                if (index < 0 || index >= moves.length) {{
                    const trackHeight = document.getElementById('eval-scale').clientHeight - 12;
                    const y = 6 + 0.5 * trackHeight;
                    evalMarker.style.top = `${{y}}px`;
                    evalLabel.style.top = `${{y}}px`;
                    evalLabel.textContent = '0.00';
                    if (evalFillWhite && evalFillBlack) {{
                        evalFillWhite.style.top = '0px';
                        evalFillWhite.style.height = `${{trackHeight / 2}}px`;
                        evalFillBlack.style.top = `${{6 + trackHeight / 2}}px`;
                        evalFillBlack.style.height = `${{trackHeight / 2}}px`;
                    }}
                    return;
                }}
                const raw = moves[index]?.after_score || 0;
                const clamped = Math.max(-evalBarMax, Math.min(evalBarMax, raw));
                const trackHeight = document.getElementById('eval-scale').clientHeight - 12;
                const whiteHeight = Math.max(0, Math.min(trackHeight, (trackHeight / 2) + (clamped / (2 * evalBarMax)) * trackHeight));
                const y = 6 + whiteHeight;
                evalMarker.style.top = `${{y}}px`;
                evalLabel.style.top = `${{y}}px`;
                evalLabel.textContent = raw.toFixed(2);
                if (evalFillWhite && evalFillBlack) {{
                    evalFillWhite.style.top = '0px';
                    evalFillWhite.style.height = `${{whiteHeight}}px`;
                    evalFillBlack.style.top = `${{y}}px`;
                    evalFillBlack.style.height = `${{trackHeight - whiteHeight}}px`;
                }}
            }}


            function clearArrows() {{
                const shapes = arrowLayer.querySelectorAll('line, path');
                shapes.forEach(l => l.remove());
            }}

            function squareCenter(squareName) {{
                const idx = squareIndexMap[squareName];
                if (idx === undefined) return null;
                const rect = squares[idx].getBoundingClientRect();
                const boardRect = boardElement.getBoundingClientRect();
                return {{
                    x: rect.left - boardRect.left + rect.width / 2,
                    y: rect.top - boardRect.top + rect.height / 2
                }};
            }}

            function drawArrow(from, to, color = '#8bc34a', opacity = 0.85) {{
                if (!from || !to) return;
                const a = squareCenter(from);
                const b = squareCenter(to);
                if (!a || !b) return;

                const dx = b.x - a.x;
                const dy = b.y - a.y;
                const len = Math.hypot(dx, dy);
                if (len < 1) return;
                const ux = dx / len;
                const uy = dy / len;
                const px = -uy;
                const py = ux;

                const headLen = 10;
                const halfWidth = 6;
                const bodyLen = Math.max(0, len - headLen);

                const p1 = [a.x + px * halfWidth, a.y + py * halfWidth];
                const p2 = [a.x - px * halfWidth, a.y - py * halfWidth];
                const p3 = [a.x - px * halfWidth + ux * bodyLen, a.y - py * halfWidth + uy * bodyLen];
                const p4 = [b.x - px * 10, b.y - py * 10];
                const p5 = [b.x, b.y];
                const p6 = [b.x + px * 10, b.y + py * 10];
                const p7 = [a.x + px * halfWidth + ux * bodyLen, a.y + py * halfWidth + uy * bodyLen];

                const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
                path.setAttribute('d', `M ${{p1[0]}} ${{p1[1]}} L ${{p7[0]}} ${{p7[1]}} L ${{p6[0]}} ${{p6[1]}} L ${{p5[0]}} ${{p5[1]}} L ${{p4[0]}} ${{p4[1]}} L ${{p3[0]}} ${{p3[1]}} L ${{p2[0]}} ${{p2[1]}} Z`);
                path.setAttribute('fill', color);
                path.setAttribute('fill-opacity', opacity);
                path.setAttribute('filter', 'url(#arrowShadow)');
                arrowLayer.appendChild(path);
            }}

            function highlightMove(index) {{
                const ourMoves = document.querySelectorAll('#moves-container .move');
                ourMoves.forEach(m => m.classList.remove('active'));
                if (index < 0) return;
                ourMoves.forEach(m => {{
                    if (parseInt(m.dataset.index, 10) === index) {{
                        m.classList.add('active');
                    }}
                }});
            }}

            function goToMove(index) {{
                if (index < 0 || index >= moves.length) return;
                currentMoveIndex = index;
                const targetFen = moves[index]?.fen_after || START_FEN;
                const moveUci = moves[index]?.move_uci || '';
                clearArrows();
                if (moveUci.length >= 4) {{
                    drawArrow(moveUci.slice(0, 2), moveUci.slice(2, 4));
                }}
                highlightMoveSquares(moveUci);
                renderBoardFromFen(targetFen);
                applyMoveBadge(moves[index]);
                highlightCheckmate(moves[index]);
                highlightMove(index);
                updateEvalScale(index);
                updateChartCursor(index);
                const badMove = ['Inaccuracy', 'Mistake', 'Blunder'].includes(moves[index]?.classification);
                const bestForPosition = moves[index]?.best_move_uci || bestMoveUci;
                if (badMove && bestForPosition && bestForPosition.length >= 4) {{
                    drawArrow(bestForPosition.slice(0, 2), bestForPosition.slice(2, 4), '#ffeb3b');
                }}
            }}

            // Render move list
            const movesContainer = document.getElementById('moves-container');
            function renderMoveList() {{
                movesContainer.innerHTML = '';
                moves.forEach((move, index) => {{
                    if (move.move_color !== analysisSide) return;
                    const moveBtn = document.createElement('div');
                    const theoryClass = move.is_theory ? ' theory' : '';
                    const brilliantClass = move.is_brilliant ? ' brilliant' : '';
                    moveBtn.className = `move ${{move.classification.toLowerCase()}}${{theoryClass}}${{brilliantClass}}`;
                    const theoryBadge = move.is_theory ? '<span class="move-badge theory">T</span>' : '';
                    const gradeBadge = move.badge ? `<span class="move-badge">${{move.badge}}</span>` : '';
                    moveBtn.innerHTML = move.san + gradeBadge + theoryBadge;
                    moveBtn.title = `${{move.classification}} (Δ${{move.delta.toFixed(0)}} cp)` + (move.is_brilliant ? ' | Бриллиант' : '') + (move.is_theory ? ' | Теория' : '');
                    moveBtn.dataset.index = index;
                    moveBtn.onclick = () => goToMove(index);
                    movesContainer.appendChild(moveBtn);
                }});
            }}

            // Evaluation chart with badges
            function buildEvalSeries() {{
                return moves.map(m => {{
                    let v = perspectiveEval(m.after_score || 0);
                    if (v > 20) v = 20;
                    if (v < -20) v = -20;
                    return v;
                }});
            }}
            let evals = buildEvalSeries();
            const labels = moves.map(m => m.move_number || '');

            const badgePlugin = {{
                id: 'badgePlugin',
                afterDatasetsDraw(chart, args, pluginOptions) {{
                    const {{ ctx }} = chart;
                    ctx.save();
                    const meta = chart.getDatasetMeta(0);
                    meta.data.forEach((point, index) => {{
                        const badge = moves[index]?.badge;
                        if (!(badge === '!!' || badge === '??')) return;
                        ctx.fillStyle = '#f0d9b5';
                        ctx.font = '13px Segoe UI';
                        ctx.textAlign = 'center';
                        ctx.fillText(badge, point.x, point.y - 8);
                    }});
                    ctx.restore();
                }}
            }};

            const chart = new Chart(document.getElementById('evalChart'), {{
                type: 'line',
                data: {{
                    labels: labels,
                    datasets: [{{
                        label: analysisSide === 'white' ? 'Оценка (за белых)' : 'Оценка (за чёрных)',
                        data: evals,
                        borderColor: '#f0d9b5',
                        backgroundColor: 'rgba(240, 217, 181, 0.1)',
                        pointRadius: (ctx) => {{
                            const badge = moves[ctx.dataIndex]?.badge;
                            return (badge === '!!' || badge === '??') ? 4 : 0;
                        }},
                        pointHoverRadius: (ctx) => {{
                            const badge = moves[ctx.dataIndex]?.badge;
                            return (badge === '!!' || badge === '??') ? 6 : 0;
                        }},
                        tension: 0.2
                    }},
                    {{
                        label: 'Текущий ход',
                        data: evals.map(() => null),
                        showLine: false,
                        pointRadius: 6,
                        pointHoverRadius: 6,
                        pointBackgroundColor: '#ffeb3b',
                        pointBorderColor: '#1f1f1f',
                        pointBorderWidth: 2
                    }}]
                }},
                options: {{
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {{
                        tooltip: {{
                            callbacks: {{
                                label: (ctx) => {{
                                    const idx = ctx.dataIndex;
                                    const m = moves[idx];
                                    const evalValue = ctx.parsed.y.toFixed(2);
                                    return `${{m.san}} | ${{evalValue}}`;
                                }}
                            }}
                        }},
                        legend: {{
                            labels: {{ color: '#e8e8e8' }}
                        }}
                    }},
                    scales: {{
                        y: {{
                            min: -20,
                            max: 20,
                            ticks: {{ color: '#e8e8e8' }},
                            grid: {{ color: '#3d3d3d' }}
                        }},
                        x: {{
                            ticks: {{ color: '#e8e8e8', maxTicksLimit: 12 }},
                            grid: {{ color: '#2d2d2d' }}
                        }}
                    }},
                    onClick: (evt, elements) => {{
                        if (!elements.length) return;
                        const idx = elements[0].index;
                        goToMove(idx);
                    }}
                }},
                plugins: [badgePlugin]
            }});

            function updateChartCursor(index) {{
                const cursorData = evals.map(() => null);
                if (index >= 0 && index < evals.length) {{
                    cursorData[index] = evals[index];
                }}
                chart.data.datasets[1].data = cursorData;
                chart.update('none');
            }}


            function updateAdvancedAnalysis() {{
                const evalSeries = evals;
                const conversionEl = document.getElementById('adv-conversion');
                const criticalEl = document.getElementById('critical-moments');
                const bestEl = document.getElementById('best-lines');
                const stabilityEl = document.getElementById('stability');
                const phaseEl = document.getElementById('phase-summary');

                // Conversion of advantage
                let opportunities = 0;
                let converted = 0;
                const holdWindow = 6;
                for (let i = 0; i < evalSeries.length; i++) {{
                    if (evalSeries[i] >= 2) {{
                        opportunities += 1;
                        const j = Math.min(evalSeries.length - 1, i + holdWindow);
                        if (evalSeries[j] >= 1.5) converted += 1;
                    }}
                }}
                if (conversionEl) {{
                    conversionEl.textContent = opportunities ? `${{converted}} / ${{opportunities}}` : '—';
                }}

                // Critical moments: top 5 eval swings
                const swings = [];
                for (let i = 1; i < evalSeries.length; i++) {{
                    const swing = Math.abs(evalSeries[i] - evalSeries[i - 1]);
                    swings.push({{ index: i, swing }});
                }}
                swings.sort((a, b) => b.swing - a.swing);
                const topSwings = swings.slice(0, 5);
                if (criticalEl) {{
                    criticalEl.innerHTML = topSwings.map(s => {{
                        const m = moves[s.index];
                        return `<li>${{m.san}} — Δ${{s.swing.toFixed(2)}}</li>`;
                    }}).join('') || '<li>—</li>';
                }}

                // Best continuations: top 3 lowest delta for selected side
                const sideMoves = moves
                    .map((m, idx) => ({{ ...m, idx }}))
                    .filter(m => m.move_color === analysisSide);
                const bestMoves = [...sideMoves].sort((a, b) => a.delta - b.delta).slice(0, 3);
                if (bestEl) {{
                    bestEl.innerHTML = bestMoves.map(m => {{
                        return `<li>${{m.san}} — Δ${{m.delta.toFixed(0)}} cp</li>`;
                    }}).join('') || '<li>—</li>';
                }}

                // Stability: average |delta| by segments of 10 moves (for selected side)
                const chunkSize = 10;
                const chunks = [];
                for (let i = 0; i < sideMoves.length; i += chunkSize) {{
                    const chunk = sideMoves.slice(i, i + chunkSize);
                    const avg = chunk.reduce((acc, m) => acc + Math.abs(m.delta), 0) / (chunk.length || 1);
                    const startMove = chunk[0]?.move_number || 0;
                    const endMove = chunk[chunk.length - 1]?.move_number || 0;
                    chunks.push({{ range: `${{startMove}}-${{endMove}}`, avg }});
                }}
                if (stabilityEl) {{
                    stabilityEl.innerHTML = chunks.map(c => `<li>${{c.range}}: Δ${{c.avg.toFixed(0)}} cp</li>`).join('') || '<li>—</li>';
                }}

                // Phase accuracy summary for selected side
                if (phaseEl && phaseDetails) {{
                    const phases = [
                        ['opening', 'Дебют'],
                        ['middlegame', 'Миттельшпиль'],
                        ['endgame', 'Эндшпиль'],
                    ];
                    phaseEl.innerHTML = phases.map(([key, title]) => {{
                        const s = (phaseDetails[key] && phaseDetails[key][analysisSide]) ? phaseDetails[key][analysisSide] : {{}};
                        return `<li>${{title}}: ${{
                            (s.pct_accurate || 0).toFixed(1)
                        }}% точности | Δ${{
                            (s.avg_delta || 0).toFixed(1)
                        }} cp</li>`;
                    }}).join('');
                }}
            }}

            // Buttons for arrows
            const showBestBtn = document.getElementById('show-best');
            const clearArrowsBtn = document.getElementById('clear-arrows');
            const navStartBtn = document.getElementById('nav-start');
            const navPrevBtn = document.getElementById('nav-prev');
            const navNextBtn = document.getElementById('nav-next');
            const navEndBtn = document.getElementById('nav-end');
            const themeToggle = document.getElementById('toggle-theme');
            const styleSelect = document.getElementById('piece-style');
            const analysisSideSelect = document.getElementById('analysis-side');
            const flipBoardBtn = document.getElementById('flip-board');
            if (showBestBtn) {{
                showBestBtn.onclick = () => {{
                    clearArrows();
                    if (bestMoveUci && bestMoveUci.length >= 4) {{
                        drawArrow(bestMoveUci.slice(0, 2), bestMoveUci.slice(2, 4));
                        highlightMoveSquares(bestMoveUci);
                    }}
                }};
            }}
            if (clearArrowsBtn) {{
                clearArrowsBtn.onclick = () => clearArrows();
            }}
            if (navStartBtn) {{
                navStartBtn.onclick = () => {{
                    clearArrows();
                    clearHighlights();
                    currentMoveIndex = -1;
                    renderBoardFromFen(START_FEN);
                    highlightMove(-1);
                    updateEvalScale(-1);
                    updateChartCursor(-1);
                }};
            }}
            if (navPrevBtn) {{
                navPrevBtn.onclick = () => {{
                    const nextIndex = Math.max(0, currentMoveIndex - 1);
                    goToMove(nextIndex);
                }};
            }}
            if (navNextBtn) {{
                navNextBtn.onclick = () => {{
                    const nextIndex = Math.min(moves.length - 1, currentMoveIndex + 1);
                    goToMove(nextIndex);
                }};
            }}
            if (navEndBtn) {{
                navEndBtn.onclick = () => {{
                    const lastIndex = moves.length - 1;
                    goToMove(lastIndex);
                }};
            }}

            if (themeToggle) {{
                themeToggle.onclick = () => {{
                    const body = document.body;
                    if (body.classList.contains('theme-dark')) {{
                        body.classList.remove('theme-dark');
                        body.classList.add('theme-light');
                    }} else {{
                        body.classList.remove('theme-light');
                        body.classList.add('theme-dark');
                    }}
                }};
            }}

            if (styleSelect) {{
                styleSelect.onchange = (e) => {{
                    const val = e.target.value;
                    currentStyle = val;
                    renderBoardFromFen(currentFen);
                    if (currentMoveIndex >= 0) applyMoveBadge(moves[currentMoveIndex]);
                }};
            }}

                if (analysisSideSelect) {{
                analysisSideSelect.value = analysisSide;
                analysisSideSelect.onchange = (e) => {{
                    analysisSide = e.target.value;
                    evals = buildEvalSeries();
                    chart.data.datasets[0].data = evals;
                    chart.data.datasets[0].label = analysisSide === 'white' ? 'Оценка (за белых)' : 'Оценка (за чёрных)';
                    updateChartCursor(currentMoveIndex);
                    chart.update('none');
                    if (currentMoveIndex >= 0) updateEvalScale(currentMoveIndex);
                    updatePhaseHighlight();
                    renderMoveList();
                    highlightMove(currentMoveIndex);
                    updateAdvancedAnalysis();
                }};
            }}

                if (flipBoardBtn) {{
                    flipBoardBtn.addEventListener('click', () => {{
                        isFlipped = !isFlipped;
                        buildBoard();
                        renderBoardFromFen(currentFen);
                        clearArrows();
                        if (currentMoveIndex >= 0) {{
                            const moveUci = moves[currentMoveIndex]?.move_uci || '';
                            highlightMoveSquares(moveUci);
                            applyMoveBadge(moves[currentMoveIndex]);
                            if (moveUci.length >= 4) {{
                                drawArrow(moveUci.slice(0, 2), moveUci.slice(2, 4));
                            }}
                            if (moves[currentMoveIndex]?.classification !== 'Best' && bestMoveUci && bestMoveUci.length >= 4) {{
                                drawArrow(bestMoveUci.slice(0, 2), bestMoveUci.slice(2, 4), '#ffeb3b');
                            }}
                        }}
                    }});
                }}

            function updatePhaseHighlight() {{
                const rows = document.querySelectorAll('.phase-row');
                rows.forEach(row => {{
                    const color = row.getAttribute('data-color');
                    if (color === analysisSide) {{
                        row.classList.add('active');
                        row.classList.remove('hidden');
                    }} else {{
                        row.classList.remove('active');
                        row.classList.add('hidden');
                    }}
                }});
            }}

            // Start position
            buildBoard();
            document.body.classList.add('theme-dark');
            renderBoardFromFen(START_FEN);
            updateEvalScale(-1);
            updateChartCursor(-1);
            updatePhaseHighlight();
            renderMoveList();
            updateAdvancedAnalysis();
        </script>
    </body>
    </html>
    """

        with open(output_file, "w", encoding="utf-8") as f:
            f.write(html)

        abs_path = os.path.abspath(output_file)
        logger.info(f"Report generated successfully: {abs_path}")
        
        if open_browser:
            try:
                webbrowser.open(f"file://{abs_path}")
            except Exception as e:
                logger.warning(f"Could not open browser automatically: {e}")
        
        return output_file
        
    except Exception as e:
        logger.error(f"Error generating report: {e}")
        raise


def _load_piece_svgs(style):
    """Загружает SVG фигур из pgn-viewer и возвращает data URI map."""
    base_dir = os.path.join(
        os.path.dirname(__file__),
        "..",
        "pgn-viewer",
        "src",
        "img",
        "chesspieces",
        style,
    )
    piece_files = {
        "P": "wP.svg",
        "N": "wN.svg",
        "B": "wB.svg",
        "R": "wR.svg",
        "Q": "wQ.svg",
        "K": "wK.svg",
        "p": "bP.svg",
        "n": "bN.svg",
        "b": "bB.svg",
        "r": "bR.svg",
        "q": "bQ.svg",
        "k": "bK.svg",
    }
    svgs = {}
    for key, filename in piece_files.items():
        path = os.path.join(base_dir, filename)
        try:
            with open(path, "r", encoding="utf-8") as f:
                svg = f.read().strip()
            # Ensure SVG has no XML declaration that breaks data URI rendering
            svg = svg.replace("<?xml version=\"1.0\" encoding=\"UTF-8\"?>", "").strip()
            svgs[key] = "data:image/svg+xml;utf8," + urllib.parse.quote(svg)
        except Exception as e:
            logger.warning(f"Could not load SVG {style}/{filename}: {e}")
            svgs[key] = ""
    return svgs


def _generate_player_cards_html(player_info, accuracy_stats, compact_distribution):
    """Генерирует HTML для карточек игроков."""
    if not player_info or not accuracy_stats:
        return ""

    def approx_elo(avg_delta):
        """
        Приближённая оценка рейтинга по ACPL (avg_delta).
        Линейная калибровка: ACPL 80 -> ~800, ACPL 85 -> ~750.
        """
        try:
            acpl = max(1.0, float(avg_delta))
            elo = 1600 - 10 * acpl
            return int(max(200, min(2800, round(elo))))
        except Exception:
            return None

    white = player_info['white']
    black = player_info['black']
    white_approx = approx_elo(accuracy_stats['white'].get('avg_delta', 0))
    black_approx = approx_elo(accuracy_stats['black'].get('avg_delta', 0))

    html = "<div class='player-info'>"

    # Белые
    html += "<div class='player-card'>"
    html += f"<h3>⚪ {white['name']}</h3>"
    html += f"<div class='elo'>ELO: <span class='value'>{white['elo_str']}</span></div>"
    html += f"<div class='metric'>Точные ходы (Best+Excellent): <span class='value'>{accuracy_stats['white'].get('pct_accurate', 0)}%</span></div>"
    html += f"<div class='metric'>Средняя оценка: <span class='value'>{accuracy_stats['white'].get('avg_delta', 0):.1f} cp</span></div>"
    html += f"<div class='metric'>≈ELO по точности (ACPL): <span class='value'>{white_approx if white_approx is not None else 'n/a'}</span></div>"
    html += "</div>"

    # Чёрные
    html += "<div class='player-card'>"
    html += f"<h3>⚫ {black['name']}</h3>"
    html += f"<div class='elo'>ELO: <span class='value'>{black['elo_str']}</span></div>"
    html += f"<div class='metric'>Точные ходы (Best+Excellent): <span class='value'>{accuracy_stats['black'].get('pct_accurate', 0)}%</span></div>"
    html += f"<div class='metric'>Средняя оценка: <span class='value'>{accuracy_stats['black'].get('avg_delta', 0):.1f} cp</span></div>"
    html += f"<div class='metric'>≈ELO по точности (ACPL): <span class='value'>{black_approx if black_approx is not None else 'n/a'}</span></div>"
    html += "</div>"

    html += "</div>"
    return html


def _generate_compact_distribution_html(distribution):
    """Генерирует компактное распределение ходов."""
    if not distribution:
        return "<p>Статистика недоступна.</p>"

    def build_rows(color_key):
        by_class = distribution[color_key]['by_class']
        good_total = distribution[color_key]['good_total']
        bad_total = distribution[color_key]['bad_total']

        rows = [
            ("Good", good_total, "good"),
            ("Bad", bad_total, "bad"),
            ("Best", by_class.get("Best", 0), "best"),
            ("Excellent", by_class.get("Excellent", 0), "excellent"),
            ("Inaccuracy", by_class.get("Inaccuracy", 0), "inaccuracy"),
            ("Mistake", by_class.get("Mistake", 0), "mistake"),
            ("Blunder", by_class.get("Blunder", 0), "blunder"),
            ("Strange", by_class.get("Strange", 0), "strange"),
            ("Clown", by_class.get("Clown", 0), "clown"),
        ]

        html_rows = ""
        for name, count, icon_class in rows:
            html_rows += (
                f"<div class='dist-row'>"
                f"<span><span class='icon {icon_class}'></span>{name}</span>"
                f"<span>{count}</span>"
                f"</div>"
            )
        return html_rows

    html = "<div class='distribution'>"
    html += "<div class='dist-card'><strong>Белые</strong>" + build_rows("white") + "</div>"
    html += "<div class='dist-card'><strong>Чёрные</strong>" + build_rows("black") + "</div>"
    html += "</div>"
    return html


def _calculate_phase_details(pgn_str, results):
    """Глубокая статистика по фазам игры."""
    pgn_reader = io.StringIO(pgn_str)
    game = chess.pgn.read_game(pgn_reader)
    if game is None:
        return None

    def piece_count(board):
        count = 0
        for sq in chess.SQUARES:
            piece = board.piece_at(sq)
            if piece and piece.piece_type != chess.KING:
                count += 1
        return count

    def phase_name(board):
        cnt = piece_count(board)
        if cnt >= 20:
            return "opening"
        if cnt >= 10:
            return "middlegame"
        return "endgame"

    def empty_stats():
        return {"moves": 0, "inaccuracies": 0, "mistakes": 0, "blunders": 0, "delta_sum": 0, "accurate": 0}

    stats = {
        "opening": {"white": empty_stats(), "black": empty_stats()},
        "middlegame": {"white": empty_stats(), "black": empty_stats()},
        "endgame": {"white": empty_stats(), "black": empty_stats()},
    }

    board = game.board()
    move_index = 0
    for node in game.mainline():
        if move_index >= len(results):
            break
        phase = phase_name(board)
        r = results[move_index]
        player_color = "white" if board.turn else "black"
        cl = r.get("classification", "Unknown")
        delta = r.get("delta", 0)
        color_stats = stats[phase][player_color]
        color_stats["moves"] += 1
        color_stats["delta_sum"] += delta
        if cl in ("Best", "Excellent"):
            color_stats["accurate"] += 1
        if cl == "Inaccuracy":
            color_stats["inaccuracies"] += 1
        elif cl == "Mistake":
            color_stats["mistakes"] += 1
        elif cl == "Blunder":
            color_stats["blunders"] += 1

        board.push(node.move)
        move_index += 1

    for phase in stats:
        for color in ("white", "black"):
            moves = stats[phase][color]["moves"]
            stats[phase][color]["avg_delta"] = (stats[phase][color]["delta_sum"] / moves) if moves else 0
            stats[phase][color]["pct_accurate"] = (stats[phase][color]["accurate"] / moves * 100) if moves else 0

    return stats


def _generate_phase_details_html(phase_details):
    """HTML для глубокого анализа фаз."""
    if not phase_details:
        return "<p>Статистика фаз недоступна.</p>"

    names = {
        "opening": "Дебют",
        "middlegame": "Миттельшпиль",
        "endgame": "Эндшпиль",
    }

    html = "<table style='width:100%;border-collapse:collapse;'>"
    html += "<tr style='color:#f0d9b5;font-weight:bold;'><td>Фаза</td><td>Цвет</td><td>Ходы</td><td>Неточн.</td><td>Ошибки</td><td>Бландеры</td><td>Средн. Δ</td><td>% точных</td></tr>"
    for key, title in names.items():
        for color, label in (("white", "Белые"), ("black", "Чёрные")):
            s = phase_details.get(key, {}).get(color, {})
            html += (
                f"<tr class='phase-row' data-color='{color}'>"
                f"<td>{title}</td>"
                f"<td>{label}</td>"
                f"<td>{s.get('moves', 0)}</td>"
                f"<td>{s.get('inaccuracies', 0)}</td>"
                f"<td>{s.get('mistakes', 0)}</td>"
                f"<td>{s.get('blunders', 0)}</td>"
                f"<td>{s.get('avg_delta', 0):.1f} cp</td>"
                f"<td>{s.get('pct_accurate', 0):.1f}%</td>"
                f"</tr>"
            )
    html += "</table>"
    return html
