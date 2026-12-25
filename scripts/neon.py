"""主页图表共用的时区、配色和 SVG 外框。"""
from datetime import timedelta, timezone


BEIJING = timezone(timedelta(hours=8))
CARD_W = 920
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


def frame(theme, height, title, description, body, *, defs, divider, reduced_css=""):
    t = THEMES[theme]
    return f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{CARD_W}" height="{height}" viewBox="0 0 {CARD_W} {height}" role="img" aria-labelledby="title desc">
<title id="title">{title}</title>
<desc id="desc">{description}</desc>
<defs>
  <linearGradient id="panel" x2="1" y2="1"><stop stop-color="{t['bg']}"/><stop offset="1" stop-color="{t['end']}"/></linearGradient>
  <linearGradient id="signal"><stop stop-color="{t['a']}"/><stop offset=".55" stop-color="{t['b']}"/><stop offset="1" stop-color="{t['c']}"/></linearGradient>
  <pattern id="mesh" width="16" height="16" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".65" fill="{t['b']}" opacity=".29"/></pattern>
  <radialGradient id="halo"><stop stop-color="{t['a']}" stop-opacity=".20"/><stop offset="1" stop-color="{t['a']}" stop-opacity="0"/></radialGradient>
  {defs}
  <clipPath id="card"><rect x="1" y="1" width="918" height="{height - 2}" rx="19"/></clipPath>
</defs>
<style>
  text {{ font-family: ui-monospace, SFMono-Regular, Consolas, monospace; }}
  @media (prefers-reduced-motion: reduce) {{
    .motion {{display:none}}{reduced_css}
  }}
</style>
<g clip-path="url(#card)">
  <rect width="{CARD_W}" height="{height}" fill="url(#panel)"/>
  <rect width="{CARD_W}" height="{height}" fill="url(#mesh)"/>
  <ellipse cx="134" cy="20" rx="304" ry="112" fill="url(#halo)"/>
  <path d="M22 52H898 {divider}" stroke="{t['border']}" opacity=".64"/>
  <path d="M24 11H166 M754 {height - 11}H896" stroke="url(#signal)" stroke-width="2.6"/>
  <path d="M25 27l5 5-5 5-5-5z M895 27l5 5-5 5-5-5z" fill="url(#signal)"/>
  <text x="42" y="38" fill="{t['text']}" font-weight="800" font-size="22" letter-spacing="1.1">NEON TRACE</text>
{body}
</g><rect x=".75" y=".75" width="918.5" height="{height - 1.5}" rx="19" fill="none" stroke="{t['border']}" stroke-width="1.5"/></svg>
'''
