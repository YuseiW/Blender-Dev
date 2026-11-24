
# CURRENT_SPEC
# Blender Animation Reference Tool

最終更新: 2026-11-10
対象: YuseiW/Blender-Dev
確認コミット: eec9c644
開発段階: Phase 2-A完了 / PySide6管理UI-1実装・実機検証待ち

## 1. 研究目的

Blenderを利用したアニメーション制作において、
絵コンテ・レイアウト・原画を現在のフレームと
対応付け、資料参照作業の負担を軽減する。

## 2. 現行システム構成

- Blenderアドオン＋PySide6管理GUI（外部Pythonプロセス）で実装する。
- 管理GUIのみ独立したPySide6ウィンドウで提供する。
- 画像・資料データはBlender内で保持し、管理GUIが操作を送信する。
- リファレンスビュアーにはBlender標準の
  別ウィンドウを利用する。
- 開発言語はPython（Blender API）。

※ D-005により、資料管理UIについて外部GUI方式を採用した。

## 3. データ構造

### Project
- プロジェクト名
- FPS（基本24fps）
- 画像プール
- 複数のCut
- 保存先

### ImageAsset
- UID
- 画像名
- ファイルパス

### Cut
- UID
- カット名
- Timeline開始フレーム
- 絵コンテ一覧
- レイアウト一覧
- 原画一覧

### ReferenceItem
- UID
- 参照画像ID
- 表示フレーム数
- 自由記述による指示

## 4. 実装済み機能

- 複数画像のインポート
- Image Pool
- カット追加・削除
- 資料登録・削除・並び替え
- 絵コンテ・レイアウト・原画の切り替え
- 表示フレーム数の設定
- 指示文の入力
- JSON形式でのプロジェクト保存・読み込み
- Timeline手動同期
- Timeline自動同期
- カット・カテゴリ変更時の表示同期
- 対応資料がない場合の画像表示解除
- JSONデータ検証
- 読み込み失敗時のロールバック

Phase 1の自動スモークテスト6項目成功。
UI最終確認もユーザー報告では全項目成功。

## 5. Phase 2：独立ビュアー

### 実装目標

Blenderの別ウィンドウに、現在フレームに
対応する制作資料を表示する。

### 必要機能

- Blender標準ウィンドウの生成
- ビュアーの重複起動防止
- 専用表示先の管理
- 現在フレームとの同期
- カット・カテゴリ切り替えとの同期
- 画像と指示文の同時表示
- 対応資料なし・画像欠損時の表示
- ウィンドウを閉じた場合の安全な処理

### 後続の検討事項

- カメラビュー上への半透明画像表示
- 画像プールのUI改善
- サムネイル表示
- ドラッグ＆ドロップ登録
- 登録済み画像の差し替え

※ 後続項目の優先順位と必須範囲は未確定。

### UI-1 画面構成

- 左: 資料登録領域 / 右: 画像プール（ユーザー確定）。
- PySide6による独立した資料管理GUIを利用する。
- UI-1は2列サムネイルと登録順一覧の初期GUI。
- サムネイル・属性色の帯表示・登録先へのD&Dを試作済み。
- UI-1 PySide6方式はユーザー実機確認済み（D&D取り込み・並べ替え・上書き保存・自動スクロール）。

## 6. 現在の制約

- 専用ビュアーが開いている場合はそのImage Editorだけを同期する。
- ビュアーがない場合は互換性のため全Image Editorを同期する。
- JSONには一部のUI選択状態を保存していない。
- Windowsコンソールで日本語が文字化けする。
- chcp 65001は環境でフリーズが発生したため
  使用しない。

## 7. 開発方針

- 既存データ構造を可能な限り維持する。
- UI / Operator / Manager / Dataを分離する。
- 仕様変更はDECISIONS.mdに記録する。
- 実装前後にDEVELOPMENT_LOG.mdを更新する。
- 実装済みと動作確認済みを区別する。
- 古い企画書より現行仕様を優先する。


### UI-1 PySide6管理GUI（2026-11-11）
- 左：絵コンテ／レイアウト／原画の登録資料。
- 右：2列の画像プール、サムネイル、登録済みカテゴリの色帯。
- 選択して追加／画像を左へドラッグして登録。
- カット追加・削除、表示尺・指示文編集、並べ替え。
- JSON保存／読み込みは既存Blender処理を利用。
- 通信：一時ディレクトリ内のJSON要求／応答、Blender timerで処理。
- 状態：Manager UIはユーザー実機確認済み。

### Phase V-1：Viewer/Manager同一ウィンドウ切替

- V-0: Blenderカメラ背景画像の前面表示、不透明度変更はユーザー実機確認済み（POC）。本体への組み込みはV-4で実施。
- V-1: PySide6のQStackedWidgetで閲覧画面と既存Manager画面を切替。Managerの登録・保存・D&D等は維持。
- Viewerは読み取り専用・現在のSnapshotからプレビュー表示。画面切替時と「更新」でBlender最新状態を取得。
- Timelineに対する継続的な自動更新・表示設定トグル・カメラ重畳との接続はV-3/V-4の予定。
- 状態: コード準備済み。Blender/Windows実機での画面切替テスト待ち。

### Phase V-2：Viewerの基本表示・操作性

