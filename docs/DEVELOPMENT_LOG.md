## 2026-11-11
### UI-1 / PySide6独立GUIへの設計変更

状態: 実装コード作成済み・Blender実機テスト待ち

- ユーザー合意により、管理GUIのみ外部Python＋PySide6構成へ変更。
- 従来のWorkspace追加・Blender別ウィンドウ方式は不採用。
- 左側: 資料登録順・カテゴリ・表示尺・指示文。
- 右側: 2列画像サムネイルのプール、カテゴリ色帯。
- JSONリクエスト／レスポンスをBlenderのtimerで処理。
- 旧UI-1のOperatorとPanelを登録解除（ファイルは保管）。
- Phase 2-A独立ビュアー、保存モデルは変更しない。
- GitHubへ未Push、Blender 5.2上の動作は未確認。

---

## 2026-11-11
### UI-1 / 独立ウィンドウへの設計修正

状態: 修正コード準備・Blender実機での再検証待ち

- 発見: 前回のUI-1はWorkspaceを追加する方式だった
- ユーザー要件: メインBlender画面とは独立した別ウィンドウ
- 修正: bpy.ops.wm.window_new_main()を使用
- 画面: 左＝資料登録 / 右＝画像プール
- 既存ワークスペースの自動削除は行わない
- 既存ビュアー、JSON、データモデルは変更しない
- 実機テスト: 未実施

---

## 2026-11-11
### UI-1 / 管理ワークスペースと左右2領域の実装

状態: コード準備・Blender動作未確認
確認コードコミット: 50a29a3（Phase 2-A完了時点）

#### 仕様確認
- week3の登録画面ラフ: 確認済み
- 左右配置: 左が登録領域、右が画像プール（ユーザー確定）
- docs/CURRENT_SPEC.md / DECISIONS.md / DEVELOPMENT_LOG.md: 照合済み
- UI_SPEC_DRAFT.md: ベースとして参照

#### 実装範囲
- Blender標準Workspaceを複製し、AnimRef Managerを作る
- 左はProperties/Sceneで資料登録パネルを表示
- 右はProperties/Renderで画像プールのリストを表示
- 既存Operator、UIListを再利用
- 元のLayout、専用ビュアー、Projectデータモデルを維持

#### 変更ファイル
- ui/manager_panels.py（新規）
- operators/manager_workspace.py（新規）
- ui/__init__.py
- operators/__init__.py
- ui/main_panel.py
- docs/UI1_SETUP.md（新規）

#### 今回は未実装
- 画像サムネイル／属性色／D&D／通常操作画面の再構築

#### 動作確認
- Python構文検査: PASS
- 既存ファイルの安全な差分挿入: ローカルテスト済み
- Blender実機テスト: 未実施

#### 次の作業
- Blender上でUI-1の操作確認
- 合格後にUI-2のサムネイルと色表示へ進む

---


## 2026-11-10
### Phase 2-A / Step 4-4 実装結果

状態: 完了（ユーザー動作確認）
GitHub照合基準: 56a00f0
Step 4-4のコードPush: 未確認

#### 実装内容
- Blender形式の画像パスの解決
- 画像欠損時の安全な表示解除
- 読み込み失敗時のエラー処理
- 元画像復元後の表示回復
- ビュアーのImage Editor復旧
- 復旧時のウィンドウ重複防止

#### 動作テスト
[PASS] 正常画像の表示
[PASS] 画像リネーム時の表示解除
[PASS] 画像復元後の再表示
[PASS] 不正パスへの耐性
[PASS] エディター変更後の復旧
[PASS] ウィンドウ重複防止
[PASS] 通常Image Editorへの非干渉
[PASS] 複数Sceneの同期維持

結果: 全8項目成功

### Phase 2-A / Step 4-5 実装前チェック

状態: 総合回帰テスト準備完了・未実施

#### 仕様確認
- CURRENT_SPEC.md: 確認済み
- DECISIONS.md: 確認済み
- DEVELOPMENT_LOG.md: 確認済み

#### 検証対象
- Phase 1の主要機能
- JSON保存・読み込み・検証
- Timeline同期
- 専用ビュアー
- 作画・演出指示の表示
- 複数Scene
- ファイル切替
- 画像欠損と復旧
- 既存UIへの非干渉

#### 変更方針
新機能を追加せず、既存機能の回帰を検証する。
問題が見つかった場合のみ修正を行う。

#### 完了条件
- 自動スモークテスト全項目成功
- 統合操作テスト全項目成功
- 重大な未解決不具合なし
- GitHubにコードとログを反映

## 2026-11-10
### Phase 2-A / Step 4-3 実装結果

状態: 完了（ユーザー動作確認）
確認コミット: 56a00f0

