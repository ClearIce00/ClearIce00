"""Build animated SVGs (contribution snake + self-playing tetris) from the public GitHub contribution calendar."""
import argparse
import random
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
import sys


USERNAME = "ClearIce00"
GAME_DURATION = 34          # seconds per mini game
CARD_W, CARD_H = 920, 228

TETRIS_COLS, TETRIS_ROWS = 10, 14
TETRIS_CELL, TETRIS_PITCH = 9, 11
TETRIS_LEFT = (CARD_W - TETRIS_COLS * TETRIS_PITCH) / 2
TETRIS_TOP = 62


class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "td" and attrs.get("id", "").startswith("contribution-day-component-"):
            self.days[date.fromisoformat(attrs["data-date"])] = int(attrs["data-level"])


THEMES = {
    "dark": dict(bg="#070e20", end="#151435", border="#4e4087", text="#ecf6ff", dim="#a0abd2",
                 grid=["#202943", "#27496c", "#386c95", "#8472ed", "#a991ff"],
                 a="#59f8d9", b="#b693ff", c="#ed8eff", eye="#081321",
                 piece=dict(I="#59f8d9", O="#ffe066", T="#b693ff", S="#6ff29a",
                            Z="#ff6b8b", J="#6ea8ff", L="#ffb05c")),
    "light": dict(bg="#f8faff", end="#ede9ff", border="#b9acef", text="#24224b", dim="#575888",
                  grid=["#dbe2f5", "#a8cfed", "#76aedb", "#8b74df", "#6242bb"],
                  a="#007b78", b="#7145df", c="#b1269d", eye="#ffffff",
                  piece=dict(I="#00897b", O="#b8860b", T="#7145df", S="#1f9d4c",
                             Z="#d6336c", J="#2f6fd6", L="#c96a00"))
}


def _normalize(cells):
    mnx = min(x for x, _ in cells)
    mny = min(y for _, y in cells)
    return tuple(sorted((x - mnx, y - mny) for x, y in cells))


TETROMINOES = {k: tuple(_normalize(s) for s in v) for k, v in {
    "I": ([(0, 0), (1, 0), (2, 0), (3, 0)], [(0, 0), (0, 1), (0, 2), (0, 3)]),
    "O": ([(0, 0), (1, 0), (0, 1), (1, 1)],),
    "T": ([(1, 0), (0, 1), (1, 1), (2, 1)], [(1, 0), (1, 1), (2, 1), (1, 2)],
          [(0, 1), (1, 1), (2, 1), (1, 2)], [(0, 0), (1, 0), (1, 1), (1, 2)]),
    "S": ([(1, 0), (2, 0), (0, 1), (1, 1)], [(0, 0), (0, 1), (1, 1), (1, 2)]),
    "Z": ([(0, 0), (1, 0), (1, 1), (2, 1)], [(1, 0), (0, 1), (1, 1), (0, 2)]),
    "J": ([(0, 0), (0, 1), (1, 1), (2, 1)], [(1, 0), (2, 0), (1, 1), (1, 2)],
          [(0, 1), (1, 1), (2, 1), (2, 2)], [(1, 0), (1, 1), (0, 2), (1, 2)]),
    "L": ([(2, 0), (0, 1), (1, 1), (2, 1)], [(1, 0), (1, 1), (1, 2), (2, 2)],
          [(0, 1), (1, 1), (2, 1), (0, 2)], [(0, 0), (1, 0), (1, 1), (1, 2)]),
}.items()}


def _cell_pixel(col, row):
    return (TETRIS_LEFT + col * TETRIS_PITCH + (TETRIS_PITCH - TETRIS_CELL) / 2,
            TETRIS_TOP + row * TETRIS_PITCH + (TETRIS_PITCH - TETRIS_CELL) / 2)


