#!/usr/bin/env python3
"""
同步脚本：从云端机器人下载最新灵感数据到本地网页应用

用法：
  python3 sync.py                     # 使用 .env 中的 BOT_URL
  BOT_URL=https://xxx.railway.app python3 sync.py

需要先在 .env 中设置 BOT_URL，或通过环境变量传入。
"""
import json
import os
import sys
import urllib.request
import urllib.error
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BOT_URL = os.getenv("BOT_URL", "").rstrip("/")
LOCAL_FILE = Path(__file__).parent.parent / "data" / "inspirations.json"


def sync():
    if not BOT_URL:
        print("❌ 请在 .env 中设置 BOT_URL，例如：\n   BOT_URL=https://your-bot.railway.app")
        sys.exit(1)

    url = f"{BOT_URL}/data/inspirations.json"
    print(f"📥 从 {url} 获取最新数据…")

    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            data = json.loads(resp.read().decode())
    except urllib.error.URLError as e:
        print(f"❌ 请求失败：{e}\n   请检查 BOT_URL 是否正确，以及机器人是否正在运行。")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"❌ 数据格式错误：{e}")
        sys.exit(1)

    # 备份原文件
    if LOCAL_FILE.exists():
        backup = LOCAL_FILE.with_suffix(".json.bak")
        LOCAL_FILE.rename(backup)
        print(f"📦 原文件已备份到 {backup.name}")

    LOCAL_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCAL_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"✅ 已同步 {len(data)} 条灵感到 {LOCAL_FILE}")
    print("   刷新浏览器即可查看最新内容。")


if __name__ == "__main__":
    sync()
