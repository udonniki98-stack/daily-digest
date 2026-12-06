"""Claude API で集めた情報を日本語のダイジェストに要約する。"""

from __future__ import annotations

import os

import requests

API_URL = "https://api.anthropic.com/v1/messages"


def _format_items(items):
    lines = []
    for i, it in enumerate(items, 1):
        lines.append(f"[{i}] ({it['source']}) {it['title']}\n{it['text']}\nURL: {it['url']}")
    return "\n\n".join(lines)


def summarize(items, cfg, date_label):
    api_key = os.environ["ANTHROPIC_API_KEY"]
    max_chars = cfg.get("max_chars", 3500)

    system = (
        "あなたは優秀なリサーチアシスタントです。ユーザーのために、"
        "その日に集まったニュースやSNS投稿から重要なものを選び、日本語で簡潔なダイジェストを作ります。"
    )
    prompt = f"""以下は {date_label} に収集した情報です。

## ユーザーの関心
{cfg.get('interests', '').strip()}

## 作成ルール
- LINEで読むのでMarkdown記法（#, **, 表）は使わない。見出しは【】、箇条書きは「・」を使う
- 関心に近い順に、テーマごとにまとめる。重複する話題は1つに統合する
- 各トピックは1〜2行の要約＋参照URLを1つ
- 関心と無関係・重要度の低いものは思い切って省く
- 最後に「今日のひとこと」として全体の傾向を1〜2行で
- 全体で{max_chars}文字以内

## 収集した情報
{_format_items(items)}
"""

    r = requests.post(
        API_URL,
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": cfg.get("model", "claude-sonnet-5-5"),
            "max_tokens": 4000,
            "system": system,
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=180,
    )
    r.raise_for_status()
    data = r.json()
    return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()
