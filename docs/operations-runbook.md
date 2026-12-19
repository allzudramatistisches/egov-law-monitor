# LIBRA 運用・デプロイ手順

- 調査日：2026-12-20（JST）
- 基準：main / `252bd679b526214841aaf668c28a061362fbc18e`

## 1. 定期実行

workflow：`.github/workflows/update-and-deploy.yml`

| 実行 | UTC cron | 日本時間 | 処理 |
|---|---|---|---|
| 日次 | `17 18 * * *` | 毎日03:17 | e-Gov更新法令一覧・法令カタログ取得、Pagesデプロイ |
| 週次 | `0 0 * * 3` | 水曜09:00 | 日次取得に加え、WEEKLY生成・アーカイブ保存・デプロイ |

GitHub ActionsのscheduleはUTC基準。workflowのコメントにも日本時間換算が記載されている。

## 2. 日次処理

1. mainをcheckout。
2. Python 3.xをセットアップ。
3. `python scripts/update.py` を実行。
4. e-Gov API v1から当日を含む直近30日分の更新法令一覧を取得。
5. e-Gov API v2から法令カタログ全件をページング取得。
6. `data/updates.json` と `data/laws.json` を作成。
7. Pages artifactを作成し、GitHub Pagesへデプロイ。

更新法令一覧の取得で404は該当日データなしとして扱う。その他のHTTPエラー等は例外として処理を失敗させる。法令カタログはページ単位で最大3回の再試行を行い、失敗時は既存ファイルを保持する。

## 3. 週次記事生成

水曜09:00 JSTのschedule、またはworkflow_dispatchで `generate_weekly=true` を指定した場合に実行。

1. `scripts/weekly_article_pipeline.py` を実行。
2. `data/updates.json` の直近30日分から候補を抽出。直近7日を優先し、改正法令単位で集約して最大40候補とする。
3. 調査工程：Web Searchで公的資料を調査し、最大3件を選定。
4. 執筆工程：調査結果を入力に新聞記事形式で執筆。
5. 独立審査工程：Web Searchを使い法令・日付・条文・出典等を再確認。
6. 既掲載記事との重複を抑制し、記事ID等を付与。
7. 記事が3件未満の場合、pool内の未使用COLUMNで補完を試みる。
8. `data/columns/index.json` を更新し、最大52号を保持。
9. Actions botがdata/columnsをコミット・push。
10. Pages artifactを作成してデプロイ。

候補がない場合はアーカイブを変更せず終了する。poolが空の場合、3記事未満となる可能性がある。poolの自動補充処理は現行workflowにはない。

## 4. 手動実行

GitHub Actionsの「Update law data and deploy site」workflowからRun workflowを選択する。

- `generate_weekly` をfalse：日次データ取得・デプロイのみ。
- `generate_weekly` をtrue：週刊生成も実行。

`weekly_article_pipeline.py` は手動実行時に `FORCE_WEEKLY=true` がなければ週刊生成をスキップする。

## 5. プロンプト比較workflow

workflow：`.github/workflows/libra-prompt-comparison.yml`

- workflow_dispatchのみ。
- `scripts/libra_prompt_comparison.py` を実行。
- 旧・改訂プロンプトの比較でAPI呼出しは正確に2回と定義。
- 結果 `comparison-results.json` をActions artifactとして保存。
- artifact retention：14日。
- 通常のサイト更新・週刊記事公開とは別系統。

## 6. デプロイ・権限

- Pages artifactの対象パスはリポジトリルート（`.`）。
- deploy jobは `github-pages` environmentを利用。
- workflow concurrency groupは `pages`、`cancel-in-progress: true`。
- update jobはcontents write権限を持ち、週刊アーカイブをコミットできる。
- deploy jobはpages writeとid-token writeを利用する。

## 7. Pushトリガーの注意

現行workflowのpush path対象：
- `index.html`
- `apple-touch-icon.png`
- `favicon.svg`
- `scripts/**`
- `data/columns/**`
- `.github/workflows/**`

次のファイルはpush pathに含まれていない：
- `data/site-updates.json`
- `VERSION`
- `CHANGELOG.md`
- `README.md`

このため、例えば `data/site-updates.json` だけを変更しても、現行設定ではpushイベントによるデプロイが起動しない。これらのファイルを単独変更しても確実に公開へ反映されるよう、path filterの見直しが必要。

週刊生成時にActions botが `data/columns/**` をpushすると、push pathにも該当するため、別のworkflow runが起動し得る。現行のconcurrency設定・実行条件を踏まえ、二重実行や不要な再取得が起きていないかログで確認する。

## 8. API費用管理

- DAILY・e-Gov取得はOpenAI APIを呼ばない。
- WEEKLYはOpenAI Responses APIを利用し、調査・執筆・独立審査の3回を実行する構成。
- 調査と審査ではWeb Searchを利用する。
- workflowは `OPENAI_MODEL=gpt-6.2-sol` を指定。
- 現行コードには、月額1,000円を厳密に監視して停止する予算台帳・hard capの実装を確認できていない。過去のv3実証で検討された予算管理機構が現行週刊生成に統合されているとは扱わない。

## 9. 障害時の確認

1. Actions runの失敗箇所とログを確認。
2. e-Gov APIの応答、HTTP status、JSON/XML parseエラーを確認。
3. `OPENAI_API_KEY` の設定とAPI応答を確認。秘密値はログへ出さない。
4. OpenAI Responses APIのstatusがcompletedか、output_textが存在するか確認。
5. `data/columns/index.json` のJSON妥当性と記事数を確認。
6. Pages artifactに `updates.json` と `laws.json` が含まれるか確認。
7. 公開画面でDAILY、WEEKLY、施行予定、法令検索を確認。

## 10. 運用上の注意

- 週刊記事の生成テストはAPI費用を発生させる。通常のpushや日次処理で週刊生成が起動しないことを確認する。
- v1.0.0は初期構築中の表示であり、機能追加だけで更新しない。
- PRのマージはバージョン更新を意味しない。
- 変更後はActionsログだけでなく、実際のモバイル画面も確認する。
