import io
import os
import logging
import chess.pgn

from src.evaluator import analyze_game
from src.statistics import extract_player_info

logger = logging.getLogger(__name__)


def _user_color_from_pgn(pgn_str, username, fallback_is_white=True):
    try:
        game = chess.pgn.read_game(io.StringIO(pgn_str))
        if not game:
            return "white" if fallback_is_white else "black"
        white = game.headers.get("White", "")
        black = game.headers.get("Black", "")
        if username and white.lower() == username.lower():
            return "white"
        if username and black.lower() == username.lower():
            return "black"
    except Exception:
        pass
    return "white" if fallback_is_white else "black"


def _opening_from_pgn(pgn_str):
    try:
        game = chess.pgn.read_game(io.StringIO(pgn_str))
        if not game:
            return "Unknown"
        opening = game.headers.get("Opening")
        eco = game.headers.get("ECO")
        if opening:
            return f"{opening} ({eco})" if eco else opening
        return eco or "Unknown"
    except Exception:
        return "Unknown"


def _elo_from_pgn(pgn_str, color):
    try:
        game = chess.pgn.read_game(io.StringIO(pgn_str))
        if not game:
            return None
        key = "WhiteElo" if color == "white" else "BlackElo"
        val = game.headers.get(key)
        if val is None:
            return None
        return int(val)
    except Exception:
        return None


def _accuracy_for_color(results, color):
    total = 0
    accurate = 0
    delta_sum = 0
    for r in results:
        move_number = r.get("move_number", 0)
        if move_number <= 0:
            continue
        move_color = "white" if move_number % 2 == 1 else "black"
        if move_color != color:
            continue
        total += 1
        delta_sum += r.get("delta", 0)
        if r.get("classification") in ("Best", "Excellent"):
            accurate += 1
    pct = (accurate / total * 100) if total else 0.0
    avg_delta = (delta_sum / total) if total else 0.0
    return pct, avg_delta, total


