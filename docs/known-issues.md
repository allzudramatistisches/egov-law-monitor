# LIBRA 既知の不整合・改善候補

- 調査日：2026-12-20（JST）
- 基準：main / `252bd679b526214841aaf668c28a061362fbc18e`

以下は現行コード・設定から確認できた事項。すべてが直ちに障害という意味ではなく、仕様整合・運用安定性の観点で記録する。

## 1. READMEの取得期間が実装と不一致

- README：実行日を含む直近15日分と記載。
- `scripts/update.py`：今日から29日前までの30日分を取得。
- DAILYの期間フィルター既定値も直近30日。
- 対応：READMEを現行実装に合わせる。

## 2. 週刊3本の保証がない

- 調査工程の選定上限は3件。
- 3件未満の場合、poolから未使用COLUMN記事を補完する。
- `data/columns/pool.json` は `minimum_stock: 15` だが、`columns: []`。
- 現行workflowにpoolを調査・補充する処理はない。
- 対応：最低3本を保証するのか、重要記事が少ない週は少数掲載を許容するのかを運用方針として確定する。補充するなら調査・審査済みストックを管理する別工程が必要。

## 3. API予算のhard capを現行週刊生成で確認できない

- 現行週刊スクリプトは調査・執筆・審査でResponses APIを3回呼び出す。
- 調査・審査はWeb Searchを利用する。
- 各呼出しはreasoning effort high、max_output_tokens 16000。
- 現行リポジトリには月額予算台帳、費用上限での自動停止を実装したコードを確認できない。
- 過去のv3実証時の費用管理案が現行本番パイプラインに組み込まれているとは扱わない。
- 対応：API usageを工程別に保存し、月額上限・実行上限・失敗時再試行を管理する。

## 4. push path filterから一部データ・管理ファイルが漏れている

現行workflowは次のファイル変更をpushトリガーに含めない：
- `data/site-updates.json`
- `VERSION`
- `CHANGELOG.md`
- `README.md`

特にsite-updates.json単独変更はホーム画面への反映が遅れる可能性がある。対応：必要なファイルをpush pathに追加するか、手動デプロイ手順を明記する。

## 5. weekly archive pushによるworkflow再起動

週次生成workflowは `data/columns/**` をコミット・pushする。一方、同じパスはworkflowのpushトリガーにも含まれる。週次生成後のpushで別runが起動し、追加の日次取得・デプロイが発生し得る。concurrency設定で競合を制御しているが、ログで実際の挙動を確認する。

## 6. 旧スクリプトが残存

`scripts/weekly_column.py` は現行workflowから参照されていない。旧形式の生成処理と現行の3段階パイプラインが併存するため、誤実行・仕様混同の原因になり得る。削除またはlegacyとして明示する判断が必要。

## 7. v3デモと本番パイプラインの区別

PR #4で5段階デモを導入した履歴があるが、現行mainには `libra_v3_demo.py` と専用workflowが存在しない。現行の週刊生成は `weekly_article_pipeline.py` の3段階。v3を本番実装済みと説明しない。

## 8. 記事データのスキーマ互換

`index.html` は新形式（lead/body/ending）と旧形式（overview/background/legal_effect/local_government_impact等）の双方を描画する分岐を持つ。アーカイブ内に異なる世代のデータが混在するため、スキーマのバージョン管理または移行方針が必要。

## 9. 公開リポジトリ内のZIPファイル

ルートに `egov-law-monitor-private.zip` が存在する。ファイル名だけでは内容・公開意図を判断できない。公開リポジトリに置いて問題のない内容か、運営者が確認すること。秘密情報が含まれると断定するものではない。

## 10. VERSION表示の表記揺れ

ユーザー指定は `v.1.0.0` の継続。現行HTMLのメニューは `ver.1.0.0`、フッターは `LIBRA ver.1.0.0` と表示する。数値自体はVERSIONから読み込む。表記をどちらに統一するか、次回UI調整時に確認する。

## 11. 直近の実データ状態

2026-12-20時点のmain上で確認できた値：
- `data/columns/index.json` の `updated_at`：2026-12-18T07:00:00+09:00
- 最新号ID：2026-12-17
- 最新号の記事数：3件
- `data/columns/pool.json`：columns空
- `data/site-updates.json`：2026-12-20付の更新記録2件
- main上の `data/updates.json` は空の初期プレースホルダー。実際の公開デプロイ時にはActionsが再生成する設計。
- main上に `data/laws.json` は存在しない。Actions実行時生成のデプロイ用データ。

## 12. 優先順位案

### 高
1. READMEの取得期間を30日に修正。
2. site-updates.json単独更新時のデプロイ経路を確保。
3. 週刊API費用の工程別記録・月額上限管理を確認・実装。
4. 週刊3本の目標とpool運用の仕様を確定。

### 中
5. 旧weekly_column.pyの整理。
6. 記事JSONスキーマの統一。
7. workflow自己起動の挙動確認。
8. VERSION表記の統一。

### 運営者確認
9. 公開リポジトリ内ZIPの公開意図・内容を確認。
