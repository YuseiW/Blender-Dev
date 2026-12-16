
# CURRENT_SPEC
# Blender Animation Reference Tool

最終更新: 2026-12-16
対象: YuseiW/Blender-Dev
確認コミット: eec9c644
開発段階: Phase F-8 総合自動回帰完了 / CONDITIONAL GO（正式配布前の GUI・配布物確認待ち）

現行の Project と Scene の扱いは末尾の Phase F-1 を参照。Phase V-5.2 以降、表示は Qt Viewer とカメラ重畳で行う。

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

## Phase F-1（2026-12-16 JST）

- 1 つの .blend に共通 Project を保持する。Scene の新規作成、複製、切替、移行元 Scene の削除を経ても、画像プール、カット、資料、選択、自動同期、JSON 保存先を共有する。
- 保存先は fake user を持つ専用 Text データブロックの Project RNA。旧 Scene の候補が一つ、または内容が一致する場合、元データを残して一度だけ移行する。異なる候補がある場合は Scene 名を通知して移行を中止する。既存 JSON の形式は維持する。
- Qt の更新要求には Project トークンを付ける。Scene 識別子と現在フレームは作業コンテキストとして通知する。明示的な JSON 読込で Project トークンを更新し、別 .blend を開く際は Qt セッションを終了する。
- Scene を切り替えた直後は表示資料を UID で維持する。自動同期 ON では切替先でフレームが変わると追従を再開し、OFF では保持する。明示更新とカット・カテゴリ選択では現在の Scene のフレームで解決する。
- Scene とフレームだけの更新では Manager のフォームと資料一覧を再構築しない。Viewer は同じ表示資料を使い、スクロール・ズーム・パンを維持する。
- 重畳は Viewer と同じ資料と共通の不透明度を使い、現在 Scene のカメラに移す。カメラがない場合と Qt 終了・アドオン無効化では、AnimRef 所有スロットを解除する。Qt 終了時は重畳を OFF にし、不透明度を保持する。Camera データを共有する複数ウィンドウでは背景画像スロットも共有される。
- 自動確認済みの範囲は非 GUI 回帰、Blender 5.2.1 background の保存・再読込と重畳、PySide6 オフスクリーンのフォーム・表示保持。Blender と外部 Qt の GUI 統合操作は未確認。

## Phase F-2（2026-12-16 JST）

- Qt Manager の画像プールで、Ctrl・Shift による複数選択と、選択画像の一括削除ができる。未選択時は削除ボタンが無効になり、実行前の確認で件数と画像名を表示する。資料登録へのドラッグとボタン操作は単一選択で行う。
- 削除は共通 Project の画像 UID を指定する。Blender 側で Project トークンと全 UID を確認し、全カットの絵コンテ・レイアウト・原画を走査する。使用中の画像が含まれる場合は選択全体を保持し、画像名、カット名、カテゴリ、参照件数を表示する。
- 削除対象は画像プールのアセット登録情報。元ファイル、Blender の Image データ、既存資料を保護する。同じ元画像を再インポートすると新しい UID が発行される。既存形式の JSON に保存すると削除結果が反映される。
- 削除だけの Snapshot 更新では、画像プールの該当行を取り除く。スクロール位置と残存画像の選択を可能な範囲で復元し、資料フォーム、カット・カテゴリ選択、Viewer、自動同期、重畳設定を維持する。
- F2-T01〜T14 の非 GUI 回帰、Blender 5.2.1 background、PySide6 6.12.0 オフスクリーンで確認済み。Blender と外部 Qt を同時に操作する GUI 統合試験は未実施。

## Phase F-3（2026-12-16 JST）

- Qt Manager の「新規作成」から共通 Project を作成する。初期名は Untitled Project、FPS は 24。名前は前後の空白を除いた印字可能な 1〜128 文字とし、この画面では FPS を固定する。Blender のレンダー設定は変更しない。
- 新規 Project は画像・カット・資料・JSON 保存先が空で、カテゴリは絵コンテ、自動同期と重畳は OFF、不透明度は 50% になる。Viewer の資料表示を初期化し、ページとウィンドウサイズを維持する。Scene 作成・切替とは独立し、.blend の再読込後も共通 Project を使う。
- 未保存状態は現在の JSON 保存項目と直近に保存・読込した内容の比較で判定する。Manager の未適用の尺・指示文も確認対象に含む。Timeline の移動や Viewer のズーム・パン、JSON に含まれない表示設定は対象外とする。比較情報のない旧 .blend で既存資料や保存先がある場合は、未保存として確認する。
- 未保存なら「保存して新規作成」「保存せず新規作成」「キャンセル」を選ぶ。保存を選んだ場合、現在の保存先を使用し、未設定なら保存先を指定する。保存のキャンセル、失敗、応答タイムアウト、Project・内容の不一致では新規作成へ進まない。
- 新規 Project の初回保存では保存先を指定する。空 Project も従来の JSON 形式で保存・読込できる。新規作成では元画像、旧 JSON、Scene・オブジェクト・マテリアル、ユーザー背景、旧 Scene の資料を保持し、AnimRef 所有の重畳だけを解除する。
- 非 GUI 回帰、Blender 5.2.1 background（別プロセスでの .blend 再読込を含む）、PySide6 6.12.0 オフスクリーンで確認した。Blender と外部 Qt を同時に操作する GUI 統合試験は未実施。