#### 実装内容
- 複数Sceneでの表示対象判定
- 表示対象外Sceneからの同期要求を拒否
- 既存ビュアーの表示Scene切り替え
- Scene切り替え時の古い画像の解除
- ビュアーパネルへのScene名表示

#### 動作テスト
[PASS] Scene Aの資料表示
[PASS] Scene Bからの表示上書き防止
[PASS] Scene Bへの表示対象切り替え
[PASS] Scene Aからの表示上書き防止
[PASS] 資料なしSceneで古い画像を解除
[PASS] ビュアーの重複起動防止
[PASS] 単一Sceneでの従来動作
[PASS] 通常Image Editorへの非干渉

結果: 全8項目成功

### Phase 2-A / Step 4-4 実装前チェック

状態: 着手前・テスト未実施
確認コミット: 56a00f0

#### 仕様確認
- CURRENT_SPEC.md: 確認済み
- DECISIONS.md: 確認済み
- DEVELOPMENT_LOG.md: 確認済み

#### 今回の目標
- 画像ファイル欠損時の安全な表示解除
- 読み込み失敗時の安全な復帰
- 不正な画像パスへの耐性
- ビュアーの表示領域の復旧
- 既存機能への非干渉

#### 変更対象
- image_manager.py
- viewer_manager.py

#### 変更対象外
- Projectデータモデル
- JSON保存形式
- Timelineのフレーム範囲計算
- 複数Sceneの同期ルール

#### 完了条件
- 欠損画像を表示し続けない
- 不正な画像パスで同期処理が停止しない
- ファイル復元後に画像を再表示できる
- ビュアーのエディター変更から復旧できる
- 通常Image Editorへ影響しない

### Phase 2-A 実装状況

- Blender標準の別ウィンドウ生成: 動作確認済み
- 専用ビュアーへの画像同期: 動作確認済み
- 指示文とフレーム情報の表示: 動作確認済み
- アドオン再有効化後のビュアー識別: 動作確認済み
- .blendファイル切替: 動作確認済み
- 複数Sceneの表示対象分離: 実装中
## 2026-11-10
### Phase 2-A / Step 4-2 実装結果

状態: 完了（ユーザー動作確認）

#### 検証内容
[PASS] test_A.blendの資料表示
[PASS] test_B.blendへの切り替え
[PASS] ファイル間で資料が混在しない
[PASS] ビュアーの重複起動防止
[PASS] test_A.blendへの復帰
[PASS] Timeline同期と既存Image Editorの動作

結果: 全6項目成功

#### 判断
- 現行方式でファイル切替は正常動作
- load_postによる復旧処理は追加しない
- 不必要なウィンドウ再生成処理を避ける

### Phase 2-A / Step 4-3 実装前チェック

状態: 実装開始・動作未確認

#### 仕様確認
- CURRENT_SPEC.md: 確認済み
- DECISIONS.md: 確認済み
- DEVELOPMENT_LOG.md: 確認済み

#### GitHub
確認コミット: 7e9494f
Step 2以降のローカル変更: 未Push

#### 今回の目標
- 複数Sceneを安全に扱う
- 別Sceneによるビュアーの上書きを防止
- 表示Scene変更時に古い画像を残さない
- 既存のTimeline同期を維持する

#### 変更予定ファイル
- timeline_manager.py
- image_manager.py
- viewer_manager.py

#### 変更対象外
- properties.py
- project_io.py
- JSON形式
- ReferenceItemのフレーム計算

#### 完了条件
- Scene AとBを区別できる
- 他Sceneのフレーム更新で表示が変わらない
- 表示対象Sceneを切り替えられる
- 資料がないSceneで古い画像が残らない
- 単一Sceneでも従来どおり動作する

## 2026-11-10
### Phase 2-A / Step 4-1 実装結果

状態: 完了（ユーザー動作確認）

#### 変更内容
- ビュアー識別方法をScreen属性へ変更
- Pythonグローバル変数への依存を削減
- ビュアーの重複起動防止
- Image Editorの消失状態を検出

#### 動作テスト
[PASS] ビュアーの新規生成
[PASS] 重複起動防止
[PASS] 画像・指示文・Timeline同期
[PASS] ウィンドウを閉じて再生成
[PASS] アドオン再有効化後の認識
[PASS] Image Editor変更時の重複防止

結果: 全6項目成功

#### GitHub
確認コミット: 7e9494f
ローカル変更: 未Push


### Phase 2-A / Step 4-2 実装前チェック

状態: 検証開始・結果未確認

#### 仕様確認
- CURRENT_SPEC.md: 確認済み
- DECISIONS.md: 確認済み
- DEVELOPMENT_LOG.md: 確認済み

#### 目的
Blenderファイル切替時の安定性確認。

