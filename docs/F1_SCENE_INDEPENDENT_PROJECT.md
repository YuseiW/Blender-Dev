# Phase F-1 — Scene 非依存の AnimRef プロジェクト

対象リポジトリ: YuseiW/Blender-Dev
調査時点の HEAD: d3b883b840e172529aa8fc28c041c3e5f4658620
対象テスト: VW-11, BL-04（AnimRef_総合テスト計画_v1）

## 背景と確定要件
ユーザーの最新要件: Blender で Scene を切り替えても AnimRef の表示・資料管理状態を変化させない。
従来の Scene 単位で独立した Project を切り替える F-1.1 案は採用しない。旧 apply_phase_f1_1.py は実行しない。適用済みの場合も無断で revert せず現状を調査する。
現行コードは `Scene.animref_project` を直接参照する。新規 Scene が空のため消失したように見えた可能性があるが、実際のデータ破壊は未確定。

## 到達仕様
- 1 .blend 内で AnimRef が使用する Project は共通。Scene の新規作成・複製・切替では Project を切り替えない。別 .blend の Project を混ぜない。
- 画像プール、カット、選択中のカット/カテゴリ、尺、指示文、JSON 保存先、未適用のフォーム入力、Viewer/Manager ページ、スクロール・ズーム・パンを Scene 切替だけでは変えない。
- 自動同期と重畳 ON/OFF、不透明度も共通の操作状態として維持する。ただし Qt 終了時の重畳 OFF/所有スロット解除という R-7.1 仕様は維持する。
- Scene の識別子と現在フレームは作業先情報であり Project ID ではない。
- Scene 切替直後は切替前の表示資料を維持する。自動同期 ON なら切替後の Scene のフレームが実際に変わった時点で同期を再開。OFF なら表示資料を保持。明示的な更新・カット/カテゴリ変更は現在 Scene のフレームで解決する。
- 重畳は Viewer と同一資料を現在 Scene のカメラへ表示する。カメラなしの場合は安全に非表示。旧カメラの AnimRef 所有スロットだけを解除し、ユーザー背景を保護する。共有 Camera データの既知制約も維持する。
- Project の切替は明示的な JSON 読込（将来の新規作成機能も含む）のみ。F-3 の新規作成 UI は今回実装しない。

## 実装の進め方
### F-1.1: 参照境界
- 全ソースで `animref_project`、`scene_token`、`expect_scene`、`animref_overlay_enabled`、`animref_overlay_opacity` を検索。
- Project と表示対象 Scene の取得を分離する小さな共通 API を設計する。候補: `get_active_project()` / `get_active_scene()`。プロジェクト識別子と Scene 識別子を明確に区別する。
- Qt bridge の `_snapshot`、`_process_request`、`_publish_viewer_state`、起動・終了処理、既存 Blender Operator、プロパティ callback、Timeline handler、camera overlay を点検する。
- まずテストで現行の失敗を再現する。単に Qt の表示を固定して Blender 側で別 Scene のデータを編集する実装は禁止。

### F-1.2: 永続化と移行
- Blender RNA の型とライフサイクルを確認し、.blend 内で Scene に依存しない単一の永続ストアを選択する。候補は専用 ID データブロックに PropertyGroup を保持する方式など。実際の Blender バージョンで登録・保存・再読込を検証してから採用する。未検証 API を事実として扱わない。
- Scene を削除しても共通ストアが消えないこと。単なる「起動元 Scene を固定」は暫定策にとどめ、最終実装としない。
- 既存 .blend の移行は非破壊。候補が一つならそのデータを移す。異なる非空 Project が複数ある場合は選択を要求するか移行を安全に中止する。無断統合・削除は禁止。既存 Scene データはバックアップとして残す。移行は再実行しても重複しないこと。
- 保存済み JSON の形式と既存のロード/保存ロジックを維持する。ロード時の初期化やファイル切替時に前の .blend の参照を残さない。

### F-1.3: IPC・Timeline・Qt
- Snapshot に安定した Project 識別子を付け、Scene/フレームは別の表示コンテキストとして保持する。
- 更新要求は Project の一致を検証する。プロジェクトが変わった古い要求を拒否する。Scene 固有の操作は実行時の対象 Scene を安全に扱う。単なる Scene 切替で同一 Project への正当な編集を拒否しない。
- Scene 切替時のフレーム保持と同期再開のロジックを共通化し、Viewer と重畳のフレーム・資料解決がずれないようにする。
- Manager の再描画キーから作業先 Scene と Timeline のみの変更を分離し、Scene 切替だけでフォームやリストを再構築しない。応答、ライブ通知、fallback の全経路で確認。
- 旧 Project のキューや遅延応答が別 Project に混入しないようにする。保存・読込・選択操作に回帰がないこと。

### F-1.4: カメラ重畳
- Project と表示対象 Scene を別々に受け取り、現在のカメラへ表示する。Scene 切替時の保持資料・不透明度を統一する。
- Scene 切替、カメラなし、共有 Camera、Qt 終了、アドオン無効化で自分の所有タグ付きスロットだけを処理する。既存ユーザー背景、可視性復元、画像データの保護を維持。

### F-1.5: 回帰試験と記録
- 既存の 8 本の回帰スクリプトを維持し、Scene 非依存の Project と同期を検証するテストを追加して runner に登録する。
- 必須ケース: A で登録→新規 B→A、B で編集→A、異なるフレームの A/B 切替で表示保持→フレーム変更で同期、OFF 時の保持、未適用指示の保持、JSON 保存先維持、別 .blend の分離、既存データの非破壊移行、Project 変更後の古い IPC 要求拒否、重畳のカメラ移動と終了処理。
- Blender の実機が利用できる場合は background で RNA の永続化・再読込を検証。GUI はユーザー確認項目として残す。実行できないテストは未実施と記録。
- `python -B tests/run_regression.py` と `git diff --check` を実行。docs の現行仕様・決定・開発ログを更新する。

## 今回の作業境界
F-1 全体の実装計画をまず作成し、各小工程でテストと差分を確認して進める。途中状態で Qt と重畳が異なる Project を参照する場合は完成とみなさない。永続ストアの選定や移行が実機で検証できない場合は、その段階の制約と安全な暫定案を報告する。F-2 以降（画像削除、新規 Project UI、Undo 等）、配布ツールの変更は対象外。ユーザーの許可なくコミット・push しない。
