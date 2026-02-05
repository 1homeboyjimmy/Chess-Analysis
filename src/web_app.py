import os
import re
from datetime import datetime
from flask import Flask, send_from_directory, abort, request, redirect, url_for

from src.fetcher import get_recent_games
from src.lichess_fetcher import get_recent_games as get_recent_lichess_games
from src.analyzer import StockfishAnalyzer
from src.evaluator import analyze_game
from src.chess_visualizer import generate_interactive_chess_report
from src.multi_report import generate_multi_game_report
import threading
import uuid

JOB_STATUS = {}


def _set_job(job_id, **kwargs):
    JOB_STATUS[job_id] = {**JOB_STATUS.get(job_id, {}), **kwargs}


def _start_job(target, *args):
    job_id = str(uuid.uuid4())
    _set_job(job_id, status="running", message="Анализ запущен", report_url=None, error=None)
    thread = threading.Thread(target=target, args=(job_id, *args), daemon=True)
    thread.start()
    return job_id

app = Flask(__name__)

OUTPUT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "output"))


def _safe_name(text):
    base = re.sub(r"[^a-zA-Z0-9_-]+", "_", text.strip())
    return base or "user"


def _mode_icon(mode):
    m = str(mode).lower()
    if "пуля" in m or "bullet" in m:
        return "🔫"
    if "блиц" in m or "blitz" in m:
        return "⚡"
    if "рапид" in m or "rapid" in m:
        return "🕒"
    if "класс" in m or "classical" in m:
        return "🏛️"
    if "перепис" in m or "correspondence" in m:
        return "✉️"
    return "🎯"


def _list_reports():
    reports = []
    if not os.path.isdir(OUTPUT_DIR):
        return reports
    for name in os.listdir(OUTPUT_DIR):
        if not name.endswith(".html"):
            continue
        path = os.path.join(OUTPUT_DIR, name)
        if os.path.isfile(path):
            reports.append({
                "name": name,
                "path": f"/reports/{name}",
                "mtime": os.path.getmtime(path),
            })
    reports.sort(key=lambda r: r["mtime"], reverse=True)
    return reports


def _list_game_reports():
    reports = []
    games_dir = os.path.join(OUTPUT_DIR, "games")
    if not os.path.isdir(games_dir):
        return reports
    for name in os.listdir(games_dir):
        if not name.endswith(".html"):
            continue
        path = os.path.join(games_dir, name)
        if os.path.isfile(path):
            reports.append({
                "name": name,
                "path": f"/reports/games/{name}",
                "mtime": os.path.getmtime(path),
            })
    reports.sort(key=lambda r: r["mtime"], reverse=True)
    return reports


def _render_error(message):
    return f"""
<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Chess Analyzer</title>
  <style>
    body {{
      font-family: 'Segoe UI', Arial, sans-serif;
      background: #1f1f1f;
      color: #e8e8e8;
      padding: 20px;
      font-size: 18px;
    }}
    .container {{
      max-width: 900px;
      margin: 0 auto;
      background: #252525;
      border-radius: 12px;
      padding: 24px;
      box-shadow: 0 8px 32px rgba(0,0,0,0.4);
    }}
    h1 {{ color: #f0d9b5; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>Ошибка</h1>
    <div>{message}</div>
    <div style="margin-top:12px;"><a href="/" style="color:#f0d9b5;">На главную</a></div>
  </div>
</body>
</html>
"""


def _render_status(job_id):
    job = JOB_STATUS.get(job_id)
    if not job:
        return _render_error("Задача не найдена.")
    status = job.get("status", "running")
    message = job.get("message", "")
    report_url = job.get("report_url")
    error = job.get("error")
    auto = ""
    link = ""
    if status == "running":
        auto = f"<meta http-equiv='refresh' content='2;url=/status/{job_id}' />"
    if status == "done" and report_url:
        auto = f"<meta http-equiv='refresh' content='1;url={report_url}' />"
        link = f"<a href='{report_url}' style='color:#f0d9b5;'>Открыть отчёт</a>"
    if status == "error":
        link = f"<div style='color:#f44336'>{error}</div>"
    return f"""
<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  {auto}
  <title>Анализ</title>
  <style>
    body {{
      font-family: 'Segoe UI', Arial, sans-serif;
      background: #1f1f1f;
      color: #e8e8e8;
      padding: 20px;
      font-size: 18px;
    }}
    .container {{
      max-width: 800px;
      margin: 0 auto;
      background: #252525;
      border-radius: 12px;
      padding: 24px;
      box-shadow: 0 8px 32px rgba(0,0,0,0.4);
    }}
    .spinner {{
      width: 36px;
      height: 36px;
      border: 4px solid #3d3d3d;
      border-top: 4px solid #f0d9b5;
      border-radius: 50%;
      animation: spin 1s linear infinite;
      margin: 12px 0;
    }}
    @keyframes spin {{
      0% {{ transform: rotate(0deg); }}
      100% {{ transform: rotate(360deg); }}
    }}
  </style>
</head>
<body>
  <div class="container">
    <h1>Анализ партии</h1>
    <div>{message}</div>
    {'<div class="spinner"></div>' if status == 'running' else ''}
    {link}
    <div style="margin-top:12px;"><a href="/" style="color:#f0d9b5;">На главную</a></div>
  </div>
</body>
</html>
"""


