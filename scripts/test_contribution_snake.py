"""运行 python scripts/test_contribution_snake.py 检查每日计数和两种主题。"""
from datetime import date
from pathlib import Path
from runpy import run_path
from xml.etree import ElementTree


def check():
    script = run_path(str(Path(__file__).with_name("contribution-snake.py")))
    repos = [dict(full_name=name, private=False, fork=False) for name in ("a", "b")]
    commits = [
        {"sha": str(i), "author": None, "commit": {"author": {"date": stamp}}}
        for i, stamp in enumerate(["2026-12-24T15:59:59Z"] + ["2026-12-24T16:00:00Z"] * 12)
    ]
    commits.append(dict(commits[0], sha="bot", author={"type": "Bot"}))
    counts = script["commit_counts"]
    counts.__globals__["github_items"] = lambda path: repos if path.startswith("users/") else commits
    today = date(2026, 12, 25)
    days = counts(today)
    assert len(days) == 365 and sum(days.values()) == 13 and days[today] == 12
    for theme in script["THEMES"]:
        root = ElementTree.fromstring(script["render"](days, theme))
        cells = root.findall('.//{*}g[@class="cell"]')
        assert len(cells) == 365
        labels = {cell.find("{*}title").text: cell.findtext("{*}text") for cell in cells}
        assert labels["2026-12-24 · 1 次提交"] == "1"
        assert labels["2026-12-25 · 12 次提交"] == "12"


if __name__ == "__main__":
    check()
