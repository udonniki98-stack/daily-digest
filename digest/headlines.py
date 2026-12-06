"""要約なしモード：集めた記事を「見出し＋URL」の一覧にする（Claude API を使わないので無料）。

ソースごとに上から headlines_per_source 件だけ並べる。
Googleニュースは記事URLが非常に長いので、記事ごとのURLは出さず、検索結果ページへのリンクを1本だけ付ける。
LINEは吹き出し5つ（1つ約4800字）までなので、max_chars を超えそうなソースは丸ごと省き、末尾にその旨を書く。
"""

from __future__ import annotations

TITLE_CHARS = 80  # SNS投稿など、本文を見出し代わりにするときの長さ


def _headline(it):
    title = it["title"]
    # Bluesky・Instagram はタイトルが「@名前（♥数）」なので、本文の頭を添える
    if title.startswith("@") and it["text"]:
        body = it["text"].replace("\n", " ")
        if len(body) > TITLE_CHARS:
            body = body[:TITLE_CHARS] + "…"
        title = f"{title} {body}"
    return title


def format_headlines(items, cfg):
    per_source = cfg.get("headlines_per_source", 5)
    max_chars = cfg.get("headlines_max_chars", 12000)

    groups: dict[str, list] = {}
    for it in items:  # 収集した順（各ソースの並び順）を保つ
        groups.setdefault(it["source"], []).append(it)

    blocks, skipped, total = [], [], 0
    for source, group in groups.items():
        # source_url があるソース（Googleニュース）は、記事ごとのURLを省き一覧へのリンクを1本だけ付ける
        source_url = group[0].get("source_url")
        lines = [f"【{source}】"]
        for it in group[:per_source]:
            lines.append(f"・{_headline(it)}")
            if it["url"] and not source_url:
                lines.append(f"  {it['url']}")
        if len(group) > per_source:
            lines.append(f"  （ほか {len(group) - per_source} 件）")
        if source_url:
            lines.append(f"  ▶ 一覧を開く {source_url}")
        block = "\n".join(lines)
        if total + len(block) > max_chars:
            skipped.append(source)
            continue
        blocks.append(block)
        total += len(block) + 2

    if skipped:
        blocks.append("※長くなるため省略したソース: " + "、".join(skipped))
    return "\n\n".join(blocks)
