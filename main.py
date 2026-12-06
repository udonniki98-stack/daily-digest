"""デイリーダイジェスト: 収集 → ページ生成（ニュース＋マイフィード）→ LINE送信

LINEには「ジャンルごとの見出し数件＋ページへのリンク1本」だけを送り、全部はページで見る。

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
from digest.headlines import format_line
from digest.line import push
from digest.summarize import summarize

JST = timezone(timedelta(hours=9))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="LINEに送らず表示だけ")
    parser.add_argument("--config", default="config.yaml")
    args = parser.parse_args()
    dry_run = args.dry_run or os.getenv("DRY_RUN") == "1"

    config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    now = datetime.now(JST)
    feed_cfg = config.get("my_feed") or {}
    summary_cfg = config.get("summary") or {}
    page_url = os.getenv("FEED_URL") or (config.get("page") or {}).get("url") or feed_cfg.get("page_url")

    feed = []
    if feed_cfg.get("enabled"):
        print("■ マイフィード収集中…")
        feed = collect_my_feed(feed_cfg)
        print(f"■ マイフィード {len(feed)} 件")

    print("■ ニュース収集中…")
    news = collect_all(config)
    print(f"■ ニュース {len(news)} 件")

    path = feed_page.write(news, feed, config)
    print(f"■ ページを生成 → {path}")

    if news and summary_cfg.get("enabled", True):
        print("■ 要約中…")
        body = summarize(news, summary_cfg, now.strftime("%Y/%m/%d"))
    elif news:
        body = format_line(news, summary_cfg, config.get("genres"), page_url)
    else:
        body = "今日は新しいニュースがありませんでした。"

    link = ""
    if page_url:
        counts = f"ニュース{len(news)}件" + (f"・マイフィード{len(feed)}件" if feed_cfg.get("enabled") else "")
        link = f"\n\n▶ 全部見る（{counts}）\n{page_url}"

    message = f"📰 デイリーダイジェスト {now:%m/%d}\n\n{body}{link}{issues_text()}"

    if dry_run:
        print("\n" + "=" * 40 + "\n" + message + "\n" + "=" * 40)
    else:
        push(message)
        print("■ LINEに送信しました")
    return 0


if __name__ == "__main__":
    sys.exit(main())
