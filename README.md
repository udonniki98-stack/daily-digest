# デイリーダイジェスト（ニュース・SNS → Claude要約 → LINE）

毎朝8時に、ニュースやSNSの投稿を集めてLINEに届けます（Claudeでの要約は任意）。
GitHub Actions で動くので、サーバーは不要です。

```
収集（Googleニュース / RSS / Hacker News / Bluesky / Reddit / YouTube / Instagram）
  → Claude で要約
  → LINE に送信
```

## 必要なもの

| 用途 | 必須？ | 費用の目安 |
|---|---|---|
| GitHub アカウント | 必須 | 無料（プライベートリポジトリでもOK） |
| Anthropic API キー | 要約する場合のみ | 有料。**要約なしモード（初期設定）なら不要で、全体が無料**になります |
| LINE 公式アカウント（Messaging API） | 必須 | 無料プラン（月200通）で足ります |
| Bluesky アプリパスワード | キーワード検索を使う場合 | 無料 |
| Instagram（Meta）トークン | Instagram を使う場合 | 無料（ただし設定がやや大変） |

## セットアップ手順

### 1. LINE の準備（10分）
1. [LINE Official Account Manager](https://manager.line.biz/) で公式アカウントを作成（自分専用なので名前は何でもOK）
2. 設定 → Messaging API → 「Messaging APIを利用する」をオン
3. [LINE Developers コンソール](https://developers.line.biz/console/) でそのチャネルを開く
   - **Messaging API設定** タブ → 一番下の「チャネルアクセストークン（長期）」を発行 → `LINE_CHANNEL_ACCESS_TOKEN`
   - **チャネル基本設定** タブ → 一番下の「あなたのユーザーID」（Uから始まる） → `LINE_USER_ID`
4. Messaging API設定タブのQRコードを読み取り、自分のLINEで友だち追加

### 2. Anthropic API キー
[Claude Console](https://console.anthropic.com/) で API キーを発行 → `ANTHROPIC_API_KEY`
（使いすぎ防止に、Console で月の利用上限を設定しておくと安心）

### 3. GitHub にアップロード
1. GitHub で新しいリポジトリを作成（**Private 推奨**）
2. このフォルダの中身を丸ごとアップロード（`.github` フォルダも忘れずに）

### 4. シークレットを登録
リポジトリの **Settings → Secrets and variables → Actions → New repository secret** で登録します。

| 名前 | 中身 |
|---|---|
| `ANTHROPIC_API_KEY` | 手順2のキー |
| `LINE_CHANNEL_ACCESS_TOKEN` | 手順1のトークン |
| `LINE_USER_ID` | 手順1のユーザーID |
| `BLUESKY_HANDLE` | （任意）例: `yourname.bsky.social` |
| `BLUESKY_APP_PASSWORD` | （任意）Bluesky の 設定 → プライバシーとセキュリティ → アプリパスワード |
| `IG_USER_ID` / `IG_ACCESS_TOKEN` | （任意）下の Instagram の項を参照 |

### 5. 動作テスト
**Actions タブ → Daily Digest → Run workflow**
- まず `dry_run` にチェックを入れて実行 → ログに要約が表示されればOK
- 次にチェックを外して実行 → LINE に届けば完成 🎉

以後は毎朝8時に自動で届きます。

## マイフィード（見るアカウントを絞る自分専用ページ）
`config.yaml` の `my_feed` に書いたアカウントの新着**だけ**を、1枚のページにまとめます。
- おすすめ欄も無限スクロールもなく、最後は「今日はここまで」で終わります
- YouTubeはサムネイルをタップするとページ内で再生されます。アプリやトップページを開かずに済みます
- 1アカウントあたりの件数（`max_items_per_account`）を少なめにすると、見すぎを防げます

**公開の設定（初回だけ）**
1. リポジトリの **Settings → Pages → Build and deployment → Source** を **GitHub Actions** にする
2. 一度ワークフローを実行すると `https://ユーザー名.github.io/リポジトリ名/` にページができる
3. そのURLを `config.yaml` の `my_feed.page_url` に入れると、毎朝のLINEにリンクが付く

⚠️ GitHub Pages は**URLを知っていれば誰でも見られる**ページです（検索エンジンには載らない設定にしてあります）。載るのは公開されている投稿だけですが、気になる場合はリポジトリ名を推測されにくいものにしてください。また、無料プランでPagesを使うにはリポジトリを Public にする必要があります。APIキーなどは Secrets に入っているので、リポジトリを公開しても漏れません。

**Xについて**：APIの都合で取り込めません。代わりに、X の「リスト」機能で見たいアカウントだけの非公開リストを作り、そのリストのURLをブックマークして、そこからだけ見るのがおすすめです。ホーム画面（おすすめタブ）を通らずに済みます。

## カスタマイズ
`config.yaml` を編集するだけです。
- **しくみ**：毎朝、ニュース（ジャンル別）とマイフィードを1枚のページ（GitHub Pages）にまとめ、LINEにはジャンルごとの見出し数件と、そのページへのリンクだけを送ります
- `genres` … ジャンルの並び順。各ソースの `genre:` にここの名前を書くと、そのジャンルに入ります（書かないと「その他」）
- `page.items_per_genre` … ページに載せる、1ジャンルあたりの件数
- `summary.enabled` … `false`（初期値）なら要約しません（無料・APIキー不要）。`true` にすると Claude で要約します（`ANTHROPIC_API_KEY` が必要）
- `summary.line_items_per_genre` … 要約なしのとき、LINEに載せる1ジャンルあたりの見出し数
- `summary.interests` … 自分の関心を具体的に書くほど、要約の取捨選択が良くなります
- `google_news.keywords` … 追いたいキーワード
- `rss.feeds` … 好きなサイトのRSS（note、Qiita、はてブ、各社ブログなど）
- 送信時刻 … `.github/workflows/daily-digest.yml` の `cron`（UTCなので日本時間−9時間）

## 各ソースのメモ

- **Googleニュース / RSS / Hacker News**：キー不要ですぐ使えます
- **Bluesky**：アカウント指定（`accounts`）はキー不要。キーワード検索はアプリパスワードが必要
- **Reddit**：キー不要ですが、GitHub Actions からのアクセスが弾かれる日があります
- **YouTube**：チャンネルIDを指定すると新着動画を拾います（キー不要）。チャンネルIDはチャンネルページの「概要 → 共有 → チャンネルIDをコピー」で取れます
- **Instagram**：公式API（Business Discovery）を使います。条件は以下のとおり
  - 自分のInstagramを **ビジネス/クリエイターアカウント** にし、Facebookページと連携
  - [Meta for Developers](https://developers.facebook.com/) でアプリを作成し、`instagram_basic` などの権限付きアクセストークンを取得
  - 取得できるのは **相手もビジネス/クリエイターアカウント** の場合のみ（個人アカウントやストーリーは不可）
  - 長期トークンは約60日で期限切れになるので、定期的な更新が必要
### Instagram の設定と「トークンの更新」
プロアカウントもAPIも無料です。ただしプロアカウントは**非公開にできない**ので、普段のアカウントが非公開なら、**このシステム専用のサブアカウント**を作ってプロに切り替えるのがおすすめです（投稿しなくてOK）。

1. サブアカウントをプロ（クリエイター or ビジネス）に切り替え、Facebookページ（新規作成でOK）と連携
2. [Meta for Developers](https://developers.facebook.com/) でアプリ（ビジネス）を作成し、アプリIDとapp secretを控える
3. グラフAPIエクスプローラで、権限 `pages_show_list` `pages_read_engagement` `instagram_basic` `instagram_manage_insights` を付けて**ユーザートークン（短期）**を発行
4. 長期ユーザートークン（約60日）に交換：
   `GET https://graph.facebook.com/v25.0/oauth/access_token?grant_type=fb_exchange_token&client_id={アプリID}&client_secret={app secret}&fb_exchange_token={短期トークン}`
5. **期限なしのページアクセストークン**を取得：
   `GET https://graph.facebook.com/v25.0/me/accounts?access_token={長期ユーザートークン}` → 該当ページの `access_token`
6. IGユーザーIDを取得：
   `GET https://graph.facebook.com/v25.0/{ページID}?fields=instagram_business_account&access_token={ページトークン}` → `instagram_business_account.id`
7. GitHub Secrets に `IG_ACCESS_TOKEN`（5のトークン）と `IG_USER_ID`（6のID）を登録
8. [アクセストークンデバッガー](https://developers.facebook.com/tools/debug/accesstoken/) で「有効期限：なし」になっていれば完了

**トークンの更新**：Facebookのパスワード変更、Metaアプリの「データ利用チェック」（年1回）の未回答などでトークンが無効になることがあります。そのときは毎朝のLINEに「🔑 Instagramのアクセストークンが無効か期限切れです」と届くので、上の手順3〜5と7をやり直してください。データ利用チェックの案内はMetaからメールで届くので、見逃さないようにしてください。

- **X（旧Twitter）**：公式APIが有料・高額のため未対応です。スクレイピングは規約違反になるので入れていません

## トラブルシューティング
- **LINEに届かない** … ログの `LINE送信に失敗` の内容を確認。401ならトークン、400ならユーザーIDの間違い、またはボットを友だち追加していない
- **特定のソースだけ0件** … ログの `[warn]` 行にエラー内容が出ます。他のソースは止まらず続行します
- **60日間リポジトリに変更がないと定期実行が止まる** … GitHub の仕様です。Actions タブから再度有効化してください
