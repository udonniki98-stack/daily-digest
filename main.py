"""デイリーダイジェスト: 収集 → 要約 → LINE送信（＋自分専用ページの生成）

使い方:
    python main.py            # 本番（LINEに送信）
    python main.py --dry-run  # LINEに送らず画面に表示するだけ（ページは site/ に生成される）
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from digest import feed_page
from digest.collectors import collect_all, collect_my_feed, issues_text
from digest.headlines import format_headlines
from digest.line import push
from digest.summarize import summarize

JST = timezone(timedelta(hours=9))


def build_my_feed(config):
    """自分専用ページを生成し、LINEに添える一言を返す。"""
    feed_cfg = config.get("my_feed") or {}
    if not feed_cfg.get("enabled"):
        return ""
    print("■ マイフィード収集中…")
    items = collect_my_feed(feed_cfg)
    days = feed_cfg.get("days", 3)
    path = feed_page.write(items, "site", feed_cfg.get("title", "マイフィード"), days)
    print(f"■ マイフィード {len(items)} 件 → {path}")
    url = os.getenv("FEED_URL") or feed_cfg.get("page_url")
    return f"\n\n📌 マイフィード（{len(items)}件）\n{url}" if url else ""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="LINEに送らず表示だけ")
    parser.add_argument("--config", default="config.yaml")
    args = parser.parse_args()
    dry_run = args.dry_run or os.getenv("DRY_RUN") == "1"

    config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    date_label = datetime.now(JST).strftime("%Y/%m/%d")

    feed_note = build_my_feed(config)

    print("■ 収集中…")
    items = collect_all(config)
    print(f"■ 合計 {len(items)} 件")
    summary_cfg = config.get("summary") or {}
    if items and summary_cfg.get("enabled", True):
        print("■ 要約中…")
        body = summarize(items, summary_cfg, date_label)
    elif items:
        print("■ 要約なしモード：見出しとURLを並べます")
        body = format_headlines(items, summary_cfg)
    else:
        body = "今日は新しい情報がありませんでした。"
    message = f"📰 デイリーダイジェスト {date_label}\n\n{body}{feed_note}{issues_text()}"

    if dry_run:
        print("\n" + "=" * 40 + "\n" + message + "\n" + "=" * 40)
    else:
        push(message)
        print("■ LINEに送信しました")
    return 0


if __name__ == "__main__":
    sys.exit(main())
