"""ニュース（ジャンル別）＋マイフィードを1枚にまとめたダッシュボードページを作る → site/index.html

- 上部にジャンルごとの件数ボタン（タップでその場所へ移動）
- ニュースは見出し＋媒体名＋時刻だけのコンパクトな一覧（ジャンルごとに新しい順、上限あり）
- マイフィードは、指定したアカウントの新着だけ。YouTubeはサムネイルをタップするとページ内で再生
- おすすめ欄・無限スクロールなし。最後は「今日はここまで」で終わる
"""

from __future__ import annotations

import html
import re
from datetime import datetime, timedelta, timezone
from itertools import groupby
from pathlib import Path

from digest.headlines import group_by_genre

JST = timezone(timedelta(hours=9))
_YT_ID = re.compile(r"(?:v=|youtu\.be/|/shorts/)([\w-]{11})")
_TAG = re.compile(r"<[^>]+>")
EPOCH = datetime.min.replace(tzinfo=timezone.utc)
WEEKDAYS = "月火水木金土日"

CSS = """
:root{color-scheme:light dark;--bg:#f6f6f2;--fg:#1d1d1b;--sub:#6b6b66;--card:#fff;--line:#e6e4dd;--accent:#2f6f5e;--chip:#e9efe9}
@media (prefers-color-scheme:dark){:root{--bg:#141412;--fg:#ecebe6;--sub:#9a9993;--card:#1e1e1b;--line:#2e2d2a;--accent:#7cc4ad;--chip:#23302b}}
*{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:64px}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.6 -apple-system,BlinkMacSystemFont,"Hiragino Sans","Noto Sans JP",sans-serif}
main{max-width:720px;margin:0 auto;padding:20px 14px 64px}
header h1{font-size:21px;margin:0}header p{color:var(--sub);margin:2px 0 14px;font-size:13px}
nav{position:sticky;top:0;z-index:5;background:var(--bg);display:flex;gap:8px;overflow-x:auto;padding:8px 0 10px;border-bottom:1px solid var(--line)}
nav a{flex:none;text-decoration:none;color:var(--fg);background:var(--chip);border-radius:999px;padding:6px 12px;font-size:14px;font-weight:600}
nav a b{color:var(--accent);margin-left:4px}
section{margin-top:22px}
h2{font-size:17px;margin:0 0 8px;display:flex;align-items:baseline;gap:8px}h2 small{color:var(--sub);font-weight:400;font-size:13px}
h3{font-size:14px;color:var(--accent);margin:18px 0 6px}
.list{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}
.row{display:block;padding:10px 14px;border-top:1px solid var(--line);color:inherit;text-decoration:none}
.row:first-child{border-top:0}.row:active{background:var(--chip)}
.t{font-weight:600;line-height:1.45}.m{color:var(--sub);font-size:12px;margin-top:2px}
.more{color:var(--sub);font-size:12px;margin:6px 2px 0}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin:8px 0}
.card a{color:inherit;text-decoration:none}
.text{white-space:pre-wrap;word-break:break-word;margin-top:4px;font-size:14px}
.yt{position:relative;aspect-ratio:16/9;border-radius:8px;overflow:hidden;background:#000;cursor:pointer;margin-bottom:8px}
.yt img,.yt iframe{width:100%;height:100%;border:0;object-fit:cover;display:block}
.yt span{position:absolute;inset:0;display:grid;place-items:center;font-size:44px;color:#fff;text-shadow:0 2px 8px #0008}
.empty{color:var(--sub)}
footer{text-align:center;margin-top:40px;padding:28px 0;border-top:1px solid var(--line)}
footer strong{font-size:19px}footer p{color:var(--sub);font-size:13px;margin:6px 0 0}
"""

JS = """
document.querySelectorAll('.yt').forEach(el=>el.addEventListener('click',()=>{
  el.innerHTML='<iframe src="https://www.youtube-nocookie.com/embed/'+el.dataset.id+
  '?autoplay=1&rel=0&modestbranding=1" allow="autoplay; encrypted-media; picture-in-picture" allowfullscreen></iframe>';
},{once:true}));
"""


def _esc(s):
    return html.escape(s or "")


def _clean(text, n=200):
    text = html.unescape(_TAG.sub("", text or "")).strip()
    return text if len(text) <= n else text[:n] + "…"


