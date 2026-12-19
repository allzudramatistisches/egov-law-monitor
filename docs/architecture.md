# LIBRA 現行システム構成

- 調査日：2026-12-20（JST）
- 対象：`main` / `252bd679b526214841aaf668c28a061362fbc18e`
- 表示バージョン：初期構築中・`1.0.0` 継続

## 1. システム概要

LIBRAはGitHub Pagesで公開する静的Webアプリケーションである。画面本体はルートの `index.html` に集約され、HTML/CSS/JavaScriptで構成される。独立したアプリケーションサーバーやユーザー認証基盤は、現行リポジトリ上では確認できない。

データ取得・記事生成はGitHub Actions上のPythonスクリプトで実行し、生成されたJSON等をGitHub Pagesのデプロイ成果物に含める。法令情報はe-Gov法令API、週刊記事生成はOpenAI Responses APIを利用する。

## 2. 論理構成

```mermaid
flowchart TD
  A[GitHub Actions 定期実行] --> B[scripts/update.py]
  B --> C[e-Gov API v1 更新法令一覧]
  B --> D[e-Gov API v2 法令カタログ]
  C --> E[data/updates.json]
  D --> F[data/laws.json]
  A --> G{水曜週次実行または手動指定}
  G -->|Yes| H[scripts/weekly_article_pipeline.py]
  H --> I[OpenAI Responses API 調査]
  I --> J[OpenAI Responses API 執筆]
  J --> K[OpenAI Responses API 独立審査]
  K --> L[data/columns/index.json]
  E --> M[Pagesデプロイ成果物]
  F --> M
  L --> M
  N[data/site-updates.json] --> M
  M --> O[GitHub Pages / index.html]
  O --> P[利用者のブラウザ]
  P --> Q[e-Gov API v2 詳細・改正履歴取得]
```

## 3. フロントエンド

### 3.1 実装方式

- 主画面：`index.html`（単一HTML内にCSS・JavaScriptを含む）
- UIフレームワークやビルド工程は、現行の主要構成としては確認できない。
- ページ・タブ切替はJavaScriptで制御する。
- URLのクエリパラメータ `page`、`law` を利用し、ホーム、案内ページ、法令詳細等の状態を表す。
- 法令詳細等はe-Gov APIから必要なデータを取得する。

### 3.2 画面・機能

| 画面・機能 | 内容 | データ・動作 |
|---|---|---|
| ホーム | LIBRAの入口、主要機能カード、更新情報 | `updates.json`、`columns/index.json`、`site-updates.json` |
| LIBRA DAILY | 日次の法令更新一覧 | `updates.json`。検索、期間、法令種別、施行状況で絞り込み |
| LIBRA WEEKLY | 最新の週刊解説記事 | `columns/index.json` |
| WEEKLYバックナンバー | 過去号の一覧・横断検索 | `columns/index.json` |
| 施行スケジュール | 今月・来月の施行予定をリスト／カレンダー表示 | `laws.json` |
| 法令検索 | 更新情報・法令全件カタログを検索 | `updates.json`、`laws.json` |
| 法令詳細 | 基本情報、改正履歴、各時点の条文、新旧対照 | e-Gov API v2 |
| ブックマーク | WEEKLY記事の端末内保存 | ブラウザの `localStorage` |
| 案内ページ | LIBRAについて、利用ガイド、編集方針、免責、利用規約、問い合わせ | 静的HTML |
| 問い合わせ | 問い合わせフォーム | FormspreeへのPOST |

### 3.3 DAILY

- AIによる要約・評価・記事生成は行わない。
- e-Gov API v1の更新法令一覧を表示する。
- 期間、法令種別、施行状況、キーワードで絞り込む。
- 日付単位のグループを `details/summary` で展開・折りたたみする。
- 最新日のグループは初期展開、過去日グループは初期折りたたみ。最新日の項目は最大3件を初期表示し、残りは追加展開する実装。
- 更新日はe-Govの更新法令一覧への掲載日であり、公布日・施行日とは別項目として表示する。

### 3.4 WEEKLY

