"""要約なしモード（Claude API を使わないので無料）と、ジャンル分けの共通処理。

LINEには「ジャンルごとに数件の見出し」だけを送り、全部はページ（site/index.html）で見る。
"""

from __future__ import annotations

OTHER = "その他"
LINE_TITLE_CHARS = 40  # LINEで1行に収まりやすい長さ


def group_by_genre(items, genres):
    """[(ジャンル名, [item, ...]), ...] を config の genres の順で返す。未指定は「その他」に入れて最後に。"""
    order = list(genres or [])
    groups: dict[str, list] = {}
    for it in items:
        g = it.get("genre") or OTHER
        if g not in order:
            order.append(g)
        groups.setdefault(g, []).append(it)
    return [(g, groups[g]) for g in order if g in groups]


def pick_mixed(items, n):
    """ソースが偏らないように、各ソースの上から順に1件ずつ交互に n 件選ぶ。"""
    by_source: dict[str, list] = {}
    for it in items:
        by_source.setdefault(it["source"], []).append(it)
    picked, rnd = [], 0
    while len(picked) < n and any(len(v) > rnd for v in by_source.values()):
        for v in by_source.values():
            if len(v) > rnd and len(picked) < n:
                picked.append(v[rnd])
        rnd += 1
    return picked


def _short(title, n=LINE_TITLE_CHARS):
    title = title.replace("\n", " ")
    return title if len(title) <= n else title[:n] + "…"


def _line_title(it):
    title = it["title"]
    # Bluesky・Instagram はタイトルが「@名前（♥数）」なので、本文の頭を使う
    if title.startswith("@") and it["text"]:
        title = f"{title.split('（')[0]} {it['text']}"
    return _short(title)


def format_line(items, cfg, genres, page_url):
    """LINE用の短い本文。page_url が無いときだけ、記事ごとのURLを付ける。"""
    per_genre = cfg.get("line_items_per_genre", 3)
    blocks = []
    for genre, group in group_by_genre(items, genres):
        lines = [f"【{genre}】"]
        for it in pick_mixed(group, per_genre):
            lines.append(f"・{_line_title(it)}")
            if not page_url and it["url"] and not it.get("source_url"):
                lines.append(f"  {it['url']}")
        if len(group) > per_genre:
            lines.append(f"  ほか {len(group) - per_genre} 件")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)