#### 検証対象
- 別の.blendファイルを開く
- ビュアーの識別状態
- 画像・指示文の更新
- ファイル間での資料混在
- ビュアーの再起動
- 既存データの保持

#### 今回の方針
先に既存コードの動作を検証する。
問題が確認された部分だけ修正する。

#### 変更しないもの
- Projectデータモデル
- JSON形式
- ReferenceItemのフレーム計算

#### 次の作業
テスト結果に基づいて、
必要ならload_postによる復旧処理を実装する。

### Phase 2-A / Step 4-1 実装前チェック

状態: 修正案提示・動作未確認

#### 仕様確認
- CURRENT_SPEC.md: 確認済み
- DECISIONS.md: 確認済み
- 前回の開発ログ: 確認済み

#### GitHub
- 確認コミット: 7e9494f
- Step 2・3のローカル変更: 未push

#### 目標
- ビュアーの識別情報をScreenに保持
- Pythonモジュールの再読み込みに対応
- 閉じられたウィンドウへの参照を防止
- Image Editorが失われた状態を検出

#### 変更対象
- viewer_manager.py

#### 変更対象外
- データ構造
- JSON保存・読み込み
- Timeline同期の計算
- 指示文表示の処理

#### 完了条件
- ウィンドウ識別が正常
- 重複起動が発生しない
- 従来の同期処理が正常
- 再読み込み後もビュアーを識別

#### 次の作業
Step 4-2:
Blenderファイル切替時の安全性検証

## 2026-11-10
### Phase 2-A / Step 3 実装結果

状態: 完了（ユーザー動作確認）

#### 変更ファイル
- ui/viewer_panel.py（新規）
- ui/__init__.py
- viewer_manager.py

#### 実装内容
- Image Editor専用の情報パネル
- カット名・資料種別の表示
- 現在フレームと資料表示範囲の表示
- 作画・演出指示の表示
- 長い日本語指示文の折り返し
- 資料なし・画像欠損時の情報表示

#### 動作テスト
[PASS] 画像と情報パネルの同時表示
[PASS] カット名・種別・フレーム範囲
[PASS] 指示文の表示
[PASS] フレーム変更による更新
[PASS] カット・カテゴリ変更による更新
[PASS] 長い日本語指示文の折り返し
[PASS] 資料なしフレームの表示
[PASS] 通常Image Editorへの非干渉

結果: 全8項目成功

#### 既知の制約
- ビュアー識別にPython内の一時情報を使用
- Auto Sync OFF時は画像と情報が異なる可能性
- Blenderファイル切替・複数Sceneは未検証
- GitHubへのコード反映は未確認

#### 次の工程
Phase 2-A / Step 4:
ビュアーの安定化

## 2026-11-10
### Phase 2-A / Step 2 実装結果

状態: 完了（ユーザー動作確認）

#### 実装内容
- 専用ビュアーへの画像同期
- 通常Image Editorとの表示先分離
- ビュアー起動直後の現在フレーム同期
- 対応資料がない場合の画像表示解除

#### 動作テスト
[PASS] ビュアー起動時の画像表示
[PASS] Timeline自動同期
[PASS] カット変更時の同期
[PASS] 資料カテゴリ変更時の同期
[PASS] 通常Image Editorへの非干渉
[PASS] 資料なしフレームの画像解除
[PASS] ウィンドウを閉じた後の再起動

結果: 全7項目成功

#### 確認状況
Blender上でユーザーが確認。
GitHubへのStep 2コード反映は未確認。

### Phase 2-A / Step 3 実装前チェック

状態: 未実装

#### 仕様確認
- CURRENT_SPEC.md: 確認済み
- DECISIONS.md: 確認済み
- DEVELOPMENT_LOG.md: 確認済み

#### 目的
独立ビュアーに画像・指示文・資料情報を表示する。

#### 変更予定ファイル
- ui/viewer_panel.py（新規）
- ui/__init__.py
- viewer_manager.py

#### 変更しないファイル
- properties.py
- project_io.py
- timeline_manager.py
- image_manager.py

#### 完了条件
- 現在のカット名と資料種別を表示
- 現在フレームと資料の表示範囲を表示
- 画像に対応する指示文を表示
- 長い指示文を折り返して表示
- フレーム変更時に指示文が切り替わる
- 対応資料なしの場合に適切な情報を表示
- 通常のImage Editorへ影響しない

## 2026-11-10
### Phase 2-A / Step 1 動作確認結果

状態: 完了（ユーザー確認）

- 別ウィンドウ生成: PASS
- Image Editorへの切り替え: PASS
- 重複起動防止: PASS
- 閉じた後の再表示: PASS

原因と修正:
area_dupli() の呼び出しに
'INVOKE_DEFAULT' を指定した。

### Phase 2-A / Step 2 実装前チェック

状態: 未実装・テスト待ち