@app.route("/")
def index():
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    return f"""
<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Chess Analyzer</title>
  <style>
    body {{
      font-family: 'Segoe UI', Arial, sans-serif;
      background: #1f1f1f;
      color: #e8e8e8;
      padding: 20px;
      font-size: 18px;
    }}
    .container {{
      max-width: 1000px;
      margin: 0 auto;
      background: #252525;
      border-radius: 12px;
      padding: 24px;
      box-shadow: 0 8px 32px rgba(0,0,0,0.4);
    }}
    h1, h2 {{ color: #f0d9b5; }}
    .meta {{ color: #bfbfbf; font-size: 0.9em; }}
    label {{ display:block; margin-top:10px; }}
    select, input {{
      background: #2d2d2d;
      color: #f0d9b5;
      border: 1px solid #4a4a4a;
      border-radius: 6px;
      padding: 8px 10px;
      margin-top: 6px;
      width: 100%;
    }}
    .btn {{
      background: #f0c34a;
      color: #2b1e05;
      border: 1px solid #d1a73b;
      border-radius: 10px;
      padding: 10px 14px;
      font-weight: 700;
      cursor: pointer;
      margin-top: 14px;
    }}
  </style>
</head>
<body>
  <div class="container">
    <h1>Chess Analyzer</h1>
    <div class="meta">Обновлено: {now}</div>
    <h2>Выбор платформы и пользователя</h2>
    <form method="post" action="/games">
      <label>Платформа
        <select name="platform">
          <option value="chesscom">Chess.com</option>
          <option value="lichess">Lichess</option>
        </select>
      </label>
      <label>Ник пользователя
        <input type="text" name="username" placeholder="Введите ник" required />
      </label>
      <button class="btn" type="submit">Показать партии</button>
    </form>
  </div>
</body>
</html>
"""


@app.route("/games", methods=["GET", "POST"])
def games_list():
    if request.method == "POST":
        platform = request.form.get("platform", "chesscom")
        username = request.form.get("username", "").strip()
        return redirect(url_for("games_list", platform=platform, username=username))

    platform = request.args.get("platform", "chesscom")
    username = request.args.get("username", "").strip()
    if not username:
        return _render_error("Имя пользователя не может быть пустым.")
    try:
        games = get_recent_games(username, max_games=100) if platform == "chesscom" else get_recent_lichess_games(username, max_games=100)
    except Exception as e:
        return _render_error(f"Не удалось загрузить партии: {e}")
    rows = ""
    for g in games:
        opponent = g["black"] if g["is_white"] else g["white"]
        color = "Белые" if g["is_white"] else "Чёрные"
        icon = _mode_icon(g.get("mode", ""))
        mode_label = g.get("mode", "?")
        rows += (
            "<tr>"
            f"<td>{g['index']}</td>"
            f"<td>{icon} {mode_label}</td>"
            f"<td>{color}</td>"
            f"<td>{opponent}</td>"
            f"<td>{g.get('date','')}</td>"
            f"<td><a href=\"/analyze?platform={platform}&username={username}&index={g['index']}\">Анализ</a></td>"
            "</tr>"
        )
    multi_link = f"/analyze-multi?platform={platform}&username={username}"
    return f"""
<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Список партий</title>
  <style>
    body {{
      font-family: 'Segoe UI', Arial, sans-serif;
      background: #1f1f1f;
      color: #e8e8e8;
      padding: 20px;
      font-size: 18px;
    }}
    .container {{
      max-width: 1100px;
      margin: 0 auto;
      background: #252525;
      border-radius: 12px;
      padding: 24px;
      box-shadow: 0 8px 32px rgba(0,0,0,0.4);
    }}
    h1 {{ color: #f0d9b5; }}
    table {{
      width: 100%;
      border-collapse: collapse;
      margin-top: 12px;
    }}
    th, td {{
      border-bottom: 1px solid #3d3d3d;
      padding: 10px;
      text-align: left;
    }}
    th {{ color: #f0d9b5; }}
    a {{ color: #f0d9b5; text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    .btn {{
      background: #f0c34a;
      color: #2b1e05;
      border: 1px solid #d1a73b;
      border-radius: 10px;
      padding: 10px 14px;
      font-weight: 700;
      cursor: pointer;
      display: inline-block;
      margin-top: 12px;
    }}
  </style>
</head>
<body>
  <div class="container">
    <h1>Партии пользователя: {username}</h1>
    <a class="btn" href="{multi_link}">Проанализировать последние 10 партий</a>
    <table>
      <thead>
        <tr>
          <th>#</th>
          <th>Режим</th>
          <th>Цвет</th>
          <th>Соперник</th>
          <th>Дата</th>
          <th>Действие</th>
        </tr>
      </thead>
      <tbody>
        {rows}
      </tbody>
    </table>
    <div style="margin-top:12px;"><a href="/">← Назад</a></div>
  </div>
</body>
</html>
"""


