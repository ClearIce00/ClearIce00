"""从本机 Qoder CN 和 Codex 个人资料生成深浅两套 Token 用量图。"""
import argparse
import json
import os
import re
import shutil
import subprocess
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Timer

from neon import BEIJING, THEMES
from token_chart import render


def token_count(value):
    if type(value) is not int or value < 0:
        raise ValueError("用量缺失或无效")
    return value


def daily_counts(rows, date_key):
    counts = {}
    for row in rows:
        day = date.fromisoformat(row[date_key])
        if day in counts:
            raise ValueError("每日用量有重复日期")
        counts[day] = token_count(row["tokens"])
    return counts


def qoder_usage():
    root = Path.home() / ".qoder-cn/plugins/cache/qoder-marketplace/qoder-tokens-statis"
    versions = [p for p in root.glob("*/app/core/cli.mjs") if p.parents[2].name.replace(".", "").isdigit()]
    if not versions:
        raise ValueError("找不到 Qoder Tokens 统计插件")
    cli = max(versions, key=lambda p: tuple(map(int, p.parents[2].name.split("."))))

    def query(*args):
        result = subprocess.run(
            ["node", str(cli), *args, "--json"], env={**os.environ, "TZ": "Asia/Shanghai"},
            check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60,
        )
        data = json.loads(result.stdout)
        if data.get("error"):
            raise ValueError("Qoder 本地索引不可用")
        return data

    query("refresh")
    summary = query("summary", "--range", "all")
    total = token_count(summary["tokensIn"]) + token_count(summary["tokensOut"])
    days = daily_counts(query("days", "--range", "30d")["days"], "date")
    return total, days


def codex_usage():
    # 优先用桌面版随附的程序，避免命中较旧的 npm 命令。
    exe = shutil.which("codex.exe")
    if not exe and os.name == "nt":
        root = Path(os.environ["LOCALAPPDATA"]) / "OpenAI/Codex/bin"
        exe = max(root.glob("*/codex.exe"), key=lambda p: p.stat().st_mtime, default=None)
    exe = exe or shutil.which("codex")
    if not exe:
        raise ValueError("找不到 Codex 命令")

    with subprocess.Popen(
        [exe, "app-server", "--listen", "stdio://"], stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
    ) as server:
        # 保持标准输入打开，直到收到响应。服务器可能在响应前发送通知。
        timeout = Timer(30, server.kill)
        timeout.start()
        try:
            def send(method, **args):
                print(json.dumps({"method": method, **args}), file=server.stdin, flush=True)

            def receive(request_id):
                for line in server.stdout:
                    message = json.loads(line)
                    if message.get("id") == request_id:
                        if "error" in message:
                            raise ValueError(f"Codex 用量查询失败，错误码 {message['error']['code']}")
                        return message["result"]
                raise ValueError("Codex 未返回用量，请检查登录状态和客户端版本")

            send("initialize", id=0, params={"clientInfo": {"name": "token_stats", "version": "1.0"}})
            receive(0)
            send("initialized", params={})
            send("account/usage/read", id=1)
            account = receive(1)
        finally:
            timeout.cancel()
            server.stdin.close()
            try:
                server.wait(timeout=2)
            except subprocess.TimeoutExpired:
                server.kill()

    total = token_count(account["summary"]["lifetimeTokens"])
    days = daily_counts(account.get("dailyUsageBuckets") or [], "startDate")
    return total, days


def write_images(output, qoder, codex, now):
    # 日期和用量相同时保留原更新时间，避免定时检查产生空更新。
    def unchanged(path, image):
        if not path.is_file():
            return False
        previous = path.read_text(encoding="utf-8")
        return re.sub(r'(?<=id="updated">)\d\d:\d\d', "{time}", previous) == image

    images = {output / f"token-stats-{theme}.svg": render(qoder, codex, now.date(), theme)
              for theme in THEMES}
    if all(unchanged(path, image) for path, image in images.items()):
        return False
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as temp:
        for path, image in images.items():
            (Path(temp) / path.name).write_text(image.replace("{time}", now.strftime("%H:%M")), encoding="utf-8")
        for path in images:
            (Path(temp) / path.name).replace(path)
    return True


def publish(remote, qoder, codex, now):
    # 在独立临时仓库更新图表，主分支和当前工作区都不参与提交。
    ref = "refs/heads/token-stats"
    with TemporaryDirectory() as temp:
        def git(*args):
            result = subprocess.run(
                ["git", *args], cwd=temp, timeout=60, check=True, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
            )
            return result.stdout

        git("init", "--quiet")
        git("remote", "add", "origin", remote)
        if git("ls-remote", "--heads", "origin", ref):
            git("fetch", "--quiet", "--depth=1", "origin", ref)
            git("checkout", "--quiet", "--detach", "FETCH_HEAD")
        if not write_images(Path(temp) / "assets", qoder, codex, now):
            return False
        git("add", "--", "assets/token-stats-dark.svg", "assets/token-stats-light.svg")
        git("-c", "user.name=ClearIce00", "-c", "user.email=62102220+ClearIce00@users.noreply.github.com",
            "commit", "-m", "更新 Token 用量图")
        git("push", "origin", f"HEAD:{ref}")
        return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--output", type=Path, default=Path("assets"), help="图表保存目录")
    target.add_argument("--publish", action="store_true", help="仅将两张图推送到 origin 的 token-stats 分支")
    args = parser.parse_args()
    try:
        qoder = qoder_usage()
        codex = codex_usage()
        now = datetime.now(BEIJING)
        if args.publish:
            repo = Path(__file__).resolve().parents[1]
            remote = subprocess.check_output(["git", "remote", "get-url", "origin"], cwd=repo, text=True).strip()
            updated = publish(remote, qoder, codex, now)
        else:
            updated = write_images(args.output, qoder, codex, now)
    except subprocess.CalledProcessError as error:
        parser.exit(1, f"生成失败：{error.cmd[0]} 命令退出码 {error.returncode}\n")
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"生成失败：{error}\n")
    print("已更新双主题图表" if updated else "用量无变化")


if __name__ == "__main__":
    main()