確認したGitHubコミット: 7e9494f
ローカルの修正: 未push分あり

目的:
専用ビュアーが開いている間は、
そのImage Editorのみを同期対象とする。

変更予定:
- image_manager.py
- viewer_manager.py
- operators/viewer.py

変更しないもの:
- properties.py
- project_io.py
- timeline_manager.py
- JSON形式

完了条件:
- ビュアーに現在の画像が表示される
- 通常のImage Editorを変更しない
- カット・カテゴリ・フレーム変更に追従
- 対応資料なしの場合は画像を解除
- ビュアーを閉じてもエラーにならない

### Phase 2-A / Step 1 不具合調査

確認コミット: 7e9494f
状態: 修正案提示・再テスト待ち

問題:
「ビュアーを開く」を押しても
別ウィンドウが表示されない。

コード上の原因:
screen.area_dupli() を
EXEC_DEFAULTで呼び出していた。

修正:
bpy.ops.screen.area_dupli('INVOKE_DEFAULT')

確認状況:
GitHub上のコードを確認。
Blender上での修正後テストは未実施。

次の作業:
ウィンドウ生成、Image Editorへの変更、
重複起動防止、再起動処理の確認。

## 2026-11-10
### Phase 2-A / Step 1 実装前チェック

状態: 実装開始・動作未確認

#### 仕様確認
- CURRENT_SPEC.md: 確認済み
- DECISIONS.md: 確認済み
- DEVELOPMENT_LOG.md: 確認済み

#### GitHub確認
- main: 1ee89cd
- ローカルの未push変更: 未確認

#### 今回の目標
- Blender標準の別ウィンドウを生成
- 新しいウィンドウをImage Editorにする
- 同一セッションでの重複起動を防止
- 既存のBlender操作を維持する

#### 変更予定ファイル
- viewer_manager.py（新規）
- operators/viewer.py（新規）
- operators/__init__.py（変更）
- ui/main_panel.py（変更）

#### 今回は変更しないもの
- データ構造
- JSON保存形式
- Timeline同期処理

#### 完了条件
- ビュアーを開ける
- 2回押してもウィンドウが増殖しない
- 閉じた後に再度開ける
- 既存のアドオンが正常動作する

# DEVELOPMENT_LOG
# Blender Animation Reference Tool

## 2026-11-10
### Phase 1完了・Phase 2開始前

GitHub確認コミット:
eec9c64459ccddc6c5015021d1abd4186ad18ac0

### 実装済み機能

- 画像インポート
- Image Pool
- カット管理
- 資料登録・削除・並び替え
- 尺・指示文の入力
- JSON保存・読み込み
- Timeline自動同期
- カット・カテゴリ変更時の同期
- 資料なしフレームの表示解除
- データ検証
- 読み込み失敗時のロールバック

### テスト結果

ユーザーがBlender上で実行。

[PASS] テストデータ作成
[PASS] JSON保存
[PASS] JSON読み込み・復元
[PASS] フレーム範囲検索
[PASS] 不正JSONの拒否・状態保持
[PASS] 欠損画像を含むJSONの読込

=== ALL TESTS PASSED ===

UI最終確認：全項目成功（ユーザー報告）

### 既知の問題

1. Windowsコンソールの日本語文字化け
2. chcp 65001実行後にBlenderがフリーズ
3. 全Image Editorが自動同期対象になる

### 未実装

- 専用リファレンスビュアー
- ビュアー専用の表示先管理
- 独立ウィンドウでの指示文表示
- カメラビューへの資料重畳表示
- 画像差し替え

### 次の実装

Phase 2-A:
Blender標準の独立ウィンドウを生成する。

完了条件:
- 別ウィンドウを生成できる
- Image Editorへ切り替えられる
- 既存のBlender操作が正常に動く


---

## 実装前チェック用テンプレート

### 日付：
### 対象機能：

#### 仕様確認
- CURRENT_SPEC.md確認：
- DECISIONS.md確認：
- 前回の開発ログ確認：

#### コード確認
- GitHubコミット：
- ローカルとの差分：
- 既存の関連機能：

#### 今回の作業
- 変更予定ファイル：
- 実装する機能：
- 変更しない機能：

#### 完了条件
- 動作確認項目：
- 想定される問題：

#### 状態
未着手 / 作業中 / 完了 / 保留


---

## 実装後ログ用テンプレート

### 日付：
### 対象機能：

#### 変更ファイル

#### 実装内容

#### 動作テスト
- 成功：
- 失敗：
- 未確認：

#### 発生した問題

#### 対処内容

#### 設計変更の有無

#### Gitコミット

#### 次のタスク

## 2026-11-17
### Phase V-1 / QtのViewerとManager画面統合