@app.route("/analyze")
def analyze_one():
    platform = request.args.get("platform", "chesscom")
    username = request.args.get("username", "").strip()
    index = request.args.get("index", "1")
    if not username:
        return _render_error("Имя пользователя не может быть пустым.")
    try:
        index_int = int(index)
    except Exception:
        return _render_error("Некорректный номер партии.")
    try:
        games = get_recent_games(username, max_games=100) if platform == "chesscom" else get_recent_lichess_games(username, max_games=100)
    except Exception as e:
        return _render_error(f"Не удалось загрузить партии: {e}")
    selected = None
    for g in games:
        if g.get("index") == index_int:
            selected = g
            break
    if not selected:
        return _render_error("Партия не найдена.")
    def job(job_id, game):
        analyzer = StockfishAnalyzer()
        try:
            _set_job(job_id, message=f"Анализ партии #{index_int}...")
            results = analyze_game(game.get("pgn", ""), analyzer, username)
            out_dir = os.path.join(OUTPUT_DIR, "games")
            os.makedirs(out_dir, exist_ok=True)
            safe_user = _safe_name(username)
            out_file = os.path.join(out_dir, f"{safe_user}_game_{index_int}.html")
            generate_interactive_chess_report(
                game.get("pgn", ""),
                results,
                output_file=out_file,
                multi_report_path=os.path.join(OUTPUT_DIR, "multi_report.html"),
                back_link=f"/games?platform={platform}&username={username}",
                open_browser=False
            )
            _set_job(job_id, status="done", message="Готово", report_url=f"/reports/games/{os.path.basename(out_file)}")
        except Exception as e:
            _set_job(job_id, status="error", message="Ошибка", error=str(e))
        finally:
            analyzer.close()

    job_id = _start_job(job, selected)
    return redirect(url_for("status_page", job_id=job_id))


@app.route("/analyze-multi")
def analyze_multi():
    platform = request.args.get("platform", "chesscom")
    username = request.args.get("username", "").strip()
    if not username:
        return _render_error("Имя пользователя не может быть пустым.")
    try:
        games = get_recent_games(username, max_games=100) if platform == "chesscom" else get_recent_lichess_games(username, max_games=100)
    except Exception as e:
        return _render_error(f"Не удалось загрузить партии: {e}")
    def job(job_id, games_list):
        analyzer = StockfishAnalyzer()
        try:
            multi_output = os.path.join(OUTPUT_DIR, "multi_report.html")
            def write_game_report(game, results):
                out_dir = os.path.join(OUTPUT_DIR, "games")
                os.makedirs(out_dir, exist_ok=True)
                safe_user = _safe_name(username)
                out_file = os.path.join(out_dir, f"{safe_user}_game_{game.get('index')}.html")
                return generate_interactive_chess_report(
                    game.get("pgn", ""),
                    results,
                    output_file=out_file,
                    multi_report_path=multi_output,
                    back_link=f"/games?platform={platform}&username={username}",
                    open_browser=False
                )
            generate_multi_game_report(
                games_list,
                analyzer,
                username,
                output_file=multi_output,
                report_writer=write_game_report,
                progress_cb=lambda i, total, g: _set_job(job_id, message=f"Анализ {i}/{total}: партия #{g.get('index')}")
            )
            _set_job(job_id, status="done", message="Готово", report_url="/reports/multi_report.html")
        except Exception as e:
            _set_job(job_id, status="error", message="Ошибка", error=str(e))
        finally:
            analyzer.close()

    job_id = _start_job(job, games)
    return redirect(url_for("status_page", job_id=job_id))


@app.route("/status/<job_id>")
def status_page(job_id):
    return _render_status(job_id)


@app.route("/reports/<path:filename>")
def report_file(filename):
    if not os.path.isdir(OUTPUT_DIR):
        abort(404)
    return send_from_directory(OUTPUT_DIR, filename)


def run():
    app.run(host="127.0.0.1", port=5000, debug=False)


if __name__ == "__main__":
    run()
