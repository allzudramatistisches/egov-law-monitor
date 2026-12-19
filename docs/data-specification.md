# LIBRA データ仕様・API連携

- 調査日：2026-12-20（JST）
- 基準：main / `252bd679b526214841aaf668c28a061362fbc18e`

## 1. データファイル一覧

| パス | 生成・管理 | 主な用途 | Git管理上の状態 |
|---|---|---|---|
| `data/updates.json` | `scripts/update.py` | DAILY・更新情報検索 | リポジトリには初期プレースホルダーが存在。Actions実行時に生成 |
| `data/laws.json` | `scripts/update.py` | 法令全件検索・施行予定 | mainには存在しない。Actions実行時に生成しPages artifactへ含める |
| `data/columns/index.json` | `weekly_article_pipeline.py` | WEEKLY最新号・バックナンバー | Git管理。週次生成後にActionsがコミット |
| `data/columns/pool.json` | 手動管理想定 | 不足記事の補完用コラムストック | Git管理。2026-12-20時点でcolumnsは空 |
| `data/site-updates.json` | 手動更新 | ホームのシステム更新履歴 | Git管理。workflow push path対象外 |
| `VERSION` | 手動管理 | サイト表示バージョン | Git管理。値は1.0.0 |

## 2. updates.json

`scripts/update.py` がe-Gov API v1更新法令一覧から生成する。

トップレベル項目：
- `fetched_at`：取得日時（UTC ISO 8601）
- `source`：取得元の説明
- `range_start` / `range_end`：取得対象期間
- `items`：更新法令レコード配列

各レコードの主な項目：
- `update_date`：e-Gov更新日（YYYYMMDD）
- `law_type`、`law_no`、`law_name`、`law_name_kana`
- `old_law_name`、`promulgation_date`
- `amend_name`、`amend_no`、`amend_promulgation_date`
- `enforcement_date`、`enforcement_comment`
- `law_id`、`law_url`
- `enforcement_flag`、`auth_flag`

取得期間は実行日を含む30日間（今日から29日前まで）。READMEの「直近15日分」という記載は現行コードと不一致であり、修正対象。

## 3. laws.json

`scripts/update.py` がe-Gov API v2の `/laws` をlimit=50でページング取得して生成する。

トップレベル項目：
- `fetched_at`
- `source`
- `total_count`
- `count`
- `items`

各レコード：
- `law_id`
- `law_name`
- `law_no`
- `law_type`
- `promulgation_date`
- `enforcement_date`
- `enforcement_status`
- `repeal_status`
- `law_url`

法令種別はAPIの値を日本語へ対応付ける。カタログ取得失敗時は、既存のlaws.jsonを不完全な内容で上書きしない設計。

## 4. columns/index.json

週刊記事アーカイブ。トップレベルは `updated_at` と `issues`。

各号の主な項目：
- `id`：号の識別子（日付）
- `period`：対象期間・表示期間
- `generated_at`：生成日時（JST）
- `editorial_note`：選定理由・調査上の留保・審査要約
- `articles`：記事配列
- `source_candidates`：候補数
- `model`：使用モデル
- `pipeline`：生成パイプライン識別子

記事項目（現行パイプラインのJSON Schema）：
- `story_type`：NEWS / COLUMN
- `title`、`importance`、`tags`
- `law_name`、`amendment_name`、`amendment_url`
- `promulgation_date`、`enforcement_date`
- `lead`、`body`、`ending`
- `sources`：label / url
- `verification_note`
- 保存時に付加：`article_id`、`ai_generated`、`disclaimer`

画面側は旧形式の記事項目（overview、background、legal_effect、local_government_impact等）も描画できる互換処理を含む。新旧スキーマが混在するため、今後のデータ仕様統一が望ましい。

現行パイプラインは同日号を置換して先頭へ挿入し、最大52号を保持する。

## 5. columns/pool.json

初期値は次の構造：
- `updated_at`: null
- `minimum_stock`: 15
- `columns`: []

現行パイプラインは、ニュース記事が3件に満たない場合に、未掲載のCOLUMN記事をpoolから補完する。ただし、poolを調査・補充する処理は現行workflowに存在せず、2026-12-20時点でcolumnsは空である。したがって、最低3本を常に保証する仕組みではない。

## 6. site-updates.json

ホーム画面のSYSTEM欄に最大3件を表示する。各項目：
- `date`
- `title`
- `summary`

手動管理のJSON。更新履歴をサイトへ反映するにはPages再デプロイが必要だが、現行workflowのpush pathには `data/site-updates.json` が含まれていないため、当該ファイル単独の変更ではworkflowが起動しない。

## 7. API連携

### e-Gov API v1
- 更新法令一覧：`https://laws.e-gov.go.jp/api/1/updatelawlists/{yyyyMMdd}`
- 日次バッチが30日分を取得。

### e-Gov API v2
- 法令全件：`/api/2/laws`
- 法令改正履歴：`/api/2/law_revisions/{law_id}`
- 特定改正時点の条文：`/api/2/law_data/{law_revision_id}`
- ブラウザ側のAPI helperは `response_format=JSON` を付ける。

### OpenAI Responses API
- endpoint：`https://api.openai.com/v1/responses`
- 現行週刊生成モデル：workflowで `gpt-6.2-sol` を指定。
- 調査・独立審査はWeb Searchを有効化。執筆工程はWeb Searchなしで調査結果を入力。
- 各工程はJSON Schema strict出力を利用。

## 8. データ保護・保存

- APIキーはGitHub Actions Secretsの `OPENAI_API_KEY` から渡す。秘密値をソース・文書に記載しない。
- ブックマークはブラウザの `localStorage` に保存され、端末・ブラウザ間同期はない。
- 問い合わせフォームはFormspreeへ送信する。問い合わせ内容は静的サイトのJSONへ保存されない。
- Actionsで生成する `updates.json` と `laws.json` はPages artifactに含まれるが、通常のmainブランチへコミットされない。
