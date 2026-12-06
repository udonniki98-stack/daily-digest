# 引き継ぎメモ：デイリーダイジェスト（ニュース・SNS → Claude要約 → LINE）

このファイルは、開発を引き継ぐ人やAIコーディングアシスタント（Claude Code など）向けのメモです。
最初にこのファイルを読んでから作業を始めてください。

---

## 1. 目的

情報収集のために、その日のニュースやSNSの投稿を自動で集めて要約し、毎朝LINEに届ける。

- 利用者は1人（自分宛てにだけ送る）
- 日本語で読む。タイムゾーンは Asia/Tokyo
- ニュース・Instagram・その他、取れるものはなるべく広く集めたい
- 「いろいろ試したい」ので、ソースの追加や削除がしやすい作りにする
- **XやYouTubeを見始めると止まらなくなる、という悩みがある。** だから「見るアカウントを絞り、それだけを見る」マイフィード機能を持たせている。おすすめ欄・無限スクロール・自動で次を再生、などの「止まらなくなる仕組み」は入れないこと

## 2. 現状

**動作確認状況：未検証。** コード一式は書いてあるが、まだ実際のAPIで動かしていない。
文法チェックと、日時のパース・LINE用のテキスト分割だけはローカルで確認済み。
最初の作業は「dry-runで実際に動かし、ソースごとに取れるか確認すること」。

## 3. 構成

```
GitHub Actions（cron：毎朝8時 JST = 23:00 UTC）
  └ main.py
      ├ digest/collectors.py   収集（ソースごとの関数 → 共通形式の dict）
      ├ digest/summarize.py    Claude API で日本語ダイジェストに要約
      └ digest/line.py         LINE Messaging API で push 送信
      └ digest/feed_page.py    マイフィード（指定アカウントだけの1枚HTML）→ site/index.html
  → GitHub Pages に公開（upload-pages-artifact + deploy-pages）。LINEのメッセージ末尾にURLを付ける
  設定：config.yaml（ソースの on/off、キーワード、関心、モデル、my_feed）
  秘密情報：GitHub Secrets → 環境変数
```

### ファイル一覧

| ファイル | 役割 |
|---|---|
| `main.py` | エントリーポイント。`--dry-run` か `DRY_RUN=1` で、LINEに送らず標準出力に表示 |
| `config.yaml` | 全設定。ソースごとに `enabled: true/false` |
| `digest/collectors.py` | 各ソースのコレクターと `collect_all()`（期間で絞り込み、URLで重複を除く） |
| `digest/summarize.py` | Messages API を `requests` で直接呼ぶ（SDKは不使用） |
| `digest/line.py` | 段落の区切りで分割し、最大5吹き出しで1リクエスト送信 |
| `.github/workflows/daily-digest.yml` | 定期実行と手動実行（dry_run の入力あり） |
| `digest/feed_page.py` | ダッシュボードページを生成（ニュースをジャンル別に＋マイフィード、最後に「今日はここまで」） |
| `digest/headlines.py` | ジャンル分けの共通処理と、LINE用の短い本文（要約なしモード） |
| `README.md` | 利用者向けのセットアップ手順 |
| `requirements.txt` | requests / feedparser / PyYAML のみ |

### コレクターの共通形式

すべてのコレクターは次の形の dict のリストを返す。
```python
{"source": str, "title": str, "text": str (先頭600字まで), "url": str, "published": datetime | None}
```
- 任意で `"source_url": str` を持てる（そのソースの一覧ページ。今は Googleニュースだけが使う）
- `published` が None のものは期間で絞り込まずに残す
- 1つのソースで例外が起きても `_safe()` が捕まえ、`[warn]` を出して空リストを返す（全体は止めない）
- 新しいソースを足すときは `collect_xxx(cfg, limit)` を書き、`COLLECTORS` に登録し、`config.yaml` に設定を追加する
- 入口は2つ。`collect_all(config)` はダイジェスト用、`collect_my_feed(my_feed_cfg)` はマイフィード用。どちらも `collect_sections()` を通る

### マイフィードの仕様
- 対象は `my_feed` に列挙したアカウントだけ（YouTubeチャンネル、Blueskyアカウント、RSS、Instagram）。キーワード検索はしない
- 直近 `days` 日、1アカウント最大 `max_items_per_account` 件
- YouTube は `youtube-nocookie.com/embed/<id>?rel=0` をタップしたときに読み込む（最初はサムネイルだけ）
- 動画IDはURLから正規表現で取り出している（`watch?v=` / `youtu.be/` / `/shorts/`）
- `<meta name="robots" content="noindex">` を付けている。ただし GitHub Pages は URL を知っていれば誰でも見られる
- ページのURLは、環境変数 `FEED_URL`（Actions の Variables）か `my_feed.page_url` で渡す。どちらもなければリンクを付けない
- X は取り込まない。代わりに、X の非公開リストのURLから見る運用を勧めている（README参照）

## 4. 環境変数（GitHub Secrets）

