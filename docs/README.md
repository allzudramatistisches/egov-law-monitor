# LIBRA 技術・運用ドキュメント

本ディレクトリは、LIBRAの初期構築期間における現行構成を記録する。

## 基準点

- 調査日：2026-12-20（JST）
- 対象ブランチ：`main`
- 基準コミット：`252bd679b526214841aaf668c28a061362fbc18e`
- サービス表示バージョン：初期構築中のため `1.0.0` を継続
- 正式公開・バージョン更新は運営者の明示的な承認後に行う。

## 文書一覧

| 文書 | 内容 |
|---|---|
| [architecture.md](architecture.md) | システム全体構成、画面、処理系統 |
| [data-specification.md](data-specification.md) | データファイル、主要フィールド、API連携 |
| [operations-runbook.md](operations-runbook.md) | GitHub Actions、定期実行、デプロイ、手動運用 |
| [decision-record.md](decision-record.md) | 設計判断、採用・不採用、PR履歴 |
| [known-issues.md](known-issues.md) | 既知の不整合、未実装、確認・改善事項 |

## 読み方・更新ルール

- 「現行実装」は基準コミットのコードから確認できた事項。
- 「運用方針」はコード外で合意された方針。
- 「要確認」はコードや運用実績から確定できない事項。
- 本文書は初期構築中のスナップショットであり、コード変更に合わせて更新する。
- 仕様変更のたびにバージョン番号を上げない。変更内容は `CHANGELOG.md` の `Unreleased` に記録する。
- APIキー等の秘密情報、個人情報、実運用の認証情報は記載しない。
