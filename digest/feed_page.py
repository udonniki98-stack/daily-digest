"""自分が選んだアカウントの新着だけを並べた1枚のHTMLページを作る。

- おすすめ欄・無限スクロールなし。最後まで行ったら「今日はここまで」で終わる
- YouTubeはサムネイルをタップするとページ内で再生（youtube-nocookie の埋め込み、rel=0）
  → 再生後に出る関連動画は同じチャンネルのものに限られる
"""

from __future__ import annotations

import html
import re
from datetime import datetime, timedelta, timezone
from itertools import groupby
from pathlib import Path

JST = timezone(timedelta(hours=9))
_YT_ID = re.compile(r"(?:v=|youtu\.be/|/shorts/)([\w-]{11})")
_TAG = re.compile(r"<[^>]+>")

CSS = """
:root{color-scheme:light dark;--bg:#fafaf7;--fg:#1d1d1b;--sub:#6b6b66;--card:#fff;--line:#e6e4dd;--accent:#2f6f5e}
@media (prefers-color-scheme:dark){:root{--bg:#161614;--fg:#ecebe6;--sub:#9a9993;--card:#1f1f1c;--line:#2e2d2a;--accent:#7cc4ad}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:16px/1.7 -apple-system,BlinkMacSystemFont,"Hiragino Sans","Noto Sans JP",sans-serif}
main{max-width:640px;margin:0 auto;padding:24px 16px 64px}
header h1{font-size:22px;margin:0}header p{color:var(--sub);margin:4px 0 24px;font-size:14px}
h2{font-size:15px;color:var(--accent);margin:32px 0 8px;padding-bottom:4px;border-bottom:1px solid var(--line)}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin:10px 0}
.card a{color:inherit;text-decoration:none}.title{font-weight:600}
.text{white-space:pre-wrap;word-break:break-word;margin-top:4px}
.meta{color:var(--sub);font-size:13px;margin-top:6px}
.yt{position:relative;aspect-ratio:16/9;border-radius:8px;overflow:hidden;background:#000;cursor:pointer;margin-bottom:8px}
.yt img,.yt iframe{width:100%;height:100%;border:0;object-fit:cover;display:block}
.yt span{position:absolute;inset:0;display:grid;place-items:center;font-size:44px;color:#fff;text-shadow:0 2px 8px #0008}
.empty{color:var(--sub)}
footer{text-align:center;margin-top:48px;padding:28px 0;border-top:1px solid var(--line)}
footer strong{font-size:20px}footer p{color:var(--sub);font-size:14px;margin:6px 0 0}
"""

JS = """
document.querySelectorAll('.yt').forEach(el=>el.addEventListener('click',()=>{
  el.innerHTML='<iframe src="https://www.youtube-nocookie.com/embed/'+el.dataset.id+
  '?autoplay=1&rel=0&modestbranding=1" allow="autoplay; encrypted-media; picture-in-picture" allowfullscreen></iframe>';
},{once:true}));
"""


def _esc(s):
    return html.escape(s or "")


def _clean(text, n=280):
    text = html.unescape(_TAG.sub("", text or "")).strip()
    return text if len(text) <= n else text[:n] + "…"


def _when(dt):
    return dt.astimezone(JST).strftime("%m/%d %H:%M") if dt else ""


def _card(it):
    yt = _YT_ID.search(it["url"]) if "youtube" in it["source"].lower() else None
    if yt:
        vid = yt.group(1)
        media = (
            f'<div class="yt" data-id="{vid}"><img loading="lazy" alt="" '
            f'src="https://i.ytimg.com/vi/{vid}/hqdefault.jpg"><span>▶</span></div>'
        )
        body = f'<div class="title">{_esc(it["title"])}</div>'
    else:
        media = ""
        body = (
            f'<a href="{_esc(it["url"])}" target="_blank" rel="noopener">'
            f'<div class="title">{_esc(it["title"])}</div>'
            f'<div class="text">{_esc(_clean(it["text"]))}</div></a>'
        )
    return f'<div class="card">{media}{body}<div class="meta">{_when(it["published"])}</div></div>'


def render(items, title="マイフィード", days=3):
    now = datetime.now(JST)
    epoch = datetime.min.replace(tzinfo=timezone.utc)
    items = sorted(items, key=lambda x: (x["source"], -(x["published"] or epoch).timestamp()))
    sections = []
    for source, group in groupby(items, key=lambda x: x["source"]):
        cards = "".join(_card(it) for it in group)
        sections.append(f"<h2>{_esc(source)}</h2>{cards}")
    content = "".join(sections) or '<p class="empty">新着はありません。</p>'

    return f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>{_esc(title)}</title><style>{CSS}</style></head>
<body><main>
<header><h1>{_esc(title)}</h1><p>直近{days}日・{len(items)}件・{now:%m/%d %H:%M} 更新</p></header>
{content}
<footer><strong>今日はここまで 🌿</strong><p>おすすめも続きもありません。おつかれさまでした。</p></footer>
</main><script>{JS}</script></body></html>"""


def write(items, out_dir, title, days):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(render(items, title, days), encoding="utf-8")
    return out / "index.html"