実装前確認: Blender Phase2-AのViewer/Timeline同期は動作済み。Qt ManagerのExplorer D&D・並べ替え・上書き保存・自動スクロールはユーザー動作確認済み。
V-0実機確認: カメラ重畳の表示・透明度調整に成功（ユーザー報告）。

変更予定／変更内容:
- qt_manager_app.pyにQStackedWidgetと画面ナビゲーションを追加。
- qt_viewer_page.pyを新規作成。閲覧専用のメイン画像・指示文・登録資料一覧・カテゴリ切替を初期表示。
- Managerの既存UIとIPC、Blender側Bridge、Blender標準ビュアーは維持。

状態: Python構文・ロジックテスト済み／Blender + Windows Qt実機確認待ち。
未実装: V-3継続Timeline同期、V-4カメラ重畳接続、不透明度スライダー操作。

## 2026-11-17
### Phase V-2 / Viewer表示と操作性

実装前: Phase V-1 同一ウィンドウ切替をユーザーが実機で動作確認済み。Blenderカメラ重畳POCも表示・透明度変更に成功。

変更: qt_viewer_page.pyのみ。QGraphicsViewの拡大縮小・パン・全体表示・100%表示、カテゴリ色による現在資料の強調、一覧の無駄な再構築防止、必要時のみ自動スクロール。
維持: 既存Manager GUI、JSON IPC、Blenderアドオンのデータモデル・Timeline同期・標準ビュアー。
未実装: Phase V-3の継続Timeline同期、Phase V-4のカメラ重畳接続。

検証: Python構文・選択ロジック・ズーム境界・更新署名・後方互換の静的テストを実施。Windows実機でのViewer操作は適用後の確認待ち。

## 2026-11-17
### Phase V-3 / Blender Timeline 継続同期

事前確認：V-0カメラ重畳POCの画像表示・透明度、V-1画面統合、V-2表示操作6項目について実機PASS（ユーザー報告）。

変更予定/実装：`qt_viewer_page.py` に停止中の表示フレーム保持と自動同期スイッチ、`qt_manager_app.py` にライブ通知読取とManager非干渉更新、`operators/manager_external.py` に定期状態配信とset_auto_syncコマンドを追加。

通信：既存JSON要求/応答経路を維持し、独立した `state/latest.json` をアトミック更新する。Blender timerからのみbpyにアクセスする。

テスト：Phase V-3の契約テストを実行。実機結果はユーザー確認後追記する。

未対応：Phase V-4のカメラ重畳本体連携。旧標準ビュアー削除判断はV-5まで保留。

## 2026-11-17
### Phase V-3.1 / Viewer同期不具合修正
- ユーザー報告：Phase V-3でTimelineを動かしてもViewerが追従しない。追加要件：Viewerからカットを切替可能にする。
- 点検結果：Qtライブ受信がstate/latest.jsonに依存しており、通知が来ない場合の復旧経路がなかった。原因の特定にはBlender実機ログが必要。
- 修正：snapshotを低頻度で再要求する補完経路、Viewerカット選択、通知経路の表示。
- 検証：通知ファイルが存在しない状態でsnapshotによりフレーム更新可能な模擬試験PASS。V-1/V-2/V-3既存契約テストPASS。
- 実機検証：未実施。ユーザー報告を待つ。

## 2026-11-17
### Phase V-3.2 / 同期操作の一本化と旧UI整理
- V-3.1実機報告：おおむね正常。旧Nパネルの自動同期設定とQtスイッチに優先関係があるように見える。
- 点検：Qt側で通信中に同期スイッチを押すと、送信されずチェック表示を戻す分岐を確認。
- 対処：Qtの同期意図を通信空きまで保留・最終操作へ集約。Blender ACKまたは失敗時に表示を確定。
- 3D View Nパネルは外部AnimRefの起動専用に変更。Reference Editorパネル登録を解除（ファイルは保存）。
- 旧Image Editorビュアーは維持。Python契約試験とV-1/V-2/V-3/V-3.1回帰試験を実施予定。
- Windows + Blender実機での挙動は未実施。

## 2026-11-17 Phase V-4（実機確認待ち）

- ユーザーからV-3.2の6項目すべて成功を確認。
- Blender背景画像方式のPoC（V-0実機成功）をaddonのcamera_overlay_manager.pyへ統合。
- Qt Viewerのカメラ重畳ON/OFFと不透明度スライダーを有効化、送信の連打を抑制。
- Blender側IPCのset_overlay_enabled / set_overlay_opacity / refresh_viewerを追加。
- Timelineフレーム変更Handlerから重畳も更新。Qt起動中はtimerでも状態を整合。
- ユーザー既存のカメラ背景画像の保護、画像解放、フレーム追従・固定表示の模擬試験PASS。
- Qt操作保留／最終意図優先／設定ACKの模擬試験PASS。
- V-1〜V-3.2契約テストの旧仕様チェックはV-4対応へ更新。
- Blender 5.2 + Qt実機動作は**未実施**。試験成功後にPASSを追記する。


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

