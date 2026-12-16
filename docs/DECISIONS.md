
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

## Phase F-1.1 (2026-12-14 JST)

F-1.1では共有Projectへの移行を行わない。Scene誤適用を防ぎ、元Sceneの資料と保存先を保持する。新規Sceneの空状態は正常な独立データとして扱う。

## Phase F-1（2026-12-16 JST）

2026-12-14 の Scene 単位で Project を切り替える判断を廃止した。F-1 では専用マーカーと fake user を持つ Blender Text の Project RNA を .blend に保存する。Scene に残る旧 RNA は移行元のバックアップとして保持し、内容の異なる旧 Project が複数ある場合は安全に中止する。この方式は Blender 5.2.1 background で登録、移行、保存、再読込を確認した。

Project トークンは .blend を開いている間の識別子とし、JSON 読込成功または別 .blend への切替で更新する。IPC の状態番号で古い Snapshot の適用を防ぎ、共通の資料解決を Viewer とカメラ重畳に使用する。従来の JSON 保存形式と、Camera データを共有するウィンドウの制約は維持する。

## Phase F-2（2026-12-16 JST）

画像プール削除を既存 IPC に追加する。UI の行番号は並びや更新で変わるため、削除対象には画像アセット UID を使い、F-1 の Project トークンで適用先を照合する。Blender 側の Image Manager が全カット・全カテゴリを検証し、参照中の対象が一枚でもある場合は一括処理を中止する。これにより選択の一部だけが消えることと、登録資料の参照切れを防ぐ。

操作は画像プールの RNA コレクションを対象とする。ディスク上のファイルや Blender の Image データブロックはユーザーの他の用途と共有され得るため、保持する。Qt には最新 Snapshot と拒否時の参照情報を返す。削除だけの更新は画像プールに適用し、未適用の表示尺・指示文を保持する。

## Phase F-3（2026-12-16 JST）

新規作成は F-1 の Text データブロック方式を再利用する。既定値を持つ新しいストアを準備し、初期化と AnimRef 所有重畳の解除が成功してから、Active Project とトークンを切り替える。失敗時は準備中のストアを除去して旧 Project を維持し、重畳を解除し始めていた場合は旧表示の復元を試みる。旧 Scene のバックアップは移行時の状態で保持する。

JSON へ出力する内容のハッシュを保存・読込時の比較情報として Project RNA に保持する。JSON の項目は追加しない。未適用の尺・指示文は既存の保存処理で取り込み、JSON は同一ディレクトリの一時ファイルから置換する。保存終了を確認してから新規作成を送信し、Project トークンと JSON 内容のハッシュの両方で、確認後の切替や編集を検出する。

## Phase F-4（2026-12-16 JST）

既存の Qt ページ切替機構で、ウィジェット構築時のみ Viewer を選ぶ。初回 Snapshot は構築後に通常の読み取り要求として送信し、最初の応答を得るまでページ切替や補完ポーリングから追加要求を出さない。接続エラーは表示中の Viewer にも伝え、更新ボタンで初回取得を再試行できる。接続後は従来の Snapshot とライブ通知を使用し、表示ページを指定する情報は Project や JSON に保存しない。

## Phase F-5（2026-12-16 JST）

一括登録は一つの IPC 編集にまとめる。Qt はドラッグ開始時の Project・Cut・カテゴリ・資料順を保持し、リスト上の挿入位置を送る。Blender 側も同じ条件を検証し、画像プール順で未登録分を追加する。途中で失敗した場合は追加した行を取り除き、既存の順序と選択インデックスを復元する。次の Undo / Redo では、この一括処理を成功した一件の編集として扱える。今回、履歴管理は追加しない。

画像プールと登録資料の選択・表示位置をリスト項目の UID と画面上のオフセットで管理する。同一 Project の更新では残存項目を再利用し、表示に使う情報だけを比較して変更箇所を更新する。登録資料の未適用入力は同じ対象 UID に紐付け、別操作の Snapshot で上書きしない。保存・適用時には編集開始時の尺と指示文も照合する。

## Phase F-6（2026-12-16 JST）

Blender 側に編集データの前後 Snapshot を持つ。JSON と共通の Cut・資料の変換処理を使い、画像パスには現在の RNA 値を保持する。履歴の隣接する編集は同じ境界の Snapshot を共有する。上限は 50 件とし、画像ピクセルや Blender オブジェクトは含めない。IPC の共通入口と、既存の直接実行可能な Blender 編集 Operator を同じ履歴に接続する。

復元は F-3 の Text ストア準備機構を再利用する。別ストアで資料の復元と現在の保存先・保存済み比較情報・同期設定・選択の引き継ぎを終え、成功後にストアと履歴位置を切り替える。Undo / Redo 自体では Project トークンを維持する。選択は生存 UID を優先し、見つからなければ有効な位置へ補正する。F-3 の JSON 比較で、保存内容へ戻った場合は未保存表示を解除する。

履歴位置は単調増加する番号で照合する。Blender 本体の Undo / Redo 通知時は履歴を無効化し、その他の外部編集は現在のストア識別子と資料 Snapshot の比較で検出する。Qt の終了時は履歴を消去しない。JSON 読込・新規作成・別 .blend への切替で初期化する。履歴は Qt 側に複製しない。