| 名前 | 必須 | 用途 |
|---|---|---|
| `ANTHROPIC_API_KEY` | ○ | 要約 |
| `LINE_CHANNEL_ACCESS_TOKEN` | ○ | LINE送信（長期トークン） |
| `LINE_USER_ID` | ○ | 送信先。`U` から始まるID（チャネル基本設定の「あなたのユーザーID」） |
| `BLUESKY_HANDLE` / `BLUESKY_APP_PASSWORD` | － | Bluesky のキーワード検索 |
| `IG_USER_ID` / `IG_ACCESS_TOKEN` | － | Instagram の Business Discovery |

## 5. 決定事項とその理由

- **LINE Notify は使わない。** 2025年3月にサービスが終了しているため、Messaging API の push を使う。
- **LINEの料金。** 無料のコミュニケーションプランは月200通。通数は「送信リクエスト数 × 送信人数」で数え、吹き出しの数では数えない。1リクエストに吹き出しを5つまで入れられるので、1日1回なら月30通程度で収まる。
- **テキストの上限。** 1吹き出し5000字。コードでは余裕をみて4800字で分割している。
- **LINEのメッセージはプレーンテキスト。** Markdownは表示されないので、要約プロンプトで「【】と・を使う」と指示している。
- **X（旧Twitter）は対象外。** 公式APIは有料で高額、スクレイピングは規約違反。
- **Instagram は公式の Business Discovery API のみ。** 取れるのは相手がビジネス／クリエイターアカウントの場合だけ。自分側もプロアカウントにしてFacebookページと連携し、Metaアプリでトークンを発行する必要がある。長期トークンは約60日で期限が切れる。スクレイピングはしない。
- **Instagram のトークン。** 期限なしのページアクセストークンを使う（長期ユーザートークン → `/me/accounts`。手順は README）。プロアカウントは無料だが非公開にできないので、専用のサブアカウントを使う想定。Graph API のバージョンは環境変数 `GRAPH_API_VERSION`（初期値 v25.0）で変えられる
- **問題の通知。** 収集中に起きた問題は `collectors.ISSUES` に貯め、`issues_text()` でLINEのメッセージ末尾に「⚠️ お知らせ」として添える
  - トークンエラー（Meta のエラーコード、またはサブコードが 190/102/463/467）なら `TokenError` を投げ、「🔑 ◯◯のアクセストークンが無効か期限切れです」と更新手順への案内を出す
  - それ以外の失敗は「取得できなかったソース」としてラベルだけを並べる
  - Instagram のリクエストは `_get()` を使わず `requests.get` を直接呼ぶ。例外メッセージにトークン入りのURLが出るのを防ぐため
- **Bluesky。** `searchPosts` は認証が必要（public.api.bsky.app からは403になることがある）ので、アプリパスワードで `bsky.social` にセッションを作ってから検索する。`getAuthorFeed` は認証なしで public.api.bsky.app から取れる。
- **APIキーが不要なソース。** Googleニュース（検索RSS、`when:1d`）、汎用RSS、Hacker News（Algolia API）、YouTube（チャンネルごとのRSS）、Reddit（`/top/.rss?t=day`）。Reddit は GitHub Actions のIPからだと弾かれることがあるため、初期値は `enabled: false`。
- **Claudeのモデル。** 初期値は `claude-sonnet-5-5`。安くしたい場合は `claude-haiku-5-5`。`config.yaml` の `summary.model` で変えられる。
- **依存ライブラリは最小限。** Anthropic SDK も使わず `requests` で直接呼んでいる（APIバージョンのヘッダーは `2023-06-01`）。

## 6. 未検証・気になる点

- [ ] 各ソースが実際に取れるか（とくに Google ニュースのRSS、Bluesky検索の `lang=ja` と `sort=top`、Instagram の `v25.0` と取得フィールド）
- [ ] Graph API のバージョンは公式ドキュメントで最新を確認（ドキュメントには v25.0 と v27.0 の例がある）
- [ ] Google ニュースのリンクは news.google.com のリダイレクトURLになるので、元記事のURLにしたいなら解決処理が必要
- [x] RSS の `summary` にHTMLタグが混ざる → `collectors._clean()` でタグ除去・文字参照の復元を追加（2026-12-06）
- [x] 収集の動作確認（2026-12-06、ローカル `.venv`）：Googleニュース3件・NHK・はてブ・ITmedia・Hacker News はすべて `[ok]`。合計76件（24時間以内・重複除去後）。ITmedia が0件に見えるのは、はてブと同じURLの記事が重複除去されたため（正常）
- [x] 要約なしモードを追加（2026-12-06）：`summary.enabled: false`（初期値）で Claude API を使わず `digest/headlines.py` が「【ソース】・見出し＋URL」を作る。dry-run で確認済み。費用ゼロで運用するため
- [ ] Googleニュースのリンクがとても長い（1本200字前後）。要約なしモードでは見た目に直結するので、元記事URLへの解決か短縮を検討
- [x] LINE送信の本番テスト（2026-12-06）：ローカルから `python main.py` で送信し、スマホに届いた
- [x] ダッシュボード化（2026-12-06）：`feed_page.py` を「ニュース（ジャンル別・新しい順・上限 `page.items_per_genre`）＋マイフィード」の1ページに作り替えた。上部にジャンルごとの件数ボタン（sticky）。LINEは `headlines.format_line()` でジャンルごとに見出し3件（ソースが偏らないよう交互に選ぶ）＋ページへのリンク1本（約470字）。ページURLがないときだけ記事URLをLINEに付ける
  - ジャンルは `config.genres` の順。各ソースの `genre:`（Googleニュースは `{keyword, genre}`、RSSはフィードごと、他はセクション単位）。アイテムの任意キー `genre` / `publisher`（Googleニュースの「 - 媒体名」を分けたもの）
  - YouTube / Instagram はマイフィード側だけで扱い、ニュース側（`youtube` / `instagram`）はオフ
  - 重複除去を「URL」に加えて「見出しの先頭25字（末尾の（媒体名）と記号を除く）」でも行う