事前確認: cf31df16、現行仕様・判断履歴・ログを確認。Phase R完了およびR-7.1成功はユーザー報告。V-5.2で旧同期と旧Viewer登録を停止。新規非GUI契約試験を追加。ローカル回帰試験・Blender実機確認は適用後に実施。V-5.3で未使用ファイルを削除予定。

## Phase V-5.3 (2026-11-25 JST)

事前確認: GitHub cf31df16、V-5.2成功はユーザー報告。V-5.3で旧Viewer 3ファイルと表示専用4関数を撤去し、旧UI撤去受入試験を通常回帰へ復帰。実機確認は適用後。

## Phase F-1.1 (2026-12-14 JST)

総合テストVW-11/BL-04を受け、d3b883bのBridge/Qtを確認。ManagerのScene検知不足と名前のみの照合を修正。旧Sceneの保留操作を破棄し、未適用のフォームは保持。模擬試験は適用時に実行。実データ破壊の有無とWindows/Blender実機結果は未確認。

## Phase F-1（2026-12-16 JST）

- 着手時の HEAD は d3b883b。作業ツリーに旧 F-1.1 の Bridge・Qt・テスト変更があり、Scene 単位の分離方針が今回の要求と競合していた。F1_SCENE_INDEPENDENT_PROJECT.md の仕様を採用した。
- 共通 Project の取得、Text への非破壊移行、Project トークン付き IPC、切替時の表示資料保持、カメラ重畳の順で実装した。旧 Scene のバックアップと JSON ファイル形式を維持した。
- .venv の Python で -B tests/run_regression.py の 9 本が PASS。Blender 5.2.1 background で tests/test_f1_blender.py と tests/integration_smoke.py が PASS。外部 Python 3.14 と PySide6 6.12.0 で py -3 -B tests/test_f1_qt.py が PASS。
- Blender と Qt の GUI 統合操作は未確認。VW-11 / BL-04 では、別フレームの新規・複製 Scene、未適用の指示文、Viewer のズーム・パン・スクロール、カメラ切替と既存背景を確認する。
- 複数の異なる旧 Project があるファイルでは、移行を中止して候補の Scene 名を通知する。共有 Camera データではウィンドウごとに独立した背景を表示できない。

## Phase F-2（2026-12-16 JST）

- 着手時の HEAD は d3b883b。作業ツリーに F-1 の共有 Project 実装があり、既存の非 GUI 回帰 9 本はすべて PASS。既知の GUI 統合未確認と共有 Camera の制約は継続。
- PL-03〜PL-05 に対応。Image Manager に全対象の検証と一括削除を追加し、IPC の Project 照合を再利用した。Qt Manager の画像プールに複数選択と確認・警告ダイアログを追加した。削除だけの Snapshot では画像プールの該当行だけを取り除く。
- .venv の Python で -B tests/run_regression.py の 10 本が PASS。新規 test_f2_image_pool.py は F2-T01〜T14 をカバーする。
- Blender 5.2.1 background で test_f2_blender.py、test_f1_blender.py、integration_smoke.py が PASS。F-2 では Scene 切替後の共通 RNA の削除、再インポート、元ファイル、使用中の重畳とカメラ背景・マテリアルが参照するユーザー画像の保護を確認した。
- 外部 Python 3.14 と PySide6 6.12.0 のオフスクリーンで test_f2_qt.py、test_f1_qt.py が PASS。F-2 では Ctrl・Shift 選択、確認・キャンセル、使用中の警告、スクロール・残存選択、未適用の尺と指示文を確認した。
- Blender と Qt の GUI 統合操作は未実施。実機では Scene 切替をまたいで混在選択の拒否、未使用分の削除、再インポート、JSON 保存と再読込を確認する。

## Phase F-3（2026-12-16 JST）

- 着手時の HEAD は d3b883b。作業ツリーの F-1・F-2 の実装と既存の非 GUI 回帰 10 本を確認した。
- PJ-01〜PJ-03 に対応。Manager の新規作成、未保存確認、保存応答を待つ IPC、共通 Project の段階的な置換、初回 Save As、空 JSON 往復を実装した。
- .venv の Python による tests/run_regression.py は 11 本 PASS。追加の test_f3_project.py と実環境を使う補足試験で F3-T01〜T18 を確認した。
- Blender 5.2.1 background の test_f3_blender.py、test_f1_blender.py、test_f2_blender.py、integration_smoke.py は PASS。新規ストア・重畳解除の例外時の保護、ユーザーデータ保持、Scene 切替、別 Blender プロセスでの .blend 再読込を確認した。
- 外部 Python 3.14 と PySide6 6.12.0 のオフスクリーンで test_f1_qt.py、test_f2_qt.py、test_f3_qt.py が PASS。F-3 では未適用の入力、確認・保存先のキャンセル、保存失敗・タイムアウト、成功応答後の切替、上書き確認を検証した。
- Blender と外部 Qt を同時に操作する GUI 統合試験は未実施。実機では既存 JSON からの切替、重畳の解除と背景維持、空 Project の初回保存と再読込を確認する。