- Qt Viewerの画像表示をQGraphicsViewで実装し、ホイールズーム、ドラッグパン、全体表示、100%表示を提供。
- 原画・レイアウト・絵コンテ切替を継続し、現在フレームの登録資料をカテゴリカラーで強調する。
- 資料一覧の構成が変わらない更新では一覧を作り直さず、現在資料が切り替わるときだけ該当行へスクロールする。
- Viewerは閲覧専用。資料登録・編集・JSON保存は既存Managerが担当。
- カメラ重畳と自動同期の操作部品は、まだ無効（V-3/V-4で接続）。
- Phase V-1の画面切替はユーザー実機で動作成功（2026-11-17）。
- Phase V-2のWindows/PySide6実機動作は適用後に確認。

### Phase V-3：Timeline継続同期（2026-11-17）

- Phase V-2の6項目はユーザーがWindows/Blender上で全件成功を報告した。
- Blender側timerでProjectスナップショットを定期検査し、変更時のみ `state/latest.json` にアトミック書き込みする。
- Qt Viewerは表示中のみ通知ファイルを監視し、資料画像・指示文・強調表示を更新する。
- Manager入力画面は自動フレーム更新で再描画しない。復帰時に資料データが変更された場合のみ再描画する。
- Viewer左下の自動同期ON/OFFを接続し、OFF中は同Scene・Cut・カテゴリの最後の表示資料をUIDで保持する（資料順変更に対しても安定）。
- OFF中にカテゴリ・Cut・Sceneが変わるか、手動更新した場合は現在のBlenderフレームを採用する。
- 対応する旧Blender標準ビュアーは維持。カメラ重畳の統合はPhase V-4に残す。
- Phase V-3の実機検証は適用後に行う。

### Phase V-3.1：同期復旧とViewerカット切替（2026-11-17）
- V-3のライブ通知だけに依存したViewerを改善。通知が停止した場合、既存のsnapshot要求で現在Scene/Frame/Cutを再取得する。
- 自動更新ではManager編集欄を描画し直さず、Viewerだけを更新する。
- Viewer右側にカット選択ComboBoxを追加。Blenderのselect_cut要求を利用する。
- 通信中のViewer操作はスナップショット応答後に処理する。
- 実機検証：未確認（Python契約/回帰試験のみPASS）。

### Phase V-3.2：Qt同期制御とNパネル整理（2026-11-17）
- 3D ViewのAnimRef Nパネルは「AnimRefを開く」ボタンのみ。登録/編集はQt Manager、表示制御はQt Viewer。
- auto_syncの真値はScene.animref_project.auto_sync（Blender側）に一本化。Qt側の操作を既存set_auto_sync要求へ送信。
- 通信中の自動同期操作は最後の要求をキューに保持し、応答後に送信する。応答前のライブ状態でチェック表示を巻き戻さない。
- 旧Image Editorビュアーは回帰試験完了まで維持。V-5で最終整理する。
- Blender 5.2実機検証は未実施。

### Phase V-4：カメラ重畳のQt Viewer統合（2026-11-17）

- カメラ背景画像のFRONT表示（Blender 5.2でPoC実機成功）を利用。
- Viewerからカメラ重畳ON/OFF、不透明度0〜100%を操作する。初期設定はOFF・50%。
- QtからBlenderへのJSON要求／応答を再利用する。設定値はSceneのBlenderプロパティに保持し、AnimRef ProjectのJSON保存形式は変更しない。
- 自動同期ON: カメラ重畳もフレーム・カット・カテゴリに追従。OFF: 同じカット・カテゴリ・カメラで最後の画像を維持。明示更新や選択変更では更新。
- 既存カメラ背景画像は削除・変更しない。AnimRefの所有タグを付けたレイヤーだけを解除し、元の背景表示設定を復元する。
- カメラビューでの位置合わせはFIT（縦横比維持）、最終レンダリングへは含めない。
- 旧3D Nパネルは起動ボタンのみ。旧Blender Image EditorビュアーはV-5まで残す。
- 状態: ソース契約／Blender模擬試験／IPC模擬試験済み。Windows/Blender 5.2実機は未検証。


## Phase R — package layout (2026-11-25 JST)

- R-1 through R-5: user reported successful local checks. Exact per-test evidence not recorded.
- `core/`: properties, utils; `storage/`: project_io, validation; `managers/`: six manager modules; `ipc/`: manager_ipc; `qt/`: external PySide6 Viewer and Manager.
- `operators/` and `ui/` remain Blender-side. The root `__init__.py` remains the addon entry point.
- Qt runs in an external Python process; shared IPC is imported without loading the Blender addon entry point.
- No intended changes to UI, data model, JSON format or communication protocol in Phase R.
- Legacy Image Editor viewer retirement is separate; its acceptance tests are pending, not PASS.
- R-6: test infrastructure repair; local regression and Blender integration results pending.


## R-7.1 — Qt session shutdown

Qt process exit disables camera overlay for all Scenes and removes only AnimRef-owned slots, including orphaned slots. Opacity and project data are preserved. Reopening Qt starts with overlay OFF. Mock and Blender verification pending.

## Phase V-5.2 (2026-11-25 JST)

旧Image Editorへの自動・手動画像同期を廃止。Qt Viewerとカメラ重畳を表示経路とする。旧Viewer Operator/Panelの登録を停止し、ファイル削除はV-5.3へ分離。sync_reference_displayは資料解決のみ（OKは画像表示成功を意味しない）。

## Phase V-5.3 (2026-11-25 JST)

V-5.2の実機成功はユーザー報告。旧Image Editor Viewerの3モジュールと旧表示専用4関数を削除する。Qt Viewerとカメラ重畳を維持。互換用の資料解決関数と手動確認Operatorは維持する。