def generate_multi_game_report(games, analyzer, username, output_file="output/multi_report.html", report_writer=None, progress_cb=None):
    """
    Генерирует агрегированный отчёт по последним партиям пользователя.
    """
    logger.info(f"Generating multi-game report: {output_file}")
    os.makedirs(os.path.dirname(output_file), exist_ok=True)

    per_game = []
    openings = {}
    mode_counts = {}
    total_moves = 0
    total_accurate = 0

    total_games = len(games)
    for idx, game in enumerate(games, 1):
        if progress_cb:
            progress_cb(idx, total_games, game)
        pgn_str = game.get("pgn", "")
        is_white = game.get("is_white", True)
        mode = game.get("mode", "?")
        mode_counts[mode] = mode_counts.get(mode, 0) + 1

        opening = _opening_from_pgn(pgn_str)
        openings[opening] = openings.get(opening, 0) + 1

        results = analyze_game(pgn_str, analyzer, username)
        color = _user_color_from_pgn(pgn_str, username, is_white)
        pct, avg_delta, total = _accuracy_for_color(results, color)

        total_moves += total
        total_accurate += int(round(pct * total / 100.0))

        user_elo = _elo_from_pgn(pgn_str, color)
        opponent = game.get("black") if color == "white" else game.get("white")

        report_path = None
        if report_writer:
            try:
                report_path = report_writer(game, results)
            except Exception as e:
                logger.warning(f"Failed to write per-game report: {e}")

        per_game.append({
            "index": game.get("index"),
            "date": game.get("date"),
            "mode": mode,
            "color": "Белые" if color == "white" else "Чёрные",
            "opponent": opponent,
            "opening": opening,
            "accuracy": pct,
            "avg_delta": avg_delta,
            "elo": user_elo or "n/a",
            "report_path": report_path,
        })

    most_used_mode = max(mode_counts.items(), key=lambda x: x[1])[0] if mode_counts else "—"
    top_openings = sorted(openings.items(), key=lambda x: x[1], reverse=True)[:5]
    overall_accuracy = (total_accurate / total_moves * 100) if total_moves else 0.0

    best_by_accuracy = max(per_game, key=lambda g: g["accuracy"], default=None)
    best_by_rating = max(per_game, key=lambda g: (g["elo"] if isinstance(g["elo"], int) else -1), default=None)

    rows_html = ""
    base_dir = os.path.dirname(output_file)
    for g in per_game:
        link_html = ""
        if g.get("report_path"):
            rel = os.path.relpath(g["report_path"], base_dir).replace("\\\\", "/")
            link_html = f"<a href='{rel}'>Открыть</a>"
        rows_html += (
            f"<tr>"
            f"<td>{g['index']}</td>"
            f"<td>{g['date']}</td>"
            f"<td>{g['mode']}</td>"
            f"<td>{g['color']}</td>"
            f"<td>{g['opponent']}</td>"
            f"<td>{g['opening']}</td>"
            f"<td>{g['accuracy']:.1f}%</td>"
            f"<td>{g['avg_delta']:.0f} cp</td>"
            f"<td>{g['elo']}</td>"
            f"<td>{link_html}</td>"
            f"</tr>"
        )

    openings_html = "".join([f"<li>{name} — {count}</li>" for name, count in top_openings]) or "<li>—</li>"

    def best_row(label, g):
        if not g:
            return f"<div class='metric'>{label}: <span class='value'>—</span></div>"
        return (
            f"<div class='metric'>{label}: "
            f"<span class='value'>#{g['index']} {g['mode']} vs {g['opponent']} — {g['accuracy']:.1f}%</span></div>"
        )

    html = f"""
<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Агрегированный анализ партий</title>
    <style>
        body {{
            font-family: 'Segoe UI', Arial, sans-serif;
            background: #1f1f1f;
            color: #e8e8e8;
            padding: 20px;
            font-size: 18px;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            background: #252525;
            border-radius: 12px;
            padding: 24px;
            box-shadow: 0 8px 32px rgba(0,0,0,0.4);
        }}
        h1 {{ color: #f0d9b5; margin-bottom: 16px; }}
        h2 {{ color: #f0d9b5; margin-top: 20px; }}
        .metric {{ margin-top: 6px; }}
        .value {{ color: #f0d9b5; font-weight: 700; }}
        ul {{ margin: 8px 0 0 16px; }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin-top: 12px;
        }}
        th, td {{
            border-bottom: 1px solid #3d3d3d;
            padding: 10px;
            text-align: left;
            font-size: 15px;
        }}
        th {{ color: #f0d9b5; }}
        tr:hover {{ background: rgba(240, 217, 181, 0.08); }}
    </style>
</head>
<body>
    <div class="container">
        <h1>Агрегированный анализ последних партий</h1>
        <div class="metric">Общая точность: <span class="value">{overall_accuracy:.1f}%</span></div>
        <div class="metric">Самый используемый режим: <span class="value">{most_used_mode}</span></div>
        {best_row("Лучшая партия по точности", best_by_accuracy)}
        {best_row("Лучшая партия по рейтингу", best_by_rating)}

        <h2>Частые дебюты (топ‑5)</h2>
        <ul>{openings_html}</ul>

        <h2>Партии</h2>
        <table>
            <thead>
                <tr>
                    <th>#</th>
                    <th>Дата</th>
                    <th>Режим</th>
                    <th>Цвет</th>
                    <th>Соперник</th>
                    <th>Дебют</th>
                    <th>Точность</th>
                    <th>Δ</th>
                    <th>ELO</th>
                    <th>Отчёт</th>
                </tr>
            </thead>
            <tbody>
                {rows_html}
            </tbody>
        </table>
    </div>
</body>
</html>
"""

    with open(output_file, "w", encoding="utf-8") as f:
        f.write(html)

    return output_file
