"""各情報源からアイテムを集めるモジュール。

どのコレクターも同じ形の dict のリストを返す:
    {"source": str, "title": str, "text": str, "url": str, "published": datetime | None}
1つのソースが失敗しても全体は止めず、警告を出して空リストを返す。
"""

from __future__ import annotations

import html
import os
import re
import time
import urllib.parse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import feedparser
import requests

UA = "daily-digest-bot/1.0 (+https://github.com/)"
TIMEOUT = 20

# Instagram（Meta Graph API）
GRAPH_API_VERSION = os.getenv("GRAPH_API_VERSION", "v25.0")
# 190: トークン無効/期限切れ, 102: セッション無効, 463/467: 期限切れ（サブコードとして来ることもある）
IG_TOKEN_ERROR_CODES = {190, 102, 463, 467}


def _get(url, **kwargs):
    headers = kwargs.pop("headers", {})
    headers.setdefault("User-Agent", UA)
    r = requests.get(url, headers=headers, timeout=TIMEOUT, **kwargs)
    r.raise_for_status()
    return r


def _parse_dt(value):
    """いろいろな日時表記を datetime(UTC) に変換。失敗したら None。"""
    if not value:
        return None
    if isinstance(value, time.struct_time):
        return datetime(*value[:6], tzinfo=timezone.utc)
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        pass
    try:
        return parsedate_to_datetime(str(value))
    except (TypeError, ValueError):
        return None


_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"[ \t　\xa0]+")


def _clean(text):
    """RSSの summary などに混ざるHTMLタグを除き、文字参照を戻して空白を詰める。"""
    text = html.unescape(_TAG_RE.sub(" ", text or ""))
    return _SPACE_RE.sub(" ", text).strip()


def _item(source, title, text, url, published):
    return {
        "source": source,
        "title": _clean(title),
        "text": _clean(text)[:600],
        "url": url or "",
        "published": published,
    }


# ---------------- ニュース ----------------

def _from_feed(source_name, url, limit):
    feed = feedparser.parse(_get(url).content)
    items = []
    for e in feed.entries[:limit]:
        published = _parse_dt(e.get("published_parsed") or e.get("updated_parsed"))
        items.append(_item(source_name, e.get("title"), e.get("summary", ""), e.get("link"), published))
    return items


def collect_rss(cfg, limit):
    items = []
    for f in cfg.get("feeds") or []:
        found = _safe(f"RSS:{f['name']}", _from_feed, f["name"], f["url"], limit)
        for it in found:
            it["genre"] = f.get("genre")
        items += found
    return items


def collect_google_news(cfg, limit):
    items = []
    for entry in cfg.get("keywords") or []:
        # 文字列だけ、または {keyword: ..., genre: ...} のどちらでも書ける
        kw = entry.get("keyword") if isinstance(entry, dict) else entry
        genre = entry.get("genre") if isinstance(entry, dict) else None
        q = urllib.parse.quote(f"{kw} when:1d")
        params = f"?q={q}&hl=ja&gl=JP&ceid=JP:ja"
        found = _safe(
            f"GoogleNews:{kw}", _from_feed, f"Googleニュース「{kw}」",
            f"https://news.google.com/rss/search{params}", limit,
        )
        for it in found:
            # Googleニュースの見出しは「記事タイトル - 媒体名」なので分ける
            if " - " in it["title"]:
                it["title"], it["publisher"] = it["title"].rsplit(" - ", 1)
            # 記事URLはとても長いので、LINEではこの検索結果ページへのリンクで代用する
            it["source_url"] = f"https://news.google.com/search{params}"
            it["genre"] = genre
        items += found
    return items


def collect_hackernews(cfg, limit):
    def run():
        since = int(time.time()) - 86400
        url = (
            "https://hn.algolia.com/api/v1/search?tags=story"
            f"&numericFilters=created_at_i>{since},points>{cfg.get('min_points', 100)}"
            f"&hitsPerPage={limit}"
        )
        hits = _get(url).json().get("hits", [])
        return [
            _item(
                "Hacker News",
                h.get("title"),
                f"{h.get('points')} points / {h.get('num_comments')} comments",
                h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}",
                _parse_dt(h.get("created_at_i")),
            )
            for h in hits
        ]

    return _safe("HackerNews", run)


# ---------------- SNS ----------------