def simulate_tetris(seed=20261224, max_pieces=30, target_lines=9):
    """Play a deterministic tetris game with a simple heuristic bot and record every motion."""
    rng = random.Random(seed)
    cols, rows = TETRIS_COLS, TETRIS_ROWS
    board = [[None] * cols for _ in range(rows)]
    pieces, records, line_log, queue = [], [], [], []
    lines_total = score = 0
    t = 0.30

    def emit(rec, when, x=None, y=None, op=None):
        rec["ev"].append((when, x, y, op))

    while len(pieces) < max_pieces and lines_total < target_lines:
        if not queue:
            queue = list("IOTSZJL")
            rng.shuffle(queue)
        name = queue.pop(0)
        states = TETROMINOES[name]

        best = None
        for r, cells in enumerate(states):
            w = max(dx for dx, _ in cells) + 1
            h = max(dy for _, dy in cells)
            for c in range(cols - w + 1):
                if any(board[dy][c + dx] for dx, dy in cells):
                    continue
                y = 0
                while y + h + 1 < rows and not any(board[y + 1 + dy][c + dx] for dx, dy in cells):
                    y += 1
                temp = [row[:] for row in board]
                for dx, dy in cells:
                    temp[y + dy][c + dx] = name
                full = [i for i in range(rows) if all(temp[i])]
                kept = [row for i, row in enumerate(temp) if i not in full]
                stacked = [[None] * cols for _ in range(len(full))] + kept
                heights, holes = [], 0
                for col in range(cols):
                    top = next((i for i in range(rows) if stacked[i][col]), rows)
                    heights.append(rows - top)
                    seen = False
                    for i in range(rows):
                        if stacked[i][col]:
                            seen = True
                        elif seen:
                            holes += 1
                agg = sum(heights)
                bump = sum(abs(heights[i] - heights[i + 1]) for i in range(cols - 1))
                value = 0.76 * len(full) - 0.51 * agg - 0.36 * holes - 0.18 * bump - 0.001 * c
                if best is None or value > best[0]:
                    best = (value, r, c, y)
        if best is None:
            break
        _, target_r, target_c, land = best
        states_r = states[target_r]
        spawn = states[0]
        spawn_w = max(dx for dx, _ in spawn) + 1
        spawn_x = (cols - spawn_w) // 2

        recs = [{"name": name, "ev": [], "col": None, "row": None} for _ in range(4)]
        records.extend(recs)
        spawn_time = t

        def place(recs_list, state, ox, oy, when, with_opacity=False):
            for rec, (dx, dy) in zip(recs_list, state):
                x, y = _cell_pixel(ox + dx, oy + dy)
                emit(rec, when, x=x, y=y, op=1.0 if with_opacity else None)

        place(recs, spawn, spawn_x, 0, spawn_time, with_opacity=True)
        cur = spawn_time

        for st in {0: [], 1: [1], 2: [1, 2], 3: [3]}[target_r]:
            cur += 0.11
            place(recs, states[st], spawn_x, 0, cur)
        cx, cells_now = spawn_x, states[target_r]
        while cx != target_c:
            cx += 1 if target_c > cx else -1
            cur += 0.075
            place(recs, states_r, cx, 0, cur)
        cells_now = states_r
        cy, drop_x = 0, cx
        while cy < land:
            cy += 1
            cur += 0.045
            place(recs, cells_now, drop_x, cy, cur)
        lock = cur + 0.05
        for rec, (dx, dy) in zip(recs, cells_now):
            rec["col"], rec["row"] = drop_x + dx, cy + dy
            board[cy + dy][drop_x + dx] = rec

        full = [i for i in range(rows) if all(board[i])]
        if full:
            flash, clear_t = lock + 0.06, lock + 0.30
            for i in full:
                for col in range(cols):
                    rec = board[i][col]
                    emit(rec, flash, op=0.35)
                    emit(rec, flash + 0.10, op=1.0)
                    emit(rec, clear_t, op=0.0)
            cleared = set(full)
            new_board = [[None] * cols for _ in range(rows)]
            for row in range(rows):
                if row in cleared:
                    continue
                shift = sum(1 for i in full if i > row)
                for col in range(cols):
                    rec = board[row][col]
                    if rec is None:
                        continue
                    nr = row + shift
                    new_board[nr][col] = rec
                    if shift:
                        rec["row"] = nr
                        x, y = _cell_pixel(col, nr)
                        emit(rec, clear_t, y=y)
            board = new_board
            lines_total += len(full)
            score += (0, 100, 300, 500, 800)[len(full)]
            line_log.append((clear_t, lines_total, score))
            t = clear_t + 0.35
        else:
            t = lock + 0.20
        pieces.append({"name": name, "spawn": spawn_time, "cells": spawn})

    content_end = t
    fade = content_end + 0.35
    total = fade + 0.15
    for rec in records:
        emit(rec, fade, op=0.0)
    snapshot = [(col, row, rec["name"]) for row, line in enumerate(board)
                for col, rec in enumerate(line) if rec is not None]
    return {"records": records, "pieces": pieces, "line_log": line_log,
            "total": total, "snapshot": snapshot}