def _when(dt, now):
    if not dt:
        return ""
    dt = dt.astimezone(JST)
    return dt.strftime("%H:%M") if dt.date() == now.date() else f"{dt.month}/{dt.day} {dt:%H:%M}"


def _newest_first(items):
    return sorted(items, key=lambda x: -(x["published"] or EPOCH).timestamp())


# ---------------- ニュース ----------------

def _news_row(it, now):
    meta = [it.get("publisher") or it["source"]]
    if it["source"] == "Hacker News" and it["text"]:
        meta.append(it["text"].split(" / ")[0])  # 「123 points」
    meta.append(_when(it["published"], now))
    return (
        f'<a class="row" href="{_esc(it["url"])}" target="_blank" rel="noopener">'
        f'<div class="t">{_esc(it["title"])}</div>'
        f'<div class="m">{_esc(" · ".join(m for m in meta if m))}</div></a>'
    )


def _news_section(idx, genre, items, per_genre, now):
    shown = _newest_first(items)[:per_genre]
    rows = "".join(_news_row(it, now) for it in shown)
    more = (
        f'<p class="more">ほか {len(items) - len(shown)} 件は省略しました（多すぎ防止）</p>'
        if len(items) > len(shown) else ""
    )
    return (
        f'<section id="g{idx}"><h2>{_esc(genre)}<small>{len(items)}件</small></h2>'
        f'<div class="list">{rows}</div>{more}</section>'
    )


# ---------------- マイフィード ----------------

def _feed_card(it, now):
    yt = _YT_ID.search(it["url"]) if "youtube" in it["source"].lower() else None
    if yt:
        vid = yt.group(1)
        media = (
            f'<div class="yt" data-id="{vid}"><img loading="lazy" alt="" '
            f'src="https://i.ytimg.com/vi/{vid}/hqdefault.jpg"><span>▶</span></div>'
        )
        body = f'<div class="t">{_esc(it["title"])}</div>'
    else:
        media = ""
        body = (
            f'<a href="{_esc(it["url"])}" target="_blank" rel="noopener">'
            f'<div class="t">{_esc(it["title"])}</div>'
            f'<div class="text">{_esc(_clean(it["text"]))}</div></a>'
        )
    return f'<div class="card">{media}{body}<div class="m">{_when(it["published"], now)}</div></div>'


def _feed_section(items, days, now):
    items = sorted(items, key=lambda x: (x["source"], -(x["published"] or EPOCH).timestamp()))
    parts = []
    for source, group in groupby(items, key=lambda x: x["source"]):
        parts.append(f"<h3>{_esc(source)}</h3>" + "".join(_feed_card(it, now) for it in group))
    content = "".join(parts) or '<p class="empty">新着はありません。</p>'
    return (
        f'<section id="feed"><h2>マイフィード<small>直近{days}日・{len(items)}件</small></h2>'
        f"{content}</section>"
    )


# ---------------- ページ全体 ----------------

def render(news, feed, config):
    now = datetime.now(JST)
    page_cfg = config.get("page") or {}
    feed_cfg = config.get("my_feed") or {}
    title = page_cfg.get("title", "デイリーダイジェスト")
    per_genre = page_cfg.get("items_per_genre", 15)
    days = feed_cfg.get("days", 3)

    groups = group_by_genre(news, config.get("genres"))
    chips, sections = [], []
    for i, (genre, items) in enumerate(groups):
        chips.append(f'<a href="#g{i}">{_esc(genre)}<b>{len(items)}</b></a>')
        sections.append(_news_section(i, genre, items, per_genre, now))
    if feed_cfg.get("enabled"):
        chips.append(f'<a href="#feed">マイフィード<b>{len(feed)}</b></a>')
        sections.append(_feed_section(feed, days, now))
    content = "".join(sections) or '<p class="empty">今日は新しい情報がありませんでした。</p>'

    return f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>{_esc(title)}</title><style>{CSS}</style></head>
<body><main>
<header><h1>{_esc(title)}</h1><p>{now.month}/{now.day}（{WEEKDAYS[now.weekday()]}）{now:%H:%M} 更新・ニュース {len(news)}件</p></header>
<nav>{"".join(chips)}</nav>
{content}
<footer><strong>今日はここまで 🌿</strong><p>おすすめも続きもありません。おつかれさまでした。</p></footer>
</main><script>{JS}</script></body></html>"""


def write(news, feed, config, out_dir="site"):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "index.html"
    path.write_text(render(news, feed, config), encoding="utf-8")
    return path
