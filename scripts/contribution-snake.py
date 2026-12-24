"""Build animated SVGs (contribution snake + self-playing horizontal tetris) from the public GitHub contribution calendar."""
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

GRID_PITCH = 16
GRID_TOP = 67
BLOCK = 11                  # size of a grid cell / tetris block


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
                            Z="#ff6b8b", J="#6ea8ff", L="#ffb05c"),
                 apple="#ff5d7a", leaf="#7ef2a8"),
    "light": dict(bg="#f8faff", end="#ede9ff", border="#b9acef", text="#24224b", dim="#575888",
                  grid=["#dbe2f5", "#a8cfed", "#76aedb", "#8b74df", "#6242bb"],
                  a="#007b78", b="#7145df", c="#b1269d", eye="#ffffff",
                  piece=dict(I="#00897b", O="#b8860b", T="#7145df", S="#1f9d4c",
                             Z="#d6336c", J="#2f6fd6", L="#c96a00"),
                  apple="#e03358", leaf="#1f9d4c")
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


def simulate_tetris(cols, left, top, seed=20261224, max_pieces=40, target_cols=14):
    """Bot plays tetris on the 7-row contribution grid: pieces enter from the left, glide all the
    way right, drop, and a fully filled column (all 7 cells) clears and shifts the board right."""
    rows = 7
    half = BLOCK / 2
    rng = random.Random(seed)
    board = [[None] * cols for _ in range(rows)]
    pieces, records, clear_log, queue = [], [], [], []
    cleared_total = score = 0
    t = 0.30

    def cell_xy(col, row):
        return (left + col * GRID_PITCH - half, top + row * GRID_PITCH - half)

    def emit(rec, when, x=None, y=None, op=None):
        rec["ev"].append((when, x, y, op))

    while len(pieces) < max_pieces and cleared_total < target_cols:
        if not queue:
            queue = list("IOTSZJL")
            rng.shuffle(queue)
        name = queue.pop(0)
        states = TETROMINOES[name]
        heights = []
        for col in range(cols):
            top_row = next((r for r in range(rows) if board[r][col]), rows)
            heights.append(rows - top_row)

        best = None
        for r, cells in enumerate(states):
            w = max(dx for dx, _ in cells) + 1
            h = max(dy for _, dy in cells) + 1
            for c in range(cols - w + 1):
                if any(board[dy][c + dx] for dx, dy in cells):
                    continue
                y = 0
                while y + h < rows and not any(board[y + 1 + dy][c + dx] for dx, dy in cells):
                    y += 1
                temp = [row[:] for row in board]
                for dx, dy in cells:
                    temp[y + dy][c + dx] = name
                full = [col for col in range(cols) if all(temp[row][col] for row in range(rows))]
                cleared_set = set(full)
                kept = [col for col in range(cols) if col not in cleared_set]
                stacked = [[None] * cols for _ in range(rows)]
                for nc, oc in enumerate(kept, start=cols - len(kept)):
                    for row in range(rows):
                        stacked[row][nc] = temp[row][oc]
                holes, placed_heights = 0, []
                for col in range(cols):
                    top_row = next((row for row in range(rows) if stacked[row][col]), rows)
                    placed_heights.append(rows - top_row)
                    seen = False
                    for row in range(rows):
                        if stacked[row][col]:
                            seen = True
                        elif seen:
                            holes += 1
                agg = sum(placed_heights)
                bump = sum(abs(placed_heights[i] - placed_heights[i + 1]) for i in range(cols - 1))
                value = 14.0 * len(full) - 0.55 * agg - 4.0 * holes - 0.35 * bump + 0.01 * c
                if best is None or value > best[0]:
                    best = (value, r, c, y)
        if best is None:
            break
        _, target_r, target_c, land = best
        states_r = states[target_r]
        spawn = states[0]
        h_spawn = max(dy for _, dy in spawn) + 1
        w_rot = max(dx for dx, _ in states_r) + 1
        h_rot = max(dy for _, dy in states_r) + 1
        # glide altitude: keep the piece above every stack column it passes on its way right
        slide_row = max(0, rows - max(heights[:target_c + w_rot]) - max(h_rot, h_spawn))

        recs = [{"name": name, "ev": [], "col": None, "row": None} for _ in range(4)]
        records.extend(recs)
        spawn_time = t

        def place(state, ox, oy, when, with_opacity=False):
            for rec, (dx, dy) in zip(recs, state):
                x, y = cell_xy(ox + dx, oy + dy)
                emit(rec, when, x=x, y=y, op=1.0 if with_opacity else None)

        place(spawn, 0, slide_row, spawn_time, with_opacity=True)
        cur = spawn_time
        for st in {0: [], 1: [1], 2: [1, 2], 3: [3]}[target_r]:
            cur += 0.05
            place(states[st], 0, slide_row, cur)
        cx = 0
        while cx != target_c:
            cx += 1
            cur += 0.009
            place(states_r, cx, slide_row, cur)
        cy = slide_row
        while cy < land:
            cy += 1
            cur += 0.022
            place(states_r, target_c, cy, cur)
        lock = cur + 0.05
        for rec, (dx, dy) in zip(recs, states_r):
            rec["col"], rec["row"] = target_c + dx, land + dy
            board[land + dy][target_c + dx] = rec

        full = [col for col in range(cols) if all(board[row][col] for row in range(rows))]
        if full:
            flash, clear_t = lock + 0.06, lock + 0.30
            for col in full:
                for row in range(rows):
                    rec = board[row][col]
                    emit(rec, flash, op=0.35)
                    emit(rec, flash + 0.10, op=1.0)
                    emit(rec, clear_t, op=0.0)
            cleared_set = set(full)
            new_board = [[None] * cols for _ in range(rows)]
            for col in range(cols):
                if col in cleared_set:
                    continue
                nc = col + sum(1 for f in full if f > col)
                if nc != col:
                    for row in range(rows):
                        rec = board[row][col]
                        if rec is None:
                            continue
                        rec["col"] = nc
                        x, y = cell_xy(nc, row)
                        emit(rec, clear_t, x=x)
                        new_board[row][nc] = rec
                else:
                    for row in range(rows):
                        new_board[row][col] = board[row][col]
            board = new_board
            cleared_total += len(full)
            score += {1: 100, 2: 300, 3: 500, 4: 800}.get(len(full), 1000)
            clear_log.append((clear_t, cleared_total, score))
            t = clear_t + 0.35
        else:
            t = lock + 0.20
        pieces.append({"name": name, "spawn": spawn_time})

    content_end = t
    fade = content_end + 0.35
    total = fade + 0.15
    for rec in records:
        emit(rec, fade, op=0.0)
    snapshot = [(col, row, rec["name"]) for row, line in enumerate(board)
                for col, rec in enumerate(line) if rec is not None]
    return {"records": records, "clear_log": clear_log, "total": total, "snapshot": snapshot}


