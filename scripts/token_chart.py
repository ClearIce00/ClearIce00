"""绘制两种来源的累计用量、当日用量和近 30 天趋势。"""
from datetime import timedelta
from math import ceil

from neon import THEMES, frame


def fmt(tokens):
    if tokens is None:
        return "待同步"
    if tokens >= 100_000_000:
        return f"{tokens / 100_000_000:.2f} 亿"
    if tokens >= 10_000:
        return f"{tokens / 10_000:.1f} 万"
    return f"{tokens:,}"


def metric(x, label, qoder, codex, t):
    total = qoder + (codex or 0)
    value, _, unit = fmt(total).partition(" ")
    return f'''  <g transform="translate({x},0)">
    <text y="72" fill="{t['dim']}" font-size="14">{label}</text>
    <text y="109" font-size="36" font-weight="bold" fill="{t['text']}">{value}<tspan dx="6" font-size="22">{unit}</tspan></text>
    <circle cy="127" r="4" fill="{t['a']}"/>
    <text x="11" y="132" font-size="13" fill="{t['text']}">Qoder {fmt(qoder)}</text>
    <circle cx="139" cy="127" r="4" fill="{t['b']}"/>
    <text x="150" y="132" font-size="13" fill="{t['text']}">Codex {fmt(codex)}</text>
  </g>'''


def trend(today, qoder, codex, t):
    days = [today - timedelta(days=i) for i in range(29, -1, -1)]
    totals = [qoder.get(day, 0) + codex.get(day, 0) for day in days]
    maximum = max(totals)
    peak = days[totals.index(maximum)]
    unit = 10 ** max(0, len(str(maximum)) - 1)
    scale = max(2, ceil(maximum / unit) * unit)
    line = f'峰值 {peak:%m/%d} · {fmt(maximum)}' if maximum else "近 30 天暂无用量"
    chart = [f'''  <g id="trend" font-size="12" fill="{t['dim']}">
    <text x="42" y="155" font-size="13">近 30 天</text>
    <text x="608" y="155" text-anchor="end">{line}</text>''']
    for y, value in [(168, scale), (197, scale // 2), (226, 0)]:
        chart.append(f'    <path d="M99 {y}H609" stroke="{t["border"]}" opacity=".55"/>')
        tick = fmt(value).replace(".00 ", " ").replace(".0 ", " ")
        chart.append(f'    <text x="88" y="{y + 4}" text-anchor="end">{tick}</text>')
    for i, day in enumerate(days):
        x = 108 + i * 17
        y = 226
        q, c = qoder.get(day, 0), codex.get(day)
        codex_label = f"{c:,}" if c is not None else "待同步" if day == today else "—"
        chart.append(f'    <g class="day"><title>{day} · Qoder {q:,} · Codex {codex_label}</title>')
        for value, color in [(q, "qoder"), (c, "codex")]:
            if value:
                height = max(1, 58 * value / scale)
                y -= height
                chart.append(f'      <rect x="{x - 5}" y="{y:.2f}" width="10" height="{height:.2f}" fill="url(#{color})"/>')
        if day == today and totals[i]:
            chart.append(f'''      <circle cx="{x}" cy="{y:.2f}" r="3.5" fill="{t['text']}"/>
      <circle class="motion" cx="{x}" cy="{y:.2f}" r="7" fill="none" stroke="{t['a']}">
        <animate attributeName="r" values="4;10" dur="2s" repeatCount="indefinite"/>
        <animate attributeName="opacity" values=".9;0" dur="2s" repeatCount="indefinite"/>
      </circle>''')
        if i in (0, 5, 10, 15, 20, 25, 29):
            chart.append(f'      <text x="{x}" y="243" text-anchor="middle">{day:%m/%d}</text>')
        chart.append("    </g>")
    return "\n".join(chart) + "\n  </g>"


def share(qoder, codex, t):
    total = qoder + codex
    percent = 100 * codex / total if total else 0
    codex_label = f"{percent:.2f}%" if total else "—"
    qoder_label = f"{100 - percent:.2f}%" if total else "—"
    return f'''  <g transform="translate(765,145)" text-anchor="middle">
    <circle r="96" fill="url(#halo)"/>
    <circle r="82" fill="none" stroke="{t['b']}" stroke-dasharray="1 6" opacity=".7"/>
    <circle r="68" fill="none" stroke="{t['border']}" stroke-width="15" opacity=".5"/>
    <circle r="68" fill="none" stroke="url(#qoder)" stroke-width="15" opacity="{int(bool(total))}"/>
    <circle r="68" fill="none" stroke="url(#codex)" stroke-width="15" pathLength="100"
            stroke-dasharray="{percent:.4f} 100" transform="rotate(-90)"/>
    <circle r="53" fill="none" stroke="{t['border']}" opacity=".65"/>
    <g class="motion">
      <animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="9s" repeatCount="indefinite"/>
      <path d="M34 -58.89A68 68 0 0 1 68 0" fill="none" stroke="{t['text']}" stroke-width="2" opacity=".35"/>
      <circle cx="68" r="10" fill="{t['a']}" opacity=".25"/>
      <circle cx="68" r="4" fill="{t['text']}"/>
    </g>
    <text y="-13" font-size="13" fill="{t['dim']}">Codex 累计占比</text>
    <text y="21" font-size="29" font-weight="bold" fill="{t['text']}">{codex_label}</text>
    <text y="95" font-size="14" fill="{t['dim']}">Qoder {qoder_label}</text>
  </g>'''


def render(qoder, codex, today, theme):
    t = THEMES[theme]
    q_total, q_days = qoder
    c_total, c_days = codex
    q_today, c_today = q_days.get(today, 0), c_days.get(today)
    label = "今日已统计" if c_today is None else "今日用量"
    desc = (f"{today} · 累计 {q_total + c_total:,} Token，Qoder {q_total:,}，Codex {c_total:,}。"
            f"{label} {q_today + (c_today or 0):,}，Qoder {q_today:,}，"
            f"Codex {c_today if c_today is not None else '待同步'}。")
    defs = f'''<linearGradient id="qoder" x2="0" y2="1"><stop stop-color="{t['a']}"/><stop offset="1" stop-color="{t['a']}" stop-opacity=".55"/></linearGradient>
  <linearGradient id="codex" x2="0" y2="1"><stop stop-color="{t['c']}"/><stop offset="1" stop-color="{t['b']}"/></linearGradient>'''
    body = f'''  <style>text {{font-family: ui-monospace, SFMono-Regular, Consolas, "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", sans-serif;}}</style>
  <text x="210" y="37" fill="{t['dim']}" font-size="11" letter-spacing="1.4">/ TOKEN USAGE</text>
  <text x="878" y="36" text-anchor="end" fill="{t['dim']}" font-size="13">更新 {today} <tspan id="updated">{{time}}</tspan> · UTC+8</text>
{metric(42, "累计用量", q_total, c_total, t)}
{metric(332, label, q_today, c_today, t)}
{trend(today, q_days, c_days, t)}
{share(q_total, c_total, t)}'''
    return frame(theme, 260, "Neon Trace · Token 用量", desc, body, defs=defs,
                 divider="M309 68V132 M632 66V242")
