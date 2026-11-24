
# DECISIONS
# 設計変更・判断履歴

## D-001 Blenderアドオンへの統合

決定日: 2026-09-28
状態: 変更あり（D-005で管理GUIのみ例外）

### 旧仕様
- Windows向け資料管理GUIを開発
- Blenderアドオンと連携する
- 二つのアプリケーションを使用する

### 現行仕様
- Blenderアドオン単体で実装する
- 画像管理・資料管理・表示を統合する
- 独立Windows GUIは開発対象から除外する
- 将来予定にも独立GUIは含めない

### 変更の影響
- システム構成
- UI設計
- ディレクトリ構成
- 最終成果物の範囲

### 注意
卒業制作企画書v1の二本立て構成は旧仕様。
今後の開発では現行仕様を使用する。


## D-002 Blender標準ウィンドウの採用

確認日: 2026-11-10
状態: 採用・Phase 2-A動作確認済み

### 決定事項
- Blender標準の別ウィンドウを使用する
- 画像エディターを表示領域として利用する
- Blender Timelineとの直接同期を維持する
- 外部GUIライブラリの導入を前提としない

### 今後の検証
- ウィンドウの生成・再利用
- 表示先の識別
- 画像と指示文の同時表示
- ウィンドウを閉じた場合の処理


## D-003 既存データモデルの維持

状態: 採用

### 決定事項
- Project
- ImageAsset
- Cut
- ReferenceItem

上記4要素を中心にデータを管理する。

基本構造:
UI → Operator → Manager → Data

表示方式の変更によって、
資料データ構造を不必要に変更しない。


## D-004 開発ログ運用の採用

決定日: 2026-11-10
状態: 採用

### 記録ファイル
- CURRENT_SPEC.md
- DECISIONS.md
- DEVELOPMENT_LOG.md

### 運用ルール
1. 実装前に現行仕様を確認する
2. 直前の作業結果を確認する
3. 実装前チェックをログへ記録する
4. 実装と動作テストを行う
5. 実装結果をログへ記録する
6. 仕様変更時は判断履歴も更新する
7. 次の実装直前にも再度確認・更新する

### 原則
- 未確認の機能を完成済みと記録しない
- 古い仕様を無断で復活させない
- 仕様変更を推測だけで確定しない
- GitHubのコードと記録を照合する


## D-005 PySide6管理GUIの採用

決定日: 2026-11-11
状態: 採用・Manager GUI実機確認済み

### 変更点
- D-001の「独立したWindows GUIを作らない」判断を、管理UIに限って変更する。
- Blender側は制作資料データ、Timeline同期、独立ビュアーを引き続き担当する。
- 管理UIはPySide6の独立したPythonプロセスとして起動する。
- 管理UIはbpyを直接扱わず、ローカルJSONメッセージを介してBlender側へ操作を依頼する。
- Blenderデータの変更処理はBlenderメインスレッドで実行する。
- Blenderアドオン自体は残し、Qtは外部Pythonにだけ導入する。

### 理由
- BlenderのWorkspace追加・別ウィンドウ生成では、week3の専用GUIを再現できなかった。
- 左＝登録領域、右＝2列画像プールの独立した管理画面が必要。

### 制約
- 外部Python環境にPySide6のインストールが必要。
- .blend切り替え後はGUIを閉じて再接続する。
- Phase 2-Aの独立リファレンスビュアーの方式は変更しない。

## D-006 Qt内Viewer/Manager画面切替

決定日: 2026-11-17
状態: 採用・V-1実機検証待ち

- Viewerと既存Managerは同一PySide6ウィンドウで切替える。
- 編集はManager側のみで行う。Viewerは読み取り専用。
- Qt Managerが一元的にJSON通信・状態管理し、ViewerはそのSnapshotを参照する。
- 既存Blender標準ビュアーは新Viewer完成まで削除しない。
- カメラ重畳はBlender側機能として別工程で実装する。


## D-006 Viewerライブ状態通知チャネル

決定日：2026-11-17
状態：採用・Phase V-3実機検証待ち

- Blender timerが最新スナップショットをstate/latest.jsonへアトミックに発行する。
- データ変更時のみ更新し、Qt Viewerだけがライブ通知で表示を更新する。
- Managerの資料編集UIをフレーム変更で再描画しない。
- 既存JSON要求/応答チャネルとBlender標準ビュアーを維持する。
- Blenderのカメラ重畳接続はV-4へ分離。


## Phase R: package separation

Adopt the responsibility-based package layout described in CURRENT_SPEC.md. Preserve runtime behavior and JSON format. Keep legacy viewer retirement separate.


## R-7.1 — Qt session shutdown

Qt process exit disables camera overlay for all Scenes and removes only AnimRef-owned slots, including orphaned slots. Opacity and project data are preserved. Reopening Qt starts with overlay OFF. Mock and Blender verification pending.

## Phase V-5.2 (2026-11-25 JST)

旧Image Editorの画像を上書きしない。旧Viewer登録を停止し、データモデル、JSON、IPC、カメラ重畳およびR-7.1終了処理を維持する。

## Phase V-5.3 (2026-11-25 JST)

旧Viewerの登録停止後、未使用の旧Viewerソースと表示専用関数を撤去。画像登録、資料解決、JSON、IPC、カメラ重畳は維持する。