## Phase F-4（2026-12-16 JST）

- 着手時の HEAD は d3b883b。作業ツリーの F-1〜F-3 と既存の非 GUI 回帰 11 本を確認した。Qt の初期ページが Manager であること、初回 IPC のエラーが Manager 側にしか表示されなかったことを確認した。
- AP-01・REQ-01 に対応。通常・再起動・デモの初期ページを Viewer に変更した。初回 Snapshot を一度送信し、接続待ち、資料あり・なし、失敗時の通知と再試行を接続した。起動後のページ選択、未適用入力の保護、Blender 側の Project・JSON・IPC 処理は従来どおり。
- .venv の Python による tests/run_regression.py は 12 本すべて PASS。test_f4_startup.py を追加し、Viewer 初期設定、初期化順、重複要求と接続前の編集要求の抑止を検証した。
- PySide6 6.12.0 オフスクリーンで既存の F-1〜F-3 と test_f4_qt.py がすべて PASS。F4-T01〜T16 の起動、接続遅延・失敗、ページ切替、状態保持を確認した。
- Blender 5.2.1 background の F-1〜F-3 と既存統合スモークが PASS。Blender のボタンから外部 Qt を開く GUI 統合操作は未実施。

## Phase F-5（2026-12-16 JST）

- 着手時の HEAD は d3b883b。作業ツリーの F-1〜F-4、既存の複数選択、内外 D&D、F-2 の削除保護を確認した。
- PL-10 に対応。複数選択・選択数表示、一括ボタン・D&D 登録、挿入位置線、両一覧の UID 基準の選択・スクロール保持、差分描画を実装した。Blender 側で登録前の検証と例外時の巻き戻しを行う。
- .venv の Python で tests/run_regression.py は 13 本 PASS。test_f5_batch.py で 105 枚の一括処理、先頭・中間・末尾・空一覧、重複、陳腐化した要求、例外、JSON 往復を確認した。
- PySide6 6.12.0 オフスクリーンで F-1〜F-5 が PASS。F-5 では Ctrl・Shift・Ctrl＋A、模擬ドロップ経由の挿入位置、105 枚規模の更新、選択・スクロール・未適用入力、再描画の抑制、自動スクロールを確認した。
- Blender 5.2.1 background で F-1〜F-3・F-5 と既存統合スモークが PASS。F-5 では実際の RNA コレクションへの挿入、例外時の巻き戻し、Scene 共有、JSON 再読込を確認した。
- Windows のネイティブ D&D と Blender＋外部 Qt の GUI 統合操作は未実施。Project 内の切替先ごとの登録資料スクロール履歴は保存しない。

## Phase F-6（2026-12-16 JST）

- 着手時の HEAD は d3b883b。F-1〜F-5 の IPC・永続化と既存の直接編集 Operator を確認した。予定の対象外で新たに追加すべき永続資料編集は見つからなかった。JSON 保存時の尺・指示文確定を資料編集として接続した。
- PL-10 の Undo / Redo に対応した。最大 50 件のメタデータ履歴、Qt のボタンとショートカット、未確定入力の確認、Project 識別と履歴位置による競合対策、別ストアでの安全な復元を追加した。
- .venv の Python で tests/run_regression.py の 14 本が PASS。F-6 IPC 試験で編集単位、上限、無変更・失敗時の Redo 保持、保存済み比較、履歴リセット、復元例外を確認した。
- Blender 5.2.1 background で F-1〜F-3・F-5・F-6 と既存統合スモークが PASS。F-6 では実際の Blender 本体 Undo による履歴無効化、直接 Operator の記録、Viewer 向け Snapshot、重畳、.blend 再読込を確認した。
- PySide6 6.12.0 オフスクリーンで F-1〜F-6 が PASS。F-6 では Ctrl＋Z/Y と Ctrl＋Shift＋Z、指示文のローカル Undo 優先、未確定入力のキャンセル・確定・破棄、連打時の一件処理を確認した。
- Blender background のサンプル（画像 100 件、資料 200 件、履歴 50 件）で Python 履歴メモリは約 6.26 MiB、編集記録は平均 0.43 ms、履歴状態の取得は 0.21 ms、状態取得込みの Undo は 1.16 ms。計測には Qt の描画や IPC は含まれず、プロジェクトの資料量・指示文長に応じて増える。
- Blender と外部 Qt を同時に操作する GUI 統合試験は未実施。F-7 の REQ-02（現在ページのナビゲーション強調）は仕様に記録し、F-6 では実装していない。