def _bsky_session():
    handle = os.getenv("BLUESKY_HANDLE")
    password = os.getenv("BLUESKY_APP_PASSWORD")
    if not (handle and password):
        return None
    r = requests.post(
        "https://bsky.social/xrpc/com.atproto.server.createSession",
        json={"identifier": handle, "password": password},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()["accessJwt"]


def _bsky_post_item(label, post):
    rec = post.get("record", {})
    handle = post.get("author", {}).get("handle", "")
    rkey = post.get("uri", "").rsplit("/", 1)[-1]
    likes = post.get("likeCount", 0)
    return _item(
        label,
        f"@{handle}（♥{likes}）",
        rec.get("text", ""),
        f"https://bsky.app/profile/{handle}/post/{rkey}",
        _parse_dt(rec.get("createdAt")),
    )


def collect_bluesky(cfg, limit):
    items = []
    queries = cfg.get("search_queries") or []
    if queries:
        token = _safe_value("Bluesky ログイン", _bsky_session)
        if not token:
            print("  [skip] Bluesky検索: BLUESKY_HANDLE / BLUESKY_APP_PASSWORD が未設定")
        for q in queries if token else []:
            def search(q=q):
                r = _get(
                    "https://bsky.social/xrpc/app.bsky.feed.searchPosts",
                    params={"q": q, "sort": "top", "limit": limit, "lang": "ja"},
                    headers={"Authorization": f"Bearer {token}"},
                )
                return [_bsky_post_item(f"Bluesky「{q}」", p) for p in r.json().get("posts", [])]
            items += _safe(f"Bluesky:{q}", search)

    for actor in cfg.get("accounts") or []:
        def feed(actor=actor):
            r = _get(
                "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed",
                params={"actor": actor, "limit": limit, "filter": "posts_no_replies"},
            )
            return [_bsky_post_item(f"Bluesky @{actor}", f["post"]) for f in r.json().get("feed", [])]
        items += _safe(f"Bluesky:@{actor}", feed)
    return items


def collect_reddit(cfg, limit):
    items = []
    for sub in cfg.get("subreddits") or []:
        url = f"https://www.reddit.com/r/{sub}/top/.rss?t=day&limit={limit}"
        items += _safe(f"Reddit:{sub}", _from_feed, f"Reddit r/{sub}", url, limit)
    return items


YOUTUBE_FEED_MAX = 15  # チャンネルRSSに載る最大件数


def _is_short(item):
    return "/shorts/" in item["url"]


def collect_youtube(cfg, limit):
    exclude_shorts = cfg.get("exclude_shorts", True)
    items = []
    for ch in cfg.get("channels") or []:
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={ch['channel_id']}"

        def run(name=ch["name"], url=url):
            # ショートを除いてから件数を絞るため、RSSの全件を読む
            videos = _from_feed(f"YouTube {name}", url, YOUTUBE_FEED_MAX)
            if exclude_shorts:
                videos = [v for v in videos if not _is_short(v)]
            return videos[:limit]

        items += _safe(f"YouTube:{ch['name']}", run)
    return items


def collect_instagram(cfg, limit):
    ig_user_id = os.getenv("IG_USER_ID")
    token = os.getenv("IG_ACCESS_TOKEN")
    if not (ig_user_id and token):
        print("  [skip] Instagram: IG_USER_ID / IG_ACCESS_TOKEN が未設定")
        return []
    items = []
    for username in cfg.get("usernames") or []:
        def run(username=username):
            fields = (
                f"business_discovery.username({username})"
                f"{{media.limit({limit}){{caption,permalink,timestamp,like_count,comments_count}}}}"
            )
            # _get() は使わない：失敗時の例外メッセージにトークン入りURLが出てしまうため
            r = requests.get(
                f"https://graph.facebook.com/{GRAPH_API_VERSION}/{ig_user_id}",
                params={"fields": fields, "access_token": token},
                headers={"User-Agent": UA},
                timeout=TIMEOUT,
            )
            data = r.json()
            if "error" in data:
                err = data["error"]
                code, msg = err.get("code"), err.get("message", "")
                if code in IG_TOKEN_ERROR_CODES or err.get("error_subcode") in IG_TOKEN_ERROR_CODES:
                    raise TokenError(f"code={code} {msg}")
                raise RuntimeError(f"code={code} {msg}")
            media = data.get("business_discovery", {}).get("media", {}).get("data", [])
            return [
                _item(
                    f"Instagram @{username}",
                    f"@{username}（♥{m.get('like_count', '-')}）",
                    m.get("caption", ""),
                    m.get("permalink"),
                    _parse_dt(m.get("timestamp")),
                )
                for m in media
            ]
        items += _safe(f"Instagram:@{username}", run)
    return items


# ---------------- 共通 ----------------

class TokenError(Exception):
    """認証トークンの期限切れ・無効化。LINEで更新を促す。"""


# 実行中に起きた問題。main.py がLINEのメッセージ末尾に添える
ISSUES: dict[str, str] = {}  # key → 表示文（同じ問題を重複させないため dict）


def _safe(label, fn, *args):
    try:
        result = fn(*args)
        print(f"  [ok] {label}: {len(result)}件")
        return result
    except TokenError as e:
        print(f"  [warn] {label}: トークンエラー {e}")
        service = label.split(":")[0]
        ISSUES[f"token:{service}"] = (
            f"🔑 {service}のアクセストークンが無効か期限切れです。"
            "README の「トークンの更新」の手順で作り直し、GitHub Secrets を更新してください。"
        )
        return []
    except Exception as e:  # 1ソースの失敗で全体を止めない
        print(f"  [warn] {label}: {e}")
        ISSUES[f"fail:{label}"] = f"・{label}"
        return []


def issues_text():
    """LINEに添える問題の一覧。何もなければ空文字。"""
    if not ISSUES:
        return ""
    tokens = [v for k, v in ISSUES.items() if k.startswith("token:")]
    fails = [v for k, v in ISSUES.items() if k.startswith("fail:")]
    parts = ["⚠️ お知らせ"] + tokens
    if fails:
        parts.append("取得できなかったソース（詳細は Actions のログ）:\n" + "\n".join(fails))
    return "\n\n" + "\n".join(parts)


def _safe_value(label, fn):
    try:
        return fn()
    except Exception as e:
        print(f"  [warn] {label}: {e}")
        return None


COLLECTORS = {
    "google_news": collect_google_news,
    "rss": collect_rss,
    "hackernews": collect_hackernews,
    "bluesky": collect_bluesky,
    "reddit": collect_reddit,
    "youtube": collect_youtube,
    "instagram": collect_instagram,
}


def collect_all(config):
    """ダイジェスト用：config の各ソース（enabled: true のもの）から収集。"""
    sections = {k: config.get(k) or {} for k in COLLECTORS}
    sections = {k: v for k, v in sections.items() if v.get("enabled")}
    return collect_sections(
        sections,
        config.get("max_items_per_source", 15),
        config.get("lookback_hours", 24),
    )


def collect_my_feed(feed_cfg):
    """自分専用ページ用：指定したアカウントだけから収集。"""
    sections = {
        "youtube": {
            "channels": feed_cfg.get("youtube") or [],
            "exclude_shorts": feed_cfg.get("exclude_shorts", True),
        },
        "bluesky": {"accounts": feed_cfg.get("bluesky") or []},
        "rss": {"feeds": feed_cfg.get("rss") or []},
        "instagram": {"usernames": feed_cfg.get("instagram") or []},
    }
    sections = {k: v for k, v in sections.items() if any(v.values())}
    return collect_sections(
        sections,
        feed_cfg.get("max_items_per_account", 5),
        feed_cfg.get("days", 3) * 24,
    )


def collect_sections(sections, limit, lookback_hours):
    cutoff = time.time() - lookback_hours * 3600
    items = []
    for key, section in sections.items():
        found = COLLECTORS[key](section, limit)
        for it in found:  # ソース単位の genre（hackernews など）。個別に決まっていればそちらを優先
            if not it.get("genre"):
                it["genre"] = section.get("genre")
        items += found

    # 期間外を除外（日時不明のものは残す）＆URLと見出しで重複排除
    seen, result = set(), []
    for it in items:
        if it["published"] and it["published"].timestamp() < cutoff:
            continue
        keys = {it["url"] or it["title"], _title_key(it["title"])} - {""}
        if keys & seen:
            continue
        seen |= keys
        result.append(it)
    return result


_TRAILING_PAREN = re.compile(r"\s*[（(][^（）()]*[)）]\s*$")
_NOT_WORD = re.compile(r"[\s　「」『』【】\[\]！!？?、。,.・:：\-－―]")


def _title_key(title):
    """媒体違いで同じ記事が並ぶのを防ぐための見出しキー（末尾の「（媒体名）」や記号・空白を除いた先頭25字）。"""
    t = _TRAILING_PAREN.sub("", title or "")
    t = _NOT_WORD.sub("", t)
    return f"title:{t[:25]}" if len(t) >= 10 else ""
