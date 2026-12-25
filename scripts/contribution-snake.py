"""从公开仓库的 Git 提交记录生成贪吃蛇动画。"""
import argparse
import json
import os
import random
from datetime import datetime, timedelta, timezone
from itertools import count
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


USERNAME = "ClearIce00"
BEIJING = timezone(timedelta(hours=8))
GAME_DURATION = 34          # 每轮秒数
CARD_W, CARD_H = 920, 228

GRID_PITCH = 16
GRID_TOP = 67
BLOCK = 11                  # 单元格边长


def github_items(path):
    headers = {"User-Agent": "GitHub profile contribution visualization"}
    if token := os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    for page in count(1):
        url = f"https://api.github.com/{path}?per_page=100&page={page}"
        with urlopen(Request(url, headers=headers), timeout=35) as response:
            items = json.load(response)
            if not isinstance(items, list):
                raise ValueError(f"GitHub 返回了异常数据：{path}")
            yield from items
            if 'rel="next"' not in response.headers.get("Link", ""):
                return


def commit_counts(today):
    days = {today - timedelta(days=i): 0 for i in range(365)}
    seen = set()
    repos = list(github_items(f"users/{USERNAME}/repos"))
    if not repos:
        raise ValueError("未获取到公开仓库，停止更新")
    for repo in repos:
        if repo["fork"] or repo["private"]:
            continue
        try:
            for item in github_items(f'repos/{repo["full_name"]}/commits'):
                author = item["author"] or {}
                if author.get("type") == "Bot" or item["sha"] in seen:
                    continue
                stamp = item["commit"]["author"]["date"]
                day = datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(BEIJING).date()
                if day in days:
                    days[day] += 1
                    seen.add(item["sha"])
        except HTTPError as error:
            # GitHub 对空仓库返回 409。
            if error.code != 409:
                raise
    return days


THEMES = {
    "dark": dict(bg="#070e20", end="#151435", border="#4e4087", text="#ecf6ff", dim="#a0abd2",
                 grid=["#202943", "#27496c", "#386c95", "#8472ed", "#a991ff"],
                 ink=["", "#fff", "#fff", "#101433", "#101433"],
                 a="#59f8d9", b="#b693ff", c="#ed8eff", eye="#081321",
                 apple="#ff5d7a", leaf="#7ef2a8"),
    "light": dict(bg="#f8faff", end="#ede9ff", border="#b9acef", text="#24224b", dim="#575888",
                  grid=["#dbe2f5", "#a8cfed", "#76aedb", "#8b74df", "#6242bb"],
                  ink=["", "#101433", "#101433", "#fff", "#fff"],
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
    active = sum(count > 0 for count in days.values())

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
        count = days[day]
        level = min(count, 4)
        fade = recolor = ""
        label = ""
        if count:
            size = min(9, 17 / len(str(count)))
            ink = t["ink"][level]
            p = order[(x, y)] / (n_track - 1)
            before = max(0, p - .001)
            after = min(.999, p + .006)
            if before < after:
                timing = f'dur="{duration}s" repeatCount="indefinite" keyTimes="0;{before:.5f};{after:.5f};1"'
                fade = f'<animate attributeName="opacity" {timing} values="1;1;.12;.12"/>'
                recolor = f'<animate attributeName="fill" {timing} values="{ink};{ink};{t["text"]};{t["text"]}"/>'
            label = f'<text x="{px:g}" y="{py+size*.35:g}" style="--ink:{ink}" fill="{ink}" font-size="{size:g}" font-weight="bold" text-anchor="middle">{count}{recolor}</text>'
        box = f'<rect x="{px-5.5:g}" y="{py-5.5:g}" width="{BLOCK}" height="{BLOCK}" rx="2.6" fill="{t["grid"][level]}">{fade}</rect>'
        snake.append(f'<g class="cell"><title>{day} · {count} 次提交</title>{box}{label}</g>')
    snake.append(f'<rect x="28" y="194" width="864" height="3" rx="1.5" fill="{t["grid"][0]}"/><rect class="motion" x="28" y="194" height="3" rx="1.5" fill="url(#signal)"><animate attributeName="width" from="0" to="864" dur="{duration}s" repeatCount="indefinite"/></rect>')
    snake.append(f'<text x="28" y="213" fill="{t["dim"]}" font-size="10" letter-spacing="1.2">{first} - {last} · UTC+8</text><text x="892" y="213" text-anchor="end" fill="{t["dim"]}" font-size="10" letter-spacing="1.1">{sum(days.values())} COMMITS · {active} ACTIVE DAYS · TODAY {days[last]}</text>')
    for k, eaten in zip(apple_idx, apple_times):
        px, py = xy(route[k])
        snake.append(f'<g class="motion" transform="translate({px:g},{py:g})"><animate attributeName="opacity" dur="{duration}s" repeatCount="indefinite" calcMode="discrete" keyTimes="0;{_kt(eaten)};1" values="1;0;0"/><circle r="7.4" fill="{t["apple"]}" opacity=".22"/><path d="M0-1.8C-1.5-4.1-5.2-3.6-5.2 0-5.2 2.9-2.7 5.2 0 5.2 2.7 5.2 5.2 2.9 5.2 0 5.2-3.6 1.5-4.1 0-1.8Z" fill="{t["apple"]}"/><path d="M.6-2.2C1.1-4.6 3.2-5.5 4.7-5.1 4.6-2.8 2.7-1.4.6-2.2Z" fill="{t["leaf"]}"/><path d="M0-1.9C0-3 .3-3.8.9-4.5" fill="none" stroke="{t["leaf"]}" stroke-width="1.1" stroke-linecap="round"/><circle cx="-1.8" cy="-.2" r="1" fill="#fff" opacity=".55"/></g>')
    # 从尾到头绘制，吃到苹果后显示新增的尾部。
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

    desc = f'@{USERNAME} · {first} 至 {last} 共 {sum(days.values())} 次提交，活跃 {active} 天，今天 {days[last]} 次。'

    output = [f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
<title id="title">Neon Trace · 每日 Git 提交次数</title>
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
  @media (prefers-reduced-motion: reduce) {{
    .motion {{display:none}}
    .cell rect {{opacity:1 !important}}
    .cell text {{fill:var(--ink) !important}}
  }}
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
    args.add_argument("--output", type=Path, default=Path("assets"))
    opts = args.parse_args()
    days = commit_counts(datetime.now(BEIJING).date())
    opts.output.mkdir(parents=True, exist_ok=True)
    for theme in THEMES:
        (opts.output / f"neon-trace-{theme}.svg").write_text(render(days, theme), encoding="utf-8")
    print(f"{min(days)} 至 {max(days)} 共 {sum(days.values())} 次提交，今日 {days[max(days)]} 次。")


if __name__ == "__main__":
    main()
