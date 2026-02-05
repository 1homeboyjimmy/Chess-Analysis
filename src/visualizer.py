import chess
import chess.svg
import os
import webbrowser
import io


def save_last_blunder_svg(pgn_str, results, output_file="output/last_error.svg"):
    pgn_reader = io.StringIO(pgn_str)
    game = chess.pgn.read_game(pgn_reader)
    board = game.board()

    # Создаём папку output, если её нет
    os.makedirs(os.path.dirname(output_file), exist_ok=True)

    for node, result in zip(game.mainline(), results):
        if result["classification"] in ["Mistake", "Blunder"]:
            svg = chess.svg.board(
                board,
                arrows=[chess.svg.Arrow(node.move.from_square, node.move.to_square)],
                size=400,
                coordinates=True,  # Показывать координаты (a1, h8 и т.д.)
                lastmove=node.move  # Подсветка последнего хода
            )
            with open(output_file, "w") as f:
                f.write(svg)
            print(f"✅ Saved SVG of {result['classification']} to {output_file}")

            # Открываем SVG в браузере
            abs_path = os.path.abspath(output_file)
            webbrowser.open(f"file://{abs_path}")
            break
        board.push(node.move)