- [ ] 未確認：要約（`ANTHROPIC_API_KEY` が必要）、Bluesky検索（アプリパスワードが必要）、マイフィード（アカウント未登録で0件）
- [ ] 件数が多いとプロンプトが長くなる。`max_items_per_source` とソース数でコストを調整する
- [ ] GitHub の定期実行は、リポジトリに60日間変更がないと止まる。cron は数分〜数十分遅れることもある
- [ ] Instagram：README の手順（とくに Business Discovery にページトークンで通るか、必要な権限）を実際に確認する。通らなければユーザートークン＋60日ごとの更新に切り替え、期限が近づいたらLINEで知らせる処理を足す
- [ ] Bluesky のログイン失敗（アプリパスワードの失効）も「🔑」の通知に載せる（現状は `_safe_value` で警告ログを出すだけ）
- [ ] マイフィード：GitHub Pages の初回設定（Source を GitHub Actions にする）が必要。無料プランでは Public リポジトリでないと Pages を使えない
- [ ] マイフィード：dry-run でも site/ は生成されて Pages にデプロイされる（問題はないが、気になるならデプロイ条件に dry_run を足す）
- [x] YouTube のショート動画を除外（2026-12-06）：RSSのリンクが `/shorts/` を含むかで判定。`youtube.exclude_shorts` / `my_feed.exclude_shorts`（初期値 true）。RSSの全15件を読んでから除外し、その後で件数を絞る
- [x] Googleニュースの長いリンク（2026-12-06）：元記事URLへの解決は、news.google.com の非公開エンドポイント（batchexecute）が必要なため見送り（Claude Code の安全チェックでも止められた）。代わりに、Googleニュースのアイテムに `source_url`（キーワードの検索結果ページ）を持たせ、要約なしモードでは記事ごとのURLを省いて「▶ 一覧を開く」リンクを1本だけ付ける。本文は約1万字 → 約4,100字（吹き出し1つ）に減った。`source_url` は共通形式の任意キー

## 7. 次にやると良いこと（優先順）

1. **動作確認。** ローカルで環境変数を入れて `python main.py --dry-run` を実行し、ソースごとの `[ok]/[warn]` を確認して直す
2. **マイフィードの改善案。** 既読にしたものを隠す（localStorage で十分）、1日に見られる件数の上限、「見る時間」以外はページに「今は見る時間ではありません」と出す、など。いずれも「見すぎない」方向にする
3. **既読管理。** 送ったURLを保存して、翌日に重複して出ないようにする（例：`state/sent.json` をActionsでコミットする、または Actions cache を使う）
4. **テスト。** `split_text`、`_parse_dt`、`collect_all` の絞り込み・重複除去を pytest で書く。HTTPは `responses` などでモックする
5. **見た目の改善。** LINE の Flex Message でトピックをカード表示にする（ただし文字だけの方が読みやすい可能性もある）
6. **ソースの追加案。** Threads（公式APIは自分の投稿が中心なので要調査）、ニュースAPI（NewsAPI など）、GitHub Trending、arXiv RSS、Podcast RSS
7. **双方向化（任意）。** LINE の Webhook を受けて「詳しく」と返すと深掘りする。Reply API は通数に数えられない。ただし常時動くサーバーが必要になる（Cloud Run、Cloudflare Workers など）

## 8. ローカルでの実行

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...
export LINE_CHANNEL_ACCESS_TOKEN=...   # dry-run なら不要
export LINE_USER_ID=...                # dry-run なら不要
python main.py --dry-run
```

## 9. 参考リンク

- LINE Messaging API の料金：https://developers.line.biz/ja/docs/messaging-api/pricing/
- LINE 通数の数え方：https://developers.line.biz/ja/tips/2026/05/28/how-to-count-messages/
- Instagram Business Discovery：https://developers.facebook.com/docs/instagram-platform/instagram-api-with-facebook-login/business-discovery
- Bluesky searchPosts：https://docs.bsky.app/docs/api/app-bsky-feed-search-posts
- Claude API：https://docs.claude.com