## Phase F-4（2026-12-16 JST）

- 通常起動・再起動・デモ起動では同一ウィンドウの Viewer を最初に表示する。終了時のページは引き継がない。
- 通常起動ではページと操作部品を作成した後、初回 Snapshot を一度要求する。応答までは接続待ちを表示し、Manager の編集と Viewer の設定操作を無効にする。取得に失敗した場合は Viewer にエラーを通知し、更新ボタンから再試行できる。
- Snapshot 取得後は Project、カット、カテゴリ、フレーム、画像、指示文を反映する。資料がない場合は未登録の状態を表示する。自動同期 OFF の固定表示、重畳設定と不透明度は Snapshot に従う。
- 起動後の Scene・Project 切替、JSON 読込・保存、画像プール編集、Timeline・IPC の更新では現在ページを維持する。Manager の未適用の尺・指示文を保護する既存のページ切替条件を維持する。
- F4-T01〜T16 を PySide6 オフスクリーンで確認した。Blender と外部 Qt を同時に操作する GUI 統合試験は未実施。

## Phase F-5（2026-12-16 JST）

- Manager の画像プールはクリック、Ctrl＋クリック、Shift＋クリック、フォーカス中の Ctrl＋A で選択できる。見出しに画像総数と選択数を表示する。
- 「選択画像を登録」で現在のカット・カテゴリの末尾へ一括登録する。画像プールから登録資料一覧への D&D は、位置線が示す先頭・間・末尾、または空一覧に挿入する。どちらも画像プール上の順序を維持し、初期値は 1 フレーム・指示文なし。未使用の画像プール削除と、エクスプローラー・ファイル選択からの画像インポート（1 回 100 枚まで）は従来の操作を使う。
- 一括登録は画像 UID 配列、Project トークン、対象 Cut UID・カテゴリ、既存資料の UID 順序、挿入位置を一件の IPC 要求で送る。Blender は全対象を事前検証する。同じカット・カテゴリの登録済み画像をスキップし、既存の資料順・尺・指示文を保存する。不正な要求や処理中の例外では追加分を残さない。
- リスト更新では存続する UID の選択と、画面内先頭付近の UID・ピクセル位置を復元する。基準画像が削除された場合は近くの残存項目を使う。登録中の資料が残る限り、同じカット・カテゴリで未確定の尺・指示文を維持する。別 Project の読込・作成では旧リストの位置と選択を初期化する。
- 画像プールと登録資料一覧を個別に照合し、差分がある行だけを更新する。Timeline と同一 Project の Scene 切替のみでは Manager の一覧を再構築しない。Viewer の自動スクロールと、登録資料内 D&D の並べ替えを維持する。
- 非 GUI 回帰、PySide6 オフスクリーンと Blender 5.2.1 background で確認した。実際の Windows 上のドラッグジェスチャーおよび Blender と Qt の GUI 統合試験は未実施。

## Phase F-6（2026-12-16 JST）

- Manager の「元に戻す」「やり直す」は Ctrl＋Z、Ctrl＋Y、Ctrl＋Shift＋Z でも操作できる。履歴の空状態や処理中は該当操作を無効にし、ツールチップに対象の編集を表示する。テキスト・数値入力中は入力欄の Undo / Redo を優先する。
- 対象は画像プールの追加・削除、カットの追加・削除・名称・開始フレーム変更、資料の登録・挿入・削除・並べ替え、表示尺・指示文。単一・一括を問わず一回の成功した編集を一件として記録する。JSON 保存時に未適用内容が確定された場合は資料編集部分を一件記録する。
- Timeline、Scene、ページ、表示や選択の変更、JSON 保存そのもの、失敗・無変更操作は記録しない。Undo 後に新しい編集が成功すると、その先の Redo を破棄する。
- 履歴は Blender 側に最大 50 件保持し、Project トークンと履歴位置を照合する。同一 Project であれば Scene 切替や Qt の閉じ直しで維持される。新規 Project・JSON 読込の成功、別 .blend の読込、Blender 本体の Undo / Redo、検出した外部変更では履歴を初期化する。ディスクには保存しない。
- 未確定の尺・指示文がある場合は確定・破棄・キャンセルを選ぶ。確定後の Undo はその編集から戻す。Redo の前に確定すると新しい編集になり、それまでの Redo は消去される。確定失敗時は履歴操作へ進まず、破棄を選んだ場合も履歴操作の成功後に入力欄を更新する。
- 復元は画像の登録情報と資料データを対象とする。JSON 保存先と保存済み比較情報、同期・重畳設定、現在フレーム、存続する項目の選択を維持する。復元に失敗した場合は元データと履歴位置を維持する。履歴操作で JSON、元画像、ユーザーの Blender Image を変更しない。
- F6-T01〜T36 は模擬 IPC、PySide6 オフスクリーン、Blender 5.2.1 background を組み合わせて確認した。Blender と外部 Qt の GUI 統合操作は未実施。

