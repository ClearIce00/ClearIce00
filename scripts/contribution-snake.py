"""Build animated contribution-snake SVGs from the public GitHub contribution calendar."""
import argparse
import random
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
import sys


USERNAME = "ClearIce00"
GAME_DURATION = 34          # seconds per loop
CARD_W, CARD_H = 920, 228

GRID_PITCH = 16
GRID_TOP = 67
BLOCK = 11                  # size of a grid cell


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
                 apple="#ff5d7a", leaf="#7ef2a8"),
    "light": dict(bg="#f8faff", end="#ede9ff", border="#b9acef", text="#24224b", dim="#575888",
                  grid=["#dbe2f5", "#a8cfed", "#76aedb", "#8b74df", "#6242bb"],
                  a="#007b78", b="#7145df", c="#b1269d", eye="#ffffff",
                  apple="#e03358", leaf="#1f9d4c")
}


def _kt(f):
    return f"{f:.5f}".rstrip("0").rstrip(".") or "0"


def render(days, theme):
    t = THEMES[theme]
    first, last = min(days), max(days)
    sunday = first - timedelta(days=(first.weekday() + 1) % 7)
    cols = (last - sunday).days // 7 + 1
    width, height = CARD_W, CARD_H
    pitch, top = GRID_PITCH, GRID_TOP
    left = (width - (cols - 1) * pitch) / 2
    xy = lambda cell: (left + pitch * cell[0], top + pitch * cell[1])
    route = [(x, y) for y in range(7) for x in (range(cols) if y % 2 == 0 else range(cols - 1, -1, -1))]
    order = {p: i for i, p in enumerate(route)}
    path = "M" + " L".join(f"{x:g},{y:g}" for x, y in map(xy, route))
    duration = GAME_DURATION
    active = sum(level > 0 for level in days.values())

    n_track = len(route)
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
    snake.append(f'<text x="210" y="37" fill="{t["dim"]}" font-size="11" letter-spacing="1.4">/ CONTRIBUTION SNAKE</text>')
    for x, y in route:
        px, py = xy((x, y))
        day = sunday + timedelta(days=x * 7 + y)
        if day not in days:
            continue
        level = days[day]
        box = f'<rect x="{px-5.5:g}" y="{py-5.5:g}" width="{BLOCK}" height="{BLOCK}" rx="2.6" fill="{t["grid"][level]}"'
        if level:
            p = order[(x, y)] / (n_track - 1)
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
        px, py = xy(route[k])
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

    desc = (f'A looping arcade snake on @{USERNAME}’s public GitHub contribution calendar; it eats apples on random cells '
            f'and grows longer. {active} active days in this snapshot.')

    output = [f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
<title id="title">Neon Trace: contribution snake</title>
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
    output.append('  <g id="scene-snake">\n    ' + "\n    ".join(snake) + "\n  </g>")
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
        (opts.output / f"neon-trace-{theme}.svg").write_text(render(cal.days, theme), encoding="utf-8")
    print(f"Rendered {len(cal.days)} days, {sum(v > 0 for v in cal.days.values())} active, {min(cal.days)} through {max(cal.days)}.")


if __name__ == "__main__":
    main()
