"""运行 python scripts/test_token_stats.py 离线检查图表、跨日和重复刷新。"""
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from neon import BEIJING, THEMES
from token_stats import daily_counts, write_images


def check():
    now = datetime(2026, 1, 1, 23, 55, tzinfo=BEIJING)
    today = now.date()
    yesterday = today - timedelta(days=1)
    qoder = (100_000_000, {yesterday: 50, today: 20})
    codex = (50_000_000, daily_counts([{"startDate": str(yesterday), "tokens": 50}], "startDate"))
    with TemporaryDirectory() as temp:
        output = Path(temp)
        assert write_images(output, qoder, codex, now)
        assert not write_images(output, qoder, codex, now + timedelta(minutes=1))
        for theme in THEMES:
            root = ElementTree.parse(output / f"token-stats-{theme}.svg")
            assert root.findtext("{*}desc").startswith("2026-01-01 · 累计 150,000,000 Token")
            assert root.findtext('.//{*}tspan[@id="updated"]') == "23:55"
            assert "Codex 待同步" in root.findtext("{*}desc")
            days = root.findall('.//{*}g[@class="day"]')
            assert len(days) == 30
            assert days[0].findtext("{*}title").startswith("2025-12-03")
            assert len(days[-2].findall("{*}rect")) == 2
            assert len(days[-1].findall("{*}rect")) == 1

        # 缺失与明确返回 0 的含义不同。跨日后不能沿用昨天的用量。
        codex[1][today] = 0
        assert write_images(output, qoder, codex, now)
        path = output / "token-stats-dark.svg"
        assert "今日用量 20，Qoder 20，Codex 0" in ElementTree.parse(path).findtext("{*}desc")
        codex[1][today] = 80
        assert write_images(output, qoder, codex, now)
        assert "今日用量 100" in ElementTree.parse(path).findtext("{*}desc")
        assert write_images(output, qoder, codex, now + timedelta(minutes=15))
        assert "今日已统计 0，Qoder 0，Codex 待同步" in ElementTree.parse(path).findtext("{*}desc")


if __name__ == "__main__":
    check()