- 最新号とバックナンバーを `data/columns/index.json` から読み込む。
- 記事はNEWS/COLUMN、重要度、分野タグ、法令名、改正法令、公布日、施行日、リード、本文、結び、出典等を表示する。
- 編集・調査ノートは折りたたみ表示。
- 記事ブックマークは `localStorage` に保存し、外部サーバーへ送信しない。
- バックナンバーは記事タイトル・法令名・改正内容等のキーワード、分野、重要度で横断検索する。

### 3.5 施行スケジュール・法令検索

- 施行スケジュールは法令カタログの施行日を使い、今月・来月を表示する。
- 法令検索は更新情報検索と法令全件検索を切り替える。
- 法令詳細は `law_revisions/{law_id}`、条文本文は `law_data/{law_revision_id}` をe-Gov API v2から取得する。
- 新旧対照表示は取得した条文構造を画面側で比較する。
- 条文中の法令名を機械的に判定して外部リンクを付ける機能は採用しない（誤同定のため削除済み）。

## 4. バッチ・生成処理

### 4.1 日次データ取得

`scripts/update.py` が実行日を含む直近30日分のe-Gov API v1更新法令一覧を取得し、`data/updates.json` を生成する。続いてe-Gov API v2の法令カタログをページング取得し、`data/laws.json` を生成する。

カタログ取得はページ単位で再試行する。カタログ更新に失敗した場合は既存ファイルを保持する設計だが、更新法令一覧の取得で404以外のHTTPエラー等が発生すると処理は失敗する。

### 4.2 週刊記事生成

現行ワークフローが呼び出すのは `scripts/weekly_article_pipeline.py`。ソースのdocstringと実装は3段階（調査→執筆→独立審査）である。

1. e-Gov更新情報から候補を抽出・集約する。
2. OpenAI Responses APIとWeb Searchで公的資料を調査し、最大3件を選定する。
3. 調査結果を基に新聞記事形式で執筆する。
4. 独立した審査工程でWeb Searchを用いて再確認する。
5. 記事を正規化し、週刊アーカイブへ保存する。

※「3段階」はAPIを用いる編集工程の数。候補抽出・保存等の前後処理は別に存在する。

### 4.3 旧処理・検証処理

- `scripts/weekly_column.py`：旧世代の週刊生成スクリプト。現行の `update-and-deploy.yml` からは呼び出されていない。
- `scripts/libra_prompt_comparison.py`：執筆プロンプト比較専用。手動workflowで実行し、比較結果をActions artifactとして保存する。
- `libra_v3_demo.py`：過去のPR #4で一時的な5段階デモとして導入されたが、2026-12-20時点のmainツリーには存在しない。現行本番パイプラインと混同しない。

## 5. 外部サービス・データ境界

| サービス | 用途 | データの流れ |
|---|---|---|
| e-Gov 法令API v1 | 更新法令一覧 | Actionsから取得しJSON化 |
| e-Gov 法令API v2 | 法令カタログ・改正履歴・条文 | Actionsまたは利用者ブラウザから取得 |
| OpenAI Responses API | WEEKLY調査・執筆・審査 | Actionsから記事候補・調査結果等を送信 |
| GitHub Actions | 定期実行・生成・デプロイ | リポジトリとSecretsを利用 |
| GitHub Pages | 静的サイト公開 | ActionsのPages artifactを公開 |
| Formspree | 問い合わせ受付 | ブラウザからフォーム内容を送信 |

ブックマークはブラウザ内保存であり、アカウント同期はない。現行コード上、一般利用者向けログイン機能やサーバー側ユーザーデータベースは確認できない。

## 6. バージョン表示

- `VERSION` が正本で、値は `1.0.0`。
- `index.html` はVERSIONファイルを取得してメニューとフッターへ反映し、取得失敗時は1.0.0を表示する。
- 初期構築中はバージョンを上げず、CHANGELOGのUnreleasedへ変更を記録する。
- 現行HTMLの表示文字列は `ver.1.0.0`。運営者指定の表記 `v.1.0.0` と異なる場合は、今後のUI表記統一対象とする。