## Phase F-7 への申し送り

- REQ-02：Viewer／Manager の現在ページを見分けやすくする。現在ページのナビゲーションボタンを背景色・文字色・枠線・選択インジケーターなどで強調する。F-6 では実装していない。

## Phase F-7.1（2026-12-16 JST）

- REQ-02 に対応し、現在ページのボタンを紫の背景、白文字、明るい下辺で示す。非選択ボタンは濃色背景と明るい文字で、クリック可能な状態を維持する。
- ホバー・押下では背景を変え、キーボードフォーカスは上辺と左右の枠で示す。無効状態では色を抑えたまま、選択中の下辺を残す。枠幅・文字ウェイト・余白は状態間で共通とする。
- ボタンの checked 状態は QStackedWidget の現在ページから更新する。起動直後から Viewer を強調し、ページ移動を拒否した場合は現在の強調を維持する。Scene、Project、IPC や履歴の更新でページ選択を変更しない。
- F7.1-T01〜T16 は PySide6 オフスクリーンで確認した。Windows の実際の DPI 設定と Blender から起動する GUI 統合試験は未実施。

## Phase F-7.2 の採否

- Viewer の登録資料一覧から Timeline へ移動する案はユーザー判断により不採用。Viewer の一覧は閲覧専用とし、クリックで Blender のフレームを変更しない。

## Phase F-7.3（2026-12-16 JST）

- VW-03 に対応する。Blender のメインスレッドと外部 Qt は公称 40 ms 周期で JSON ファイル IPC を処理する。編集要求と応答は個別に扱い、ライブ更新は最新状態を一つ送る。
- ライブ更新のスキーマ 2 で、Project の構造情報は `state/catalog.json`、現在フレーム・表示資料 UID・同期設定などは `state/latest.json` に保持する。変更したファイルだけをアトミックに置き換え、Qt は Project token と構造バージョンが一致する情報を合成する。古い状態バージョンは破棄する。
- 初回接続と操作応答には完全 Snapshot を使う。通常の停止中は Snapshot を反復取得せず、ファイル欠損・不整合や Qt の状態喪失時は一致するカタログまたは完全 Snapshot で復旧する。JSON Project の保存形式は従来どおり。
- 明示要求、フレーム・Scene の変化、履歴の変更時に Project の生データを照合する。停止中も約 250 ms 間隔で照合し、直接編集を検出する。Project 所有先・トークン・保存先・保存済み基準の変化、Blender 本体の Undo / Redo、.blend 読込時はキャッシュを更新または破棄する。保存や新規 Project の競合検証は最新のデータで行う。
- Viewer は同一画像のズーム・パンを保持し、強調行やカット選択欄を必要なときだけ更新する。プレビューの再利用は最大 8 枚・合計 16 MiB とし、Project 切替または画像ファイルのパス・ファイル情報の変化を反映する。表示中ファイルの差し替え・復元は停止中も約 0.5 秒間隔で確認する。
- 自動同期を OFF から ON に戻した時点で、現在フレームで資料を解決する。Scene 切替だけの場合は F-1 の表示保持が動作する。
- 重畳は同じ画像ファイルを参照する資料の間で背景スロットと Image を共有し、透明度だけ変えた場合は既存スロットを更新する。不要な AnimRef 所有スロットは画像との関連付けを解除してから削除し、Image はユーザー数が 0 のときだけ破棄する。
- 非 GUI、PySide6 オフスクリーン、Blender background と別プロセス計測を実施した。Blender GUI 上の操作性・表示遅延は実機未確認。[性能測定と再現手順](PERFORMANCE_REPORT.md)

## Phase F-8（2026-12-16 JST）

- F-1〜F-7.3 の実装を、制作・Scene・Project・一括編集・Viewer／重畳を横断して検証した。F-7.2 の一覧クリックによる Timeline 移動はユーザー判断による不採用。
- 一時的な IPC 書き込み・後処理の失敗は、Blender 側で確定した操作を再実行せず、応答または後処理のみを再試行する。JSON 保存自体の失敗は操作失敗として返し、入力と既存ファイルを保護する。
- 破損した画像を新規登録せず、全件失敗時はエラーを返す。既存 Project の画像を読めなくなった場合も、登録情報とユーザーの Blender Image・カメラ背景を保護する。元ファイルを復元すると表示を再取得できる。
- Blender の正常終了でも外部 Qt と IPC を解放する。Qt の異常終了後は次のタイマーで後処理し、共通 Project を保持したまま再起動できる。
- 配布環境整備への判定は CONDITIONAL GO。実機 GUI と配布候補 ZIP の受入を正式配布の条件とする。[総合試験報告](F8_TEST_REPORT.md)