def _fmt(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def _kt(f):
    return f"{f:.5f}".rstrip("0").rstrip(".") or "0"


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
        key_times = ";".join(_kt(f) for f, _ in pts)
        values = ";".join(_fmt(v) for _, v in pts)
        attr = "opacity" if key == "op" else key
        anims.append(f'<animate attributeName="{attr}" dur="{GAME_DURATION}s" repeatCount="indefinite" '
                     f'calcMode="discrete" keyTimes="{key_times}" values="{values}"/>')
    return init_x, init_y, "".join(anims)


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


def render_tetris_body(theme, sim, grid_plain, left, top):
    t = THEMES[theme]
    pal = t["piece"]
    total = sim["total"]
    frac = lambda when: when / total
    half = BLOCK / 2
    out = []
    out.append(f'<text x="210" y="37" fill="{t["dim"]}" font-size="11" letter-spacing="1.4">/ AUTO TETRIS · RUNS RIGHT</text>')
    out.extend(grid_plain)
    for rec in sim["records"]:
        ix, iy, anims = _cell_animations(rec, total)
        out.append(f'<rect class="motion" x="{_fmt(ix)}" y="{_fmt(iy)}" width="{BLOCK}" height="{BLOCK}" rx="2.6" fill="{pal[rec["name"]]}" opacity="0">{anims}</rect>')
    out.append('<g class="still">')
    for col, row, name in sim["snapshot"]:
        x, y = left + col * GRID_PITCH - half, top + row * GRID_PITCH - half
        out.append(f'<rect x="{_fmt(x)}" y="{_fmt(y)}" width="{BLOCK}" height="{BLOCK}" rx="2.6" fill="{pal[name]}"/>')
    out.append('</g>')
    out.append(f'<rect x="28" y="194" width="864" height="3" rx="1.5" fill="{t["grid"][0]}"/><rect class="motion" x="28" y="194" height="3" rx="1.5" fill="url(#signal)"><animate attributeName="width" from="0" to="864" dur="{GAME_DURATION}s" repeatCount="indefinite"/></rect>')
    out.append(f'<text x="28" y="213" fill="{t["dim"]}" font-size="10" letter-spacing="1.2">AUTO TETRIS · SELF-PLAYING</text>')

    log = sim["clear_log"]
    if log:
        states = [(0.0, frac(log[0][0]), (0, 0))]
        for idx, (clear_t, lines_n, score_n) in enumerate(log):
            end = frac(log[idx + 1][0]) if idx + 1 < len(log) else None
            states.append((frac(clear_t), end, (lines_n, score_n)))
    else:
        states = [(0.0, None, (0, 0))]
    for j, (start, end, (lines_n, score_n)) in enumerate(states):
        init, anim = _gate(j, len(states), start, end)
        text = f"SCORE {score_n:06d} · CLEARS {lines_n:02d}"
        out.append(f'<text x="892" y="213" text-anchor="end" fill="{t["dim"]}" font-size="10" letter-spacing="1.1" opacity="{init}">{text}{anim}</text>')
    return out


def render(days, theme, arcade=False):
    t = THEMES[theme]
    first, last = min(days), max(days)
    sunday = first - timedelta(days=(first.weekday() + 1) % 7)
    cols = (last - sunday).days // 7 + 1
    width, height = CARD_W, CARD_H
    pitch, top = GRID_PITCH, GRID_TOP
    left = (width - (cols - 1) * pitch) / 2
    xy = lambda cell: (left + pitch * cell[0], top + pitch * cell[1])
    route = [(x, y) for y in range(7) for x in (range(cols) if y % 2 == 0 else range(cols - 1, -1, -1))]
    track = route
    order = {p: i for i, p in enumerate(track)}
    path = "M" + " L".join(f"{x:g},{y:g}" for x, y in map(xy, track))
    duration = GAME_DURATION
    active = sum(level > 0 for level in days.values())

    n_track = len(track)
    rng = random.Random(last.toordinal() * 7919 + 17)
    lo, hi = max(1, int(n_track * 0.14)), max(2, min(n_track - 2, int(n_track * 0.86)))
    apple_idx = []
    for i in range(min(5, max(1, (hi - lo + 1) // 4))):
        a = lo + (i * (hi - lo + 1)) // 5
        b = lo + ((i + 1) * (hi - lo + 1)) // 5 - 1
        k = rng.randint(a, max(a, b))
        if not apple_idx or k > apple_idx[-1]:
            apple_idx.append(k)
    apple_times = [k / (n_track - 1) for k in apple_idx]

    snake = []
    grid_plain = []
    snake.append(f'<text x="210" y="37" fill="{t["dim"]}" font-size="11" letter-spacing="1.4">/ CONTRIBUTION SNAKE</text>')
    for x, y in route:
        px, py = xy((x, y))
        day = sunday + timedelta(days=x * 7 + y)
        if day not in days:
            continue
        level = days[day]
        box = f'<rect x="{px-5.5:g}" y="{py-5.5:g}" width="{BLOCK}" height="{BLOCK}" rx="2.6" fill="{t["grid"][level]}"'
        grid_plain.append(box + "/>")
        if level:
            p = order.get((x, y))
            if p is not None:
                p = p / (len(track) - 1)
                before = max(0, p - .001)
                after = min(.999, p + .006)
                if before < after:
                    snake.append(f'{box} class="motion"><animate attributeName="opacity" dur="{duration}s" repeatCount="indefinite" values="1;1;.12;.12" keyTimes="0;{before:.5f};{after:.5f};1"/></rect>')
                    snake.append(f'{box} class="still"/>')
                    continue
        snake.append(box + "/>")
    snake.append(f'<rect x="28" y="194" width="864" height="3" rx="1.5" fill="{t["grid"][0]}"/><rect class="motion" x="28" y="194" height="3" rx="1.5" fill="url(#signal)"><animate attributeName="width" from="0" to="864" dur="{duration}s" repeatCount="indefinite"/></rect>')
    snake.append(f'<text x="28" y="213" fill="{t["dim"]}" font-size="10" letter-spacing="1.2">GITHUB CONTRIBUTION GRID</text><text x="892" y="213" text-anchor="end" fill="{t["dim"]}" font-size="10" letter-spacing="1.1">{active:03d} ACTIVE DAYS</text>')
    for k, eaten in zip(apple_idx, apple_times):
        px, py = xy(track[k])
        snake.append(f'<g class="motion" transform="translate({px:g},{py:g})"><animate attributeName="opacity" dur="{duration}s" repeatCount="indefinite" calcMode="discrete" keyTimes="0;{_kt(eaten)};1" values="1;0;0"/><circle r="7.4" fill="{t["apple"]}" opacity=".22"/><path d="M0-1.8C-1.5-4.1-5.2-3.6-5.2 0-5.2 2.9-2.7 5.2 0 5.2 2.7 5.2 5.2 2.9 5.2 0 5.2-3.6 1.5-4.1 0-1.8Z" fill="{t["apple"]}"/><path d="M.6-2.2C1.1-4.6 3.2-5.5 4.7-5.1 4.6-2.8 2.7-1.4.6-2.2Z" fill="{t["leaf"]}"/><path d="M0-1.9C0-3 .3-3.8.9-4.5" fill="none" stroke="{t["leaf"]}" stroke-width="1.1" stroke-linecap="round"/><circle cx="-1.8" cy="-.2" r="1" fill="#fff" opacity=".55"/></g>')
    # Layers render tail first and the directional head last. Delay puts each
    # segment behind the head; visibility hides the idle tail at startup, while
    # extra tail segments unlock each time the head eats an apple.
    base_len, grow = 11, 2
    max_len = base_len + grow * len(apple_times)
    for idx in range(max_len - 1, -1, -1):
        delay = idx * .040
        color = t["a"] if idx < 3 else t["b"] if idx < 7 else t["c"]
        if idx < base_len:
            snake.append(f'<g class="motion" visibility="hidden"><set attributeName="visibility" to="visible" begin="{delay:.3f}s"/><animateMotion dur="{duration}s" begin="{delay:.3f}s" repeatCount="indefinite" rotate="auto" calcMode="paced"><mpath xlink:href="#snake-track"/></animateMotion>')
            side, opac = 11 - idx * .47, 1 - idx * .055
        else:
            grow_at = apple_times[(idx - base_len) // grow]
            snake.append(f'<g class="motion" opacity="0"><animate attributeName="opacity" dur="{duration}s" repeatCount="indefinite" calcMode="discrete" keyTimes="0;{_kt(grow_at)};1" values="0;1;1"/><animateMotion dur="{duration}s" begin="{delay:.3f}s" repeatCount="indefinite" rotate="auto" calcMode="paced"><mpath xlink:href="#snake-track"/></animateMotion>')
            side, opac = max(4.6, 11 - idx * .47), max(.35, 1 - idx * .055)
        if idx == 0:
            snake.append(f'<circle r="11" fill="{t["a"]}" opacity=".22"/><path d="M-6-5H3L8 0 3 5H-6Q-8 5-8 3V-3Q-8-5-6-5Z" fill="{t["a"]}"/><circle cx="3" cy="-1.8" r="1" fill="{t["eye"]}"/><circle cx="3" cy="1.8" r="1" fill="{t["eye"]}"/>')
        else:
            snake.append(f'<rect x="{-side/2:.2f}" y="{-side/2:.2f}" width="{side:.2f}" height="{side:.2f}" rx="2.7" fill="{color}" opacity="{opac:.2f}"/>')
        snake.append('</g>')

    tetris_body = render_tetris_body(theme, simulate_tetris(cols, left, top), grid_plain, left, top) if arcade else []

    cycle = GAME_DURATION * 2
    gate_snake = (f'<animate attributeName="opacity" dur="{cycle}s" repeatCount="indefinite" calcMode="discrete" '
                  f'keyTimes="0;0.5;1" values="0;1;1"/>')
    gate_tetris = (f'<animate attributeName="opacity" dur="{cycle}s" repeatCount="indefinite" calcMode="discrete" '
                   f'keyTimes="0;0.5;1" values="1;0;0"/>')

    desc = (f'A looping arcade card on @{USERNAME}’s public GitHub contribution calendar: a self-playing game of Tetris '
            f'glides blocks to the right edge of the contribution grid and clears columns, then an animated snake traces the '
            f'grid eating apples on random cells and growing longer, alternating every {GAME_DURATION} seconds. Click the SVG '
            f'to switch games. {active} active days in this snapshot.') if arcade else (
            f'A looping arcade snake on @{USERNAME}’s public GitHub contribution calendar; it eats apples on random cells '
            f'and grows longer. {active} active days in this snapshot.')

    script = '''<script><![CDATA[
(function () {
  var svg = document.documentElement;
  if (!svg || typeof svg.setCurrentTime !== "function") { svg = document.querySelector("svg"); }
  if (!svg || typeof svg.setCurrentTime !== "function") { return; }
  var CYCLE = 68, HALF = 34;
  svg.addEventListener("click", function () {
    var now = svg.getCurrentTime();
    var phase = now % CYCLE;
    var offset = phase % HALF;
    svg.setCurrentTime(phase < HALF ? HALF + offset : offset);
  });
})();
]]></script>''' if arcade else ""

    output = [f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
<title id="title">Neon Trace: contribution snake{' + auto tetris' if arcade else ''}</title>
<desc id="desc">{desc}</desc>
<defs>
  <linearGradient id="panel" x2="1" y2="1"><stop stop-color="{t['bg']}"/><stop offset="1" stop-color="{t['end']}"/></linearGradient>
  <linearGradient id="signal"><stop stop-color="{t['a']}"/><stop offset=".55" stop-color="{t['b']}"/><stop offset="1" stop-color="{t['c']}"/></linearGradient>
  <pattern id="mesh" width="16" height="16" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".65" fill="{t['b']}" opacity=".29"/></pattern>
  <radialGradient id="halo"><stop stop-color="{t['a']}" stop-opacity=".20"/><stop offset="1" stop-color="{t['a']}" stop-opacity="0"/></radialGradient>
  <path id="snake-track" d="{path}"/>
  <clipPath id="card"><rect x="1" y="1" width="918" height="226" rx="19"/></clipPath>
</defs>
<style>
  text {{ font-family: ui-monospace, SFMono-Regular, Consolas, monospace; }}
  svg {{ cursor: pointer; }}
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
  <g>{gate_tetris}<rect x="810" y="21" width="70" height="22" rx="11" fill="url(#signal)"/><text x="845" y="36.5" text-anchor="middle" fill="{t['bg']}" font-weight="800" font-size="10.5" letter-spacing="1.1">TETRIS</text></g>
  <g>{gate_snake}<rect x="736" y="21" width="68" height="22" rx="11" fill="url(#signal)"/><text x="770" y="36.5" text-anchor="middle" fill="{t['bg']}" font-weight="800" font-size="10.5" letter-spacing="1.1">SNAKE</text></g>''')
    if arcade:
        output.append('  <g id="scene-tetris">' + gate_tetris + "\n    " + "\n    ".join(tetris_body) + "\n  </g>")
    output.append('  <g id="scene-snake">' + (gate_snake if arcade else '') + "\n    " + "\n    ".join(snake) + "\n  </g>")
    output.append(f'</g><rect x=".75" y=".75" width="918.5" height="226.5" rx="19" fill="none" stroke="{t["border"]}" stroke-width="1.5"/>{script}</svg>')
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