## Phase F-7.1（2026-12-16 JST）

- 着手時の HEAD は 43fcf993a8b61a450eb2a51f515ed6448a1bb629。作業ツリーを基準に F-1〜F-6 と回帰試験を確認した。
- REQ-02 に対応。Qt ナビゲーションだけに選択色と下辺インジケーターを追加し、ホバー・押下・フォーカス・無効状態を区別した。QStackedWidget の現在ページから checked 状態を導出し、切替が拒否されたときも元の表示を保つ。
- .venv の Python で tests/run_regression.py の 15 本が PASS。既存の Qt F-1〜F-6 と Blender 5.2.1 background の F-1〜F-3・F-5・F-6、統合スモークも PASS。
- PySide6 6.12.0 オフスクリーンで F7.1-T01〜T16 が PASS。Qt 拡大率 100%・125%・150%・200% で切替、キャンセル、IPC 更新、押下・フォーカス表示、ボタン寸法、アクセシビリティの checked 状態を確認した。比較画像はデモのオフスクリーン描画を採取した。
- Windows 実機の DPI・文字の視認性と Blender＋Qt の GUI 統合操作は未実施。F-7.2 の Viewer 一覧からの Timeline 移動、F-7.3 の性能改善は仕様への記録のみ。

## Phase F-7.3（2026-12-16 JST）

- HEAD は 43fcf993a8b61a450eb2a51f515ed6448a1bb629。F-7.1 のローカル変更を基準に計測した。後続予定だった F-7.2 の Viewer 一覧クリックによる Timeline 移動はユーザー判断で不採用。
- 大規模 Project の同期では、フレームごとの全 Project の変換・revision 計算・JSON 転送が主要な負荷だった。Qt はカット選択欄を毎回作り直していた。実際の Blender では背景スロットを削除しても Image のユーザー数が減らず、重畳画像が累積していた。
- Snapshot の構造と動的状態を分け、JSON IPC を公称 40 ms 周期に変更した。Project・構造識別と改訂番号で通信順序を検証し、直接編集・保存・履歴の変更も監査する。Viewer の差分描画と上限付き画像再利用、カメラ重畳の同一画像再利用と所有データの解放を実装した。
- 大規模のフレーム更新は中央値 12.806 → 2.139 ms、ライブ状態は平均 242,989 → 408 bytes。別プロセス計測の最大値は、通常同期 371.044 → 35.067 ms、スクラブ終了後 350.767 → 49.746 ms。[測定条件・全規模の結果](PERFORMANCE_REPORT.md)
- `tests/run_regression.py` 16 本、PySide6 6.12.0 オフスクリーン 8 本、Blender 5.2.1 background 7 本（統合スモークを含む）が PASS。Blender 本体の Undo が履歴を無効化し、重畳の 300 回の切替後も AnimRef 所有 Image が累積しないことを確認した。
- Blender GUI と外部 Qt を同時に操作する手動試験、実際の画面描画までの遅延、長時間の CPU / GPU / プロセス全体のメモリ使用量は未測定。

## Phase F-8（2026-12-16 JST）

- HEAD 43fcf99 と F-7.1・F-7.3 の未コミット作業ツリーを基準に、仕様、実装、試験ファイルを照合。F-7.2 の Viewer 一覧クリックによる Timeline 移動はユーザー判断で不採用。
- IPC 応答の書き込み失敗時に編集後の要求が失われる問題、Blender の正常終了で外部 Qt が残る問題を P1 として修正。破損画像が登録・重畳される問題を P2 として修正した。
- 非 GUI 17 本、PySide6 9 本、Blender background 9 本が成功。100 枚制作、Scene 削除後の .blend 復元、Project 切替・保存キャンセル、複数回 Undo / Redo、重畳とユーザー背景保護を複合試験で確認した。日本語・空白のあるパス、C: と D: 間の JSON と画像参照、読み取り専用の保存先も確認した。
- 500 画像・1,000 資料・50 カット・履歴 50 件で、フレーム移動 1,200 回を約 49 秒で実行。別プロセスの同期計測は通常最大 71.241 ms、スクラブ終了後最大 52.624 ms。Blender と外部 Qt の実 GUI での性能・視認性は未実施。
- 配布用ソース 30 モジュールを確認。コミット済みソースを対象とする ZIP チェックは作業ツリー差分により BLOCKED。実機と配布物の確認を正式配布の条件とし、V-6 への判定は CONDITIONAL GO。[総合試験報告](F8_TEST_REPORT.md)