def _fmt(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def _cell_animations(rec, total):
    ev = rec["ev"]
    init_x = next(x for _, x, _, _ in ev if x is not None)
    init_y = next(y for _, _, y, _ in ev if y is not None)
    anims = []
    for key, init in (("x", init_x), ("y", init_y), ("op", 0.0)):
        raw = [(0.0, init)]
        for when, x, y, op in ev:
            v = x if key == "x" else y if key == "y" else op
            if v is not None:
                raw.append((min(0.9995, when / total), v))
        pts = [(raw[0][0], raw[0][1])]
        for f, v in raw[1:]:
            f = round(f, 5)
            if f <= pts[-1][0]:
                if f == pts[-1][0] and v != pts[-1][1]:
                    if len(pts) > 1:
                        pts[-1] = (f, v)
                    else:
                        pts.append((max(f, 0.00001), v))
                continue
            if v == pts[-1][1]:
                continue
            pts.append((f, v))
        if pts[-1][0] < 1.0:
            pts.append((1.0, pts[-1][1]))
        key_times = ";".join(f"{f:.5f}".rstrip("0").rstrip(".") for f, _ in pts)
        values = ";".join(_fmt(v) for _, v in pts)
        attr = "opacity" if key == "op" else key
        anims.append(f'<animate attributeName="{attr}" dur="{GAME_DURATION}s" repeatCount="indefinite" '
                     f'calcMode="discrete" keyTimes="{key_times}" values="{values}"/>')
    return init_x, init_y, "".join(anims)


def _kt(f):
    return f"{f:.5f}".rstrip("0").rstrip(".") or "0"


def _gate(j, n, start, end):
    if n == 1:
        return 1, ""
    if j == 0:
        return 1, (f'<animate attributeName="opacity" dur="{GAME_DURATION}s" repeatCount="indefinite" '
                   f'calcMode="discrete" keyTimes="0;{_kt(end)};1" values="1;0;0"/>')
    if j == n - 1:
        return 0, (f'<animate attributeName="opacity" dur="{GAME_DURATION}s" repeatCount="indefinite" '
                   f'calcMode="discrete" keyTimes="0;{_kt(start)};1" values="0;1;1"/>')
    return 0, (f'<animate attributeName="opacity" dur="{GAME_DURATION}s" repeatCount="indefinite" '
               f'calcMode="discrete" keyTimes="0;{_kt(start)};{_kt(end)};1" values="0;1;0;0"/>')


def render_tetris_body(theme, sim):
    t = THEMES[theme]
    pal = t["piece"]
    total = sim["total"]
    frac = lambda when: when / total
    out = []

    frame_w = TETRIS_COLS * TETRIS_PITCH + 14
    frame_h = TETRIS_ROWS * TETRIS_PITCH + 14
    out.append(f'<text x="210" y="37" fill="{t["dim"]}" font-size="11" letter-spacing="1.4">/ AUTO TETRIS</text>')
    out.append(f'<rect x="{_fmt(TETRIS_LEFT - 7)}" y="{TETRIS_TOP - 7}" width="{frame_w}" height="{frame_h}" rx="11" fill="{t["bg"]}" fill-opacity=".55" stroke="{t["border"]}" stroke-opacity=".85"/>')
    out.append(f'<rect x="{_fmt(TETRIS_LEFT)}" y="{TETRIS_TOP}" width="{TETRIS_COLS * TETRIS_PITCH}" height="{TETRIS_ROWS * TETRIS_PITCH}" fill="url(#cellgrid)"/>')

    for rec in sim["records"]:
        ix, iy, anims = _cell_animations(rec, total)
        out.append(f'<rect class="motion" x="{_fmt(ix)}" y="{_fmt(iy)}" width="{TETRIS_CELL}" height="{TETRIS_CELL}" rx="2" fill="{pal[rec["name"]]}" opacity="0">{anims}</rect>')

    still = [f'<g class="still">']
    for col, row, name in sim["snapshot"]:
        still.append(f'<rect x="{_fmt(TETRIS_LEFT + col * TETRIS_PITCH + 1)}" y="{_fmt(TETRIS_TOP + row * TETRIS_PITCH + 1)}" width="{TETRIS_CELL}" height="{TETRIS_CELL}" rx="2" fill="{pal[name]}"/>')
    still.append('</g>')
    out.extend(still)

    hx = 282
    out.append(f'<circle cx="{hx}" cy="80" r="3.2" fill="{t["a"]}"><animate attributeName="opacity" values="1;.25;1" dur="1.4s" repeatCount="indefinite"/></circle>')
    out.append(f'<text x="{hx + 10}" y="84" fill="{t["a"]}" font-weight="800" font-size="13" letter-spacing="1.6">AUTO PLAY</text>')
    out.append(f'<text x="{hx}" y="112" fill="{t["dim"]}" font-size="10" letter-spacing="1.4">LINES</text>')

    log = sim["line_log"]
    if log:
        line_states = [(0.0, frac(log[0][0]), (0, 0))]
        for idx, (clear_t, lines_n, score_n) in enumerate(log):
            end = frac(log[idx + 1][0]) if idx + 1 < len(log) else None
            line_states.append((frac(clear_t), end, (lines_n, score_n)))
    else:
        line_states = [(0.0, None, (0, 0))]

    for j, (start, end, (lines_n, score_n)) in enumerate(line_states):
        init, anim = _gate(j, len(line_states), start, end)
        out.append(f'<text x="{hx}" y="140" fill="{t["text"]}" font-weight="800" font-size="26" letter-spacing="1" opacity="{init}">{lines_n:02d}{anim}</text>')

    out.append(f'<text x="{hx}" y="176" fill="{t["dim"]}" font-size="10" letter-spacing="1.4">SCORE</text>')
    for j, (start, end, (lines_n, score_n)) in enumerate(line_states):
        init, anim = _gate(j, len(line_states), start, end)
        out.append(f'<text x="{hx}" y="198" fill="{t["text"]}" font-size="15" font-weight="700" letter-spacing="1" opacity="{init}">{score_n:06d}{anim}</text>')

    nx, ny = 574, 94
    out.append(f'<text x="{nx}" y="84" fill="{t["dim"]}" font-size="10" letter-spacing="1.4">NEXT</text>')
    out.append(f'<rect x="{nx}" y="{ny}" width="48" height="48" rx="8" fill="{t["bg"]}" fill-opacity=".45" stroke="{t["border"]}" stroke-opacity=".85"/>')
    pieces = sim["pieces"]
    for j, piece in enumerate(pieces):
        start = 0.0 if j == 0 else frac(pieces[j - 1]["spawn"])
        end = frac(piece["spawn"]) if j < len(pieces) - 1 else None
        init, anim = _gate(j, len(pieces), start, end)
        cells = piece["cells"]
        w = max(dx for dx, _ in cells) + 1
        h = max(dy for _, dy in cells) + 1
        pv, pp = 7, 8
        ox = nx + 24 - w * pp / 2
        oy = ny + 24 - h * pp / 2
        rects = "".join(f'<rect x="{_fmt(ox + dx * pp)}" y="{_fmt(oy + dy * pp)}" width="{pv}" height="{pv}" rx="1.6" fill="{pal[piece["name"]]}"/>' for dx, dy in cells)
        out.append(f'<g opacity="{init}">{anim}{rects}</g>')
    out.append(f'<text x="{nx}" y="172" fill="{t["dim"]}" font-size="10" letter-spacing="1.4">LEVEL 01</text>')
    out.append(f'<text x="{nx}" y="190" fill="{t["dim"]}" font-size="10" letter-spacing="1.2">10 × 14 BOT</text>')

    out.append(f'<text x="28" y="213" fill="{t["dim"]}" font-size="10" letter-spacing="1.2">AUTO TETRIS · SELF-PLAYING</text>')
    out.append(f'<text x="892" y="213" text-anchor="end" fill="{t["dim"]}" font-size="10" letter-spacing="1.1">{USERNAME.upper()} / ARCADE MODE</text>')
    return out


def render(days, theme, arcade=False):
    t = THEMES[theme]
    first, last = min(days), max(days)
    sunday = first - timedelta(days=(first.weekday() + 1) % 7)
    cols = (last - sunday).days // 7 + 1
    width, height = CARD_W, CARD_H
    pitch, top = 16, 67
    left = (width - (cols - 1) * pitch) / 2
    xy = lambda cell: (left + pitch * cell[0], top + pitch * cell[1])
    route = [(x, y) for y in range(7) for x in (range(cols) if y % 2 == 0 else range(cols - 1, -1, -1))]
    occupied = [(day - sunday).days // 7 for day, level in days.items() if level]
    start = max(0, min(occupied) - 2) if occupied else 0
    stop = min(cols - 1, max(occupied) + 2) if occupied else cols - 1
    if start == stop: start, stop = 0, cols - 1
    track = [point for point in route if start <= point[0] <= stop]
    order = {p: i for i, p in enumerate(track)}
    path = "M" + " L".join(f"{x:g},{y:g}" for x, y in map(xy, track))
    duration = GAME_DURATION
    active = sum(level > 0 for level in days.values())

    snake = []
    snake.append(f'<text x="210" y="37" fill="{t["dim"]}" font-size="11" letter-spacing="1.4">/ CONTRIBUTION SNAKE</text>')
    for x, y in route:
        px, py = xy((x, y))
        day = sunday + timedelta(days=x * 7 + y)
        if day not in days:
            continue
        level = days[day]
        box = f'<rect x="{px-5.5:g}" y="{py-5.5:g}" width="11" height="11" rx="2.6" fill="{t["grid"][level]}"'
        if level:
            p = order[(x, y)] / (len(track) - 1)
            before = max(0, p - .001)
            after = min(.999, p + .006)
            if before < after:
                snake.append(f'{box} class="motion"><animate attributeName="opacity" dur="{duration}s" repeatCount="indefinite" values="1;1;.12;.12" keyTimes="0;{before:.5f};{after:.5f};1"/></rect>')
                snake.append(f'{box} class="still"/>')
                continue
        snake.append(box + "/>")
    snake.append(f'<rect x="28" y="194" width="864" height="3" rx="1.5" fill="{t["grid"][0]}"/><rect class="motion" x="28" y="194" height="3" rx="1.5" fill="url(#signal)"><animate attributeName="width" from="0" to="864" dur="{duration}s" repeatCount="indefinite"/></rect>')
    snake.append(f'<text x="28" y="213" fill="{t["dim"]}" font-size="10" letter-spacing="1.2">GITHUB CONTRIBUTION GRID</text><text x="892" y="213" text-anchor="end" fill="{t["dim"]}" font-size="10" letter-spacing="1.1">{active:03d} ACTIVE DAYS</text>')
    # Layers render tail first and the directional head last. Delay puts each
    # segment behind the head; visibility hides the idle tail at startup.
    for idx in range(10, -1, -1):
        delay = idx * .073
        color = t["a"] if idx < 3 else t["b"] if idx < 7 else t["c"]
        snake.append(f'<g class="motion" visibility="hidden"><set attributeName="visibility" to="visible" begin="{delay:.3f}s"/><animateMotion dur="{duration}s" begin="{delay:.3f}s" repeatCount="indefinite" rotate="auto" calcMode="paced"><mpath xlink:href="#snake-track"/></animateMotion>')
        if idx == 0:
            snake.append(f'<circle r="11" fill="{t["a"]}" opacity=".22"/><path d="M-6-5H3L8 0 3 5H-6Q-8 5-8 3V-3Q-8-5-6-5Z" fill="{t["a"]}"/><circle cx="3" cy="-1.8" r="1" fill="{t["eye"]}"/><circle cx="3" cy="1.8" r="1" fill="{t["eye"]}"/>')
        else:
            side = 11 - idx * .47
            snake.append(f'<rect x="{-side/2:.2f}" y="{-side/2:.2f}" width="{side:.2f}" height="{side:.2f}" rx="2.7" fill="{color}" opacity="{1-idx*.055:.2f}"/>')
        snake.append('</g>')

    tetris_body = render_tetris_body(theme, simulate_tetris()) if arcade else []

    grid_pattern = ""
    if arcade:
        grid_pattern = (f'<pattern id="cellgrid" x="{_fmt(TETRIS_LEFT)}" y="{TETRIS_TOP}" width="{TETRIS_PITCH}" height="{TETRIS_PITCH}" '
                        f'patternUnits="userSpaceOnUse"><rect x="1" y="1" width="{TETRIS_CELL}" height="{TETRIS_CELL}" rx="2" fill="{t["grid"][0]}" opacity=".55"/></pattern>')

    cycle = GAME_DURATION * 2
    gate_snake = (f'<animate attributeName="opacity" dur="{cycle}s" repeatCount="indefinite" calcMode="discrete" '
                  f'keyTimes="0;0.5;1" values="1;0;0"/>')
    gate_tetris = (f'<animate attributeName="opacity" dur="{cycle}s" repeatCount="indefinite" calcMode="discrete" '
                   f'keyTimes="0;0.5;1" values="0;1;1"/>')

    desc = (f'A looping arcade card on @{USERNAME}’s public GitHub contribution calendar: an animated snake traces the '
            f'contribution grid, then a self-playing game of Tetris takes over, alternating every {GAME_DURATION} seconds. '
            f'{active} active days in this snapshot.') if arcade else (
            f'A looping arcade snake on @{USERNAME}’s public GitHub contribution calendar. {active} active days in this snapshot.')

    output = [f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
<title id="title">Neon Trace: contribution snake{' + auto tetris' if arcade else ''}</title>
<desc id="desc">{desc}</desc>
<defs>
  <linearGradient id="panel" x2="1" y2="1"><stop stop-color="{t['bg']}"/><stop offset="1" stop-color="{t['end']}"/></linearGradient>
  <linearGradient id="signal"><stop stop-color="{t['a']}"/><stop offset=".55" stop-color="{t['b']}"/><stop offset="1" stop-color="{t['c']}"/></linearGradient>
  <pattern id="mesh" width="16" height="16" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".65" fill="{t['b']}" opacity=".29"/></pattern>
  {grid_pattern}
  <radialGradient id="halo"><stop stop-color="{t['a']}" stop-opacity=".20"/><stop offset="1" stop-color="{t['a']}" stop-opacity="0"/></radialGradient>
  <path id="snake-track" d="{path}"/>
  <clipPath id="card"><rect x="1" y="1" width="918" height="226" rx="19"/></clipPath>
</defs>
<style>
  text {{ font-family: ui-monospace, SFMono-Regular, Consolas, monospace; }}
  .still {{display:none}}
  @media (prefers-reduced-motion: reduce) {{.motion{{display:none}} .still{{display:inline}}}}
</style>
<g clip-path="url(#card)">
  <rect width="920" height="228" fill="url(#panel)"/>
  <rect width="920" height="228" fill="url(#mesh)"/>
  <ellipse cx="134" cy="20" rx="304" ry="112" fill="url(#halo)"/>
  <path d="M22 52H898 M22 180H898" stroke="{t['border']}" opacity=".64"/>
  <path d="M24 11H166 M754 217H896" stroke="url(#signal)" stroke-width="2.6"/>
  <path d="M25 27l5 5-5 5-5-5z M895 27l5 5-5 5-5-5z" fill="url(#signal)"/>
  <text x="42" y="38" fill="{t['text']}" font-weight="800" font-size="22" letter-spacing="1.1">NEON TRACE</text>
''']
    if arcade:
        output.append(f'''  <g fill="none" stroke="{t['border']}" stroke-width="1.2"><rect x="736" y="21" width="68" height="22" rx="11"/><rect x="810" y="21" width="70" height="22" rx="11"/></g>
  <text x="770" y="36.5" text-anchor="middle" fill="{t['dim']}" font-weight="700" font-size="10.5" letter-spacing="1.1">SNAKE</text>
  <text x="845" y="36.5" text-anchor="middle" fill="{t['dim']}" font-weight="700" font-size="10.5" letter-spacing="1.1">TETRIS</text>
''')
        # active pill overlays follow each scene
        output.append(f'''  <g>{gate_snake}<rect x="736" y="21" width="68" height="22" rx="11" fill="url(#signal)"/><text x="770" y="36.5" text-anchor="middle" fill="{t['bg']}" font-weight="800" font-size="10.5" letter-spacing="1.1">SNAKE</text></g>
  <g>{gate_tetris}<rect x="810" y="21" width="70" height="22" rx="11" fill="url(#signal)"/><text x="845" y="36.5" text-anchor="middle" fill="{t['bg']}" font-weight="800" font-size="10.5" letter-spacing="1.1">TETRIS</text></g>''')
    output.append('  <g id="scene-snake">' + (gate_snake if arcade else '') + "\n    " + "\n    ".join(snake) + "\n  </g>")
    if arcade:
        output.append('  <g id="scene-tetris">' + gate_tetris + "\n    " + "\n    ".join(tetris_body) + "\n  </g>")
    output.append(f'</g><rect x=".75" y=".75" width="918.5" height="226.5" rx="19" fill="none" stroke="{t["border"]}" stroke-width="1.5"/></svg>')
    return "\n".join(output) + "\n"


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--html", type=Path, help="Render a saved public calendar snapshot instead of fetching.")
    args.add_argument("--output", type=Path, default=Path("assets"))
    opts = args.parse_args()
    if opts.html:
        markup = opts.html.read_text(encoding="utf-8")
    else:
        req = Request(f"https://github.com/users/{USERNAME}/contributions",
                      headers={"User-Agent": "GitHub profile contribution visualization"})
        with urlopen(req, timeout=35) as response:
            markup = response.read().decode("utf-8")
    cal = Calendar()
    cal.feed(markup)
    if not 350 <= len(cal.days) <= 372 or not all(0 <= x <= 4 for x in cal.days.values()):
        sys.exit(f"Unexpected public calendar ({len(cal.days)} dates); leaving published SVGs unchanged.")
    opts.output.mkdir(parents=True, exist_ok=True)
    for theme in THEMES:
        (opts.output / f"neon-trace-{theme}.svg").write_text(render(cal.days, theme, arcade=False), encoding="utf-8")
        (opts.output / f"arcade-{theme}.svg").write_text(render(cal.days, theme, arcade=True), encoding="utf-8")
    print(f"Rendered {len(cal.days)} days, {sum(v > 0 for v in cal.days.values())} active, {min(cal.days)} through {max(cal.days)}.")


if __name__ == "__main__":
    main()
