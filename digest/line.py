"""LINE Messaging API で自分宛てにプッシュ送信する。

1回のリクエストで吹き出し5つまで送れて、通数は「1通」としてカウントされる。
テキスト1吹き出しは5000文字まで。
"""

from __future__ import annotations

import os

import requests

PUSH_URL = "https://api.line.me/v2/bot/message/push"
MAX_BUBBLES = 5
MAX_CHARS = 4800  # 上限5000文字に少し余裕をもたせる


def split_text(text, size=MAX_CHARS):
    """段落の切れ目で分割する。"""
    chunks, current = [], ""
    for para in text.split("\n\n"):
        candidate = f"{current}\n\n{para}" if current else para
        if len(candidate) <= size:
            current = candidate
            continue
        if current:
            chunks.append(current)
        while len(para) > size:  # 1段落が長すぎる場合は強制分割
            chunks.append(para[:size])
            para = para[size:]
        current = para
    if current:
        chunks.append(current)
    return chunks


def push(text):
    token = os.environ["LINE_CHANNEL_ACCESS_TOKEN"]
    user_id = os.environ["LINE_USER_ID"]
    chunks = split_text(text)
    if len(chunks) > MAX_BUBBLES:
        chunks = chunks[:MAX_BUBBLES]
        chunks[-1] = chunks[-1][: MAX_CHARS - 20] + "\n…（長いため省略）"

    r = requests.post(
        PUSH_URL,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json={"to": user_id, "messages": [{"type": "text", "text": c} for c in chunks]},
        timeout=30,
    )
    if r.status_code >= 400:
        raise RuntimeError(f"LINE送信に失敗: {r.status_code} {r.text}")
