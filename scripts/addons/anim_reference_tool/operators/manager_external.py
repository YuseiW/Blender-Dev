"""Blender-side bridge to the external PySide6 reference manager.

Blender data is touched ONLY in the Blender main-thread timer callback.
The Qt application is a separate Python process with no bpy imports.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from time import monotonic

import bpy
from bpy.app.handlers import persistent

from ..core import project_context
from ..core.project_context import get_active_project, project_token, renew_project_token

from ..ipc.manager_ipc import LIVE_INTERVAL_MS, LIVE_SCHEMA, read_json, split_live_state, write_json_atomic
from ..managers.image_manager import ImageAssetsInUseError, add_image_asset, remove_image_assets
from ..managers.reference_manager import (
    add_reference, add_references, get_reference_collection, move_reference, remove_reference,
)
from ..managers.cut_manager import add_cut, remove_cut
from ..storage.project_io import capture_materials, load_project, project_is_dirty, project_revision, save_project
from ..managers.timeline_manager import display_reference
from ..managers import camera_overlay_manager
from ..managers.history_manager import history


_process = None
_session_dir = None
_last_live_signature = None
_last_live_structure = None
_last_live_error = None
_snapshot_version = 0
_last_snapshot = None
_structure_version = 0
_catalog_cache = None
_pending_reply = None
_last_reply_error = None
CATALOG_AUDIT_INTERVAL = 0.25


def _python_commands():
    """Never run Qt inside Blender's bundled Python process."""
    override = os.environ.get("ANIMREF_PYTHON", "").strip().strip('"')
    if override:
        return [[override]]
    if os.name == "nt":
        return [["py", "-3"], ["python"]]
    return [["python3"], ["python"]]


def _find_external_python():
    errors = []
    for prefix in _python_commands():
        try:
            result = subprocess.run(
                prefix + ["-c", "from PySide6 import QtWidgets"],
                capture_output=True,
                text=True,
                timeout=12,
            )
            if result.returncode == 0:
                return prefix
            errors.append(prefix[0] + ": PySide6 not installed")
        except (OSError, subprocess.TimeoutExpired):
            errors.append(prefix[0] + ": not executable")
    raise RuntimeError(
        "PySide6を使える外部Pythonが見つかりません。"
        " `py -3 -m pip install PySide6` を実行してください。"
        " ANIMREF_PYTHONでPythonの実行パスを指定できます。"
        " [" + ", ".join(errors) + "]"
    )


def _current_window_and_scene():
    window = project_context.get_active_window()
    if window is None or window.scene is None:
        raise RuntimeError("管理元ウィンドウまたはSceneが失われました")
    return window, window.scene


def _active_cut(project):
    index = project.active_cut_index
    if not (0 <= index < len(project.cuts)):
        raise ValueError("カットを選択してください")
    return project.cuts[index]


def _build_catalog(project):
    used = {asset.uid: set() for asset in project.images}
    cuts = []
    labels = {
        "STORYBOARD": "storyboard_items",
        "LAYOUT": "layout_items",
        "KEYFRAME": "keyframe_items",
    }
    for cut in project.cuts:
        categories = {}
        for category, attr in labels.items():
            frame = cut.timeline_start
            items = []
            for item in getattr(cut, attr):
                if item.image_id in used:
                    used[item.image_id].add(category)
                items.append({
                    "uid": item.uid,
                    "image_id": item.image_id,
                    "duration": item.duration,
                    "instruction": item.instruction,
                    "start": frame,
                    "end": frame + item.duration - 1,
                })
                frame += item.duration
            categories[category] = items
        cuts.append({
            "uid": cut.uid,
            "name": cut.name,
            "timeline_start": cut.timeline_start,
            "categories": categories,
        })
    images = []
    for asset in project.images:
        try:
            path = bpy.path.abspath(asset.filepath) if asset.filepath else ""
        except (OSError, ValueError, TypeError):
            path = ""
        images.append({
            "uid": asset.uid,
            "name": asset.name,
            "path": path,
            "categories": sorted(used.get(asset.uid, set())),
        })
    revision = project_revision(project)
    return {
        "project": project.project_name,
        "project_filepath": project.project_filepath,
        "project_revision": revision,
        "project_dirty": project_is_dirty(project, revision),
        "fps": project.fps,
        "cuts": cuts,
        "images": images,
    }


def _snapshot(*, audit=True, project=None, scene=None):
    global _snapshot_version, _last_snapshot, _structure_version, _catalog_cache
    if scene is None:
        _, scene = _current_window_and_scene()
    if project is None:
        project = get_active_project()
    token = project_token()
    scene_token = str(scene.as_pointer()) if hasattr(scene, "as_pointer") else scene.name
    owner = getattr(project, "id_data", None)
    context = (token, getattr(owner, "session_uid", None),
               getattr(bpy.data, "filepath", ""), project.project_filepath,
               getattr(project, "json_baseline", ""))
    timeline = scene_token, scene.frame_current
    now = monotonic()
    cache = _catalog_cache
    new_context = cache is None or cache["context"] != context
    # Explicit responses audit immediately. Check raw RNA values on playback
    # and at rest as well, since not every Blender edit passes through the IPC.
    if (audit or new_context or timeline != cache["timeline"]
            or history.version != cache["history_version"]
            or now - cache["checked_at"] >= CATALOG_AUDIT_INTERVAL):
        materials = capture_materials(project)
        history_state = history.state(project, materials)
        if new_context or materials != cache["materials"]:
            catalog = dict(_build_catalog(project), structure_version=_structure_version + 1)
            _structure_version += 1
        else:
            catalog = cache["catalog"]
        cache = _catalog_cache = {
            "context": context, "timeline": timeline, "checked_at": now,
            "history_version": history_state["version"], "history": history_state,
            "materials": materials, "catalog": catalog,
        }
    display_frame, reference, _ = display_reference(project, scene)
    state = {
        **cache["catalog"],
        "project_token": token,
        "history": cache["history"],
        "display_frame": display_frame,
        "display_reference_uid": reference.uid if reference is not None else None,
        "scene": scene.name,
        "scene_token": scene_token,
        "frame": scene.frame_current,
        "auto_sync": project.auto_sync,
        "overlay_enabled": project.overlay_enabled,  # UI_V4_CAMERA_OVERLAY
        "overlay_opacity": project.overlay_opacity,
        "active_category": project.active_category,
        "active_cut_index": project.active_cut_index,
    }

    if state != _last_snapshot:
        _snapshot_version += 1
        _last_snapshot = state
    return dict(state, state_version=_snapshot_version)


def _add_reference_batch(project, args):
    cut = _active_cut(project)
    category = args.get("category")
    if args.get("cut_uid") != cut.uid or category != project.active_category:
        raise ValueError("登録先のカット・資料種別が変わりました。選び直してください。")

    collection = get_reference_collection(cut, category)
    if args.get("expected_refs") != [ref.uid for ref in collection]:
        raise ValueError("登録資料の順序が変わりました。画面を更新してやり直してください。")
    slot = args.get("insertion_index")
    if slot is None:
        slot = len(collection)
    if type(slot) is not int or not 0 <= slot <= len(collection):
        raise ValueError("資料の挿入位置が不正です")

    uids = args.get("uids")
    if (not isinstance(uids, list) or not 1 <= len(uids) <= len(project.images)
            or any(not isinstance(uid, str) or not uid.strip() for uid in uids)
            or len(set(uids)) != len(uids)):
        raise ValueError("登録対象の画像UIDまたは件数が不正です")
    wanted = set(uids)
    ordered = [image.uid for image in project.images if image.uid in wanted]
    if len(ordered) != len(wanted) or set(ordered) != wanted:
        raise ValueError("登録対象の画像を特定できません。画像を選び直してください。")
    return add_references(cut, category, ordered, slot)



_EDIT_NAMES = {
    "import_images": "画像を追加",
    "remove_images": "画像を削除",
    "add_cut": "カットを追加",
    "remove_cut": "カットを削除",
    "update_cut": "カット設定を変更",
    "add_reference": "資料を登録",
    "add_references": "資料を一括登録",
    "remove_reference": "資料を削除",
    "move_reference": "資料を並べ替え",
    "reorder_reference": "資料を並べ替え",
    "update_reference": "表示尺・指示文を変更",
}


def _process_request(request):
    if not isinstance(request, dict):
        raise ValueError("Invalid request")
    action = request.get("action")
    args = request.get("args", {})
    if not isinstance(args, dict):
        raise ValueError("Invalid request args")
    _, scene = _current_window_and_scene()
    if action != "snapshot" and request.get("expect_project_token") != project_token():
        return {"ok": False, "code": "PROJECT_CHANGED",
                "message": "Blender側のProjectが変わりました。画面を更新してください"}

    project = get_active_project()
    if (action == "create_project" or (action == "save_project" and "expected_revision" in args)):
        if args.get("expected_revision") != project_revision(project):
            return {"ok": False, "message": "Projectの内容が変わりました。画面を更新してやり直してください。"}
    if action in {"undo", "redo"}:
        try:
            project, name = history.step(project, action, args.get("history_version"))
        except ValueError as exc:
            return {"ok": False, "message": str(exc), "state": _snapshot()}
        operation = "元に戻す" if action == "undo" else "やり直す"
        response = {"ok": True, "message": f"{operation}：{name}"}
    else:
        name = _EDIT_NAMES.get(action)
        if action == "save_project" and args.get("ref_update") is not None:
            name = "表示尺・指示文を変更"
        before = history.begin(project) if name else None
        response = _dispatch_request(action, args, project, scene)
        if response["ok"] and before is not None:
            history.commit(project, name, before)
        if response["ok"] and action in {"create_project", "load_project"}:
            history.clear()

    if response["ok"] and action not in {"snapshot", "set_overlay_enabled", "set_overlay_opacity",
                                         "refresh_viewer", "remove_images", "create_project"}:
        try:
            camera_overlay_manager.sync_overlay(project, scene)
        except Exception as exc:
            print("[AnimRef][Overlay] Warning:", exc)
    response["state"] = _snapshot()
    return response


def _dispatch_request(action, args, project, scene):
    message = "更新しました"
    if action == "snapshot":
        message = "Blenderに接続しました"
    elif action == "set_auto_sync":
        enabled = args.get("enabled")
        if not isinstance(enabled, bool):
            raise ValueError("自動同期はON/OFFで指定してください")
        display_reference(project, scene)
        resume = enabled and not project.auto_sync
        project.auto_sync = enabled
        if resume:
            display_reference(project, scene, explicit=True)
        message = "自動同期をONにしました" if enabled else "自動同期をOFFにしました"
    elif action == "set_overlay_enabled":
        enabled = args.get('enabled')
        if not isinstance(enabled, bool):
            raise ValueError('カメラ重畳はON/OFFで指定してください')
        status = camera_overlay_manager.set_enabled(project, scene, enabled)
        message = f'カメラ重畳: {status}'
    elif action == "set_overlay_opacity":
        percent = args.get('percent')
        if type(percent) is not int or not 0 <= percent <= 100:
            raise ValueError('不透明度は0〜100の整数で指定してください')
        camera_overlay_manager.set_opacity(project, scene, percent / 100.0)
        message = f'重畳不透明度を{percent}%に変更しました'
    elif action == "refresh_viewer":
        display_reference(project, scene, explicit=True)
        camera_overlay_manager.sync_overlay(project, scene)
        message = '現在フレームの資料を更新しました'
    elif action == "select_cut":
        index = int(args.get("index", -1))
        if not 0 <= index < len(project.cuts):
            raise ValueError("カットの番号が不正です")
        project.active_cut_index = index
        display_reference(project, scene, explicit=True)
    elif action == "select_category":
        category = args.get("category")
        if category not in {"STORYBOARD", "LAYOUT", "KEYFRAME"}:
            raise ValueError("資料種別が不正です")
        project.active_category = category
        display_reference(project, scene, explicit=True)
    elif action == "add_cut":
        cut = add_cut(project)
        message = f"{cut.name}を追加しました"
    elif action == "remove_cut":
        index = project.active_cut_index
        if not remove_cut(project, index):
            raise ValueError("カットを削除できませんでした")
    elif action == "update_cut":
        cut = _active_cut(project)
        name = str(args.get("name", "")).strip()
        frame = int(args.get("timeline_start", -1))
        if not name or len(name) > 128 or frame < 0:
            raise ValueError("カット名または開始フレームが不正です")
        cut.name = name
        cut.timeline_start = frame
    elif action == "import_images":
        paths = args.get("paths")
        if not isinstance(paths, list) or not 1 <= len(paths) <= 100:
            raise ValueError("1〜100枚の画像を指定してください")
        counts = {"ADDED": 0, "DUPLICATE": 0, "FAILED": 0}
        for filepath in paths:
            if not isinstance(filepath, str) or not filepath:
                counts["FAILED"] += 1
                continue
            _, status = add_image_asset(project, filepath)
            counts[status if status in counts else "FAILED"] += 1
        message = (
            f"画像追加 {counts['ADDED']}枚 / 重複 {counts['DUPLICATE']}枚"
            f" / 失敗 {counts['FAILED']}枚"
        )
        if counts["FAILED"] == len(paths):
            return {"ok": False, "message": message}
    elif action == "remove_images":
        uids = args.get("uids")
        try:
            if (not isinstance(uids, list) or not uids
                    or any(not isinstance(uid, str) or not uid.strip() for uid in uids)
                    or len(set(uids)) != len(uids)):
                raise ValueError("削除対象の画像UIDが不正です。画像を選び直してください。")
            count = remove_image_assets(project, uids)
        except ImageAssetsInUseError as exc:
            return {"ok": False, "message": str(exc), "image_usage": exc.usage}
        except ValueError as exc:
            return {"ok": False, "message": str(exc)}
        return {"ok": True, "message": f"画像プールから{count}枚削除しました"}
    elif action == "add_references":
        try:
            added, duplicates = _add_reference_batch(project, args)
        except Exception as exc:
            if not isinstance(exc, ValueError):
                print("[AnimRef][Batch registration]", exc)
            failed = len(args["uids"]) if isinstance(args.get("uids"), list) else 0
            return {"ok": False, "message": f"資料登録を中止しました。{exc}",
                    "reference_counts": {"added": 0, "duplicates": 0, "failed": failed}}
        return {"ok": True, "message": f"資料追加 {len(added)}件 / 重複スキップ {duplicates}件",
                "reference_counts": {"added": len(added), "duplicates": duplicates, "failed": 0},
                "reveal_reference_uid": added[0] if added and args.get("insertion_index") is not None else None}
    elif action == "add_reference":
        cut = _active_cut(project)
        uid = args.get("image_id", "")
        if not any(a.uid == uid for a in project.images):
            raise ValueError("画像プールにその画像が見つかりません")
        _, status = add_reference(cut, project.active_category, uid)
        if status == "DUPLICATE":
            message = "この画像は現在のカテゴリに登録済みです"
        else:
            message = "資料を末尾に登録しました"
    elif action in {"remove_reference", "move_reference", "update_reference", "reorder_reference"}:
        cut = _active_cut(project)
        coll = get_reference_collection(cut, project.active_category)
        index = int(args.get("index", -1))
        expected_uid = args.get("uid", "")
        if not (0 <= index < len(coll)) or coll[index].uid != expected_uid:
            raise ValueError("資料の選択が変わりました。画面を更新してください")
        if action == "remove_reference":
            if not remove_reference(cut, project.active_category, index):
                raise ValueError("資料を削除できませんでした")
        elif action == "move_reference":
            direction = int(args.get("direction", 0))
            if direction not in (-1, 1):
                raise ValueError("並べ替え方向が不正です")
            if not move_reference(cut, project.active_category, index, direction):
                raise ValueError("先頭または末尾を超えて移動できません")
        elif action == "reorder_reference":
            # The UID + index check above prevents stale Qt lists from
            # silently changing a different reference.
            dest = int(args.get("to_index", -1))
            if not 0 <= dest < len(coll):
                raise ValueError("移動先の資料番号が不正です")
            if dest != index:
                coll.move(index, dest)
            message = f"資料を{dest + 1}番目へ移動しました"
        else:
            if ("expected_duration" in args and
                    (args["expected_duration"] != coll[index].duration
                     or args.get("expected_instruction") != coll[index].instruction)):
                raise ValueError("資料がBlender側で更新されています。画面を更新して入力を確認してください。")
            duration = int(args.get("duration", 0))
            instruction = args.get("instruction", "")
            if not 1 <= duration <= 1_000_000:
                raise ValueError("表示尺は1以上にしてください")
            if not isinstance(instruction, str) or len(instruction) > 20000:
                raise ValueError("指示文が長すぎます")
            coll[index].duration = duration
            coll[index].instruction = instruction
    elif action == "save_project":
        path = args.get("path", "")
        if not isinstance(path, str) or not path.lower().endswith(".json"):
            raise ValueError("保存先には.jsonを指定してください")
        ref_update = args.get("ref_update")
        if ref_update is not None:
            if not isinstance(ref_update, dict):
                raise ValueError("編集中の資料が不正です")
            cut = _active_cut(project)
            coll = get_reference_collection(cut, project.active_category)
            index = int(ref_update.get("index", -1))
            uid = ref_update.get("uid", "")
            if not 0 <= index < len(coll) or coll[index].uid != uid:
                raise ValueError("編集中の資料が変わりました。画面を更新してください")
            if (coll[index].duration != ref_update.get("expected_duration")
                    or coll[index].instruction != ref_update.get("expected_instruction")):
                raise ValueError("資料がBlender側で更新されています。画面を更新してください")
            duration = int(ref_update.get("duration", 0))
            instruction = ref_update.get("instruction", "")
            if not 1 <= duration <= 1_000_000:
                raise ValueError("表示尺は1以上にしてください")
            if not isinstance(instruction, str) or len(instruction) > 20000:
                raise ValueError("指示文が長すぎます")
            old_duration, old_instruction = coll[index].duration, coll[index].instruction
            coll[index].duration = duration
            coll[index].instruction = instruction
            try:
                save_project(project, path)
            except Exception:
                # Saving failed: do not leave partially applied editor changes.
                coll[index].duration = old_duration
                coll[index].instruction = old_instruction
                raise
        else:
            save_project(project, path)
        message = "プロジェクトをJSONに保存しました"
    elif action == "create_project":
        retiring_overlay = False
        try:
            with project_context.stage_new_project(args.get("name")):
                retiring_overlay = True
                camera_overlay_manager.clear_owned_overlays()
        except Exception:
            if retiring_overlay:
                try:
                    camera_overlay_manager.sync_overlay(project, scene)
                except Exception as exc:
                    print("[AnimRef][Overlay] Restore warning:", exc)
            raise
        return {"ok": True, "message": "新規プロジェクトを作成しました"}
    elif action == "load_project":
        path = args.get("path", "")
        if not isinstance(path, str) or not path.lower().endswith(".json"):
            raise ValueError(".jsonを指定してください")
        load_project(project, path)
        renew_project_token()
        message = "JSONプロジェクトを読み込みました"
    else:
        raise ValueError("Unsupported action: " + str(action))

    return {"ok": True, "message": message}


# UI_V3_TIMELINE_LIVE_PUBLISH

def _publish_viewer_state(root):
    """Publish only changed state. The main-thread Blender timer owns bpy.

    This independent, atomic file doesn't occupy Qt's command slot and does
    not trigger redraws of the Manager editor while a Viewer is visible.
    """
    global _last_live_signature, _last_live_structure, _last_live_error
    try:
        _, scene = _current_window_and_scene()
        project = get_active_project()
        # Also update the camera overlay while Qt is running; no bpy on Qt.
        try:
            camera_overlay_manager.sync_overlay(project, scene)
        except Exception as overlay_error:
            # A camera/asset problem must not stop Timeline state publishing.
            print('[AnimRef][Overlay] Warning:', overlay_error)
        state = _snapshot(audit=False, project=project, scene=scene)
        signature = state["state_version"]
        if signature != _last_live_signature:
            catalog, live = split_live_state(state)
            directory = Path(root) / 'state'
            if state["structure_version"] != _last_live_structure:
                write_json_atomic(directory / 'catalog.json', {'schema': LIVE_SCHEMA, 'state': catalog})
                _last_live_structure = state["structure_version"]
            write_json_atomic(directory / 'latest.json', {'schema': LIVE_SCHEMA, 'state': live})
            _last_live_signature = signature
        _last_live_error = None
    except Exception as exc:
        error = str(exc)
        if error != _last_live_error:
            print('[AnimRef][Qt Viewer] Live state warning:', error)
            _last_live_error = error


def _flush_reply(root):
    global _pending_reply
    request_path, response = _pending_reply
    if response is not None:
        destination = root / "responses" / request_path.name
        try:
            write_json_atomic(destination, response)
        except (TypeError, ValueError) as error:
            print("[AnimRef][Qt Manager] Invalid reply:", error)
            response = {"ok": False, "message": "操作結果を送信できませんでした。現在のProjectを確認してください。"}
            _pending_reply = (request_path, response)
            write_json_atomic(destination, response)
        # When unlink fails, retry cleanup without reapplying the request or
        # rewriting a response Qt may already have consumed.
        _pending_reply = (request_path, None)
    request_path.unlink(missing_ok=True)
    _pending_reply = None


def _pump():
    global _pending_reply, _last_reply_error
    if _process is None or _session_dir is None or _process.poll() is not None:
        _cleanup()
        return None
    root = Path(_session_dir)
    try:
        if _pending_reply is not None:
            _flush_reply(root)
        for req_file in sorted((root / "requests").glob("*.json"))[:16]:
            try:
                request = read_json(req_file)
            except FileNotFoundError:
                continue
            except ValueError as exc:
                response = {"ok": False, "message": str(exc)}
                print("[AnimRef][Qt Manager]", exc)
            else:
                try:
                    if not isinstance(request, dict) or request.get("id") != req_file.stem:
                        raise ValueError("Request ID mismatch")
                    response = _process_request(request)
                except Exception as exc:
                    response = {"ok": False, "message": str(exc)}
                    print("[AnimRef][Qt Manager]", exc)
            _pending_reply = (req_file, response)
            _flush_reply(root)
        _last_reply_error = None
    except OSError as exc:
        error = str(exc)
        if error != _last_reply_error:
            print("[AnimRef][Qt Manager] IPC retry:", error)
            _last_reply_error = error
    _publish_viewer_state(root)
    return LIVE_INTERVAL_MS / 1000


def _cleanup():
    global _process, _session_dir
    global _last_live_signature, _last_live_structure, _last_live_error, _catalog_cache, _last_snapshot
    global _pending_reply, _last_reply_error
    try:
        if _process is not None or _session_dir is not None:
            camera_overlay_manager.end_session()
    finally:
        _last_live_signature = None
        _last_live_structure = None
        _last_snapshot = None
        _catalog_cache = None
        _last_live_error = None
        _pending_reply = None
        _last_reply_error = None
        _process = None
        project_context.source_window_pointer = None
        if _session_dir is not None:
            shutil.rmtree(_session_dir, ignore_errors=True)
            _session_dir = None


def _stop():
    if bpy.app.timers.is_registered(_pump):
        bpy.app.timers.unregister(_pump)
    try:
        if _process is not None and _process.poll() is None:
            _process.terminate()
            try:
                _process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                _process.kill()
                _process.wait(timeout=1)
    finally:
        _cleanup()


class ANIMREF_OT_OpenExternalManager(bpy.types.Operator):
    bl_idname = "animref.open_external_manager"
    bl_label = "資料管理ツールを開く"
    bl_description = "PySide6による独立した資料管理ウィンドウを開きます"

    @classmethod
    def poll(cls, context):
        return not bpy.app.background and context.window is not None and context.scene is not None

    def execute(self, context):
        global _process, _session_dir
        if _process is not None and _process.poll() is None:
            self.report({'INFO'}, "AnimRef Managerは既に開いています")
            return {'FINISHED'}
        try:
            _stop()
            get_active_project()
            interpreter = _find_external_python()
            addon_dir = Path(__file__).resolve().parent.parent
            app_path = addon_dir / "qt" / "qt_manager_app.py"
            if not app_path.is_file():
                raise RuntimeError("qt_manager_app.py が見つかりません")
            _session_dir = tempfile.mkdtemp(prefix="animref_qt_")
            root = Path(_session_dir)
            (root / "requests").mkdir()
            (root / "responses").mkdir()
            project_context.source_window_pointer = context.window.as_pointer()
            cmd = interpreter + [str(app_path), "--bridge-dir", str(root)]
            with (root / "manager.log").open("w", encoding="utf-8") as log:
                _process = subprocess.Popen(
                    cmd,
                    cwd=str(addon_dir),
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                )
            bpy.app.timers.register(_pump, first_interval=LIVE_INTERVAL_MS / 1000)
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            _stop()
            return {'CANCELLED'}
        self.report({'INFO'}, "AnimRef Managerを起動しました")
        return {'FINISHED'}


@persistent
def _before_load(_):
    _stop()
    renew_project_token()
    history.clear()


@persistent
def _after_load(_):
    try:
        camera_overlay_manager.end_session()
    except RuntimeError as exc:
        print("[AnimRef]", exc)


@persistent
def _before_exit(*_):
    _stop()


@persistent
def _after_native_history(_):
    global _catalog_cache
    _catalog_cache = None
    history.invalidate_external("Blender本体で元に戻す・やり直しが実行されたため、AnimRefの編集履歴を初期化しました。")


def register():
    bpy.app.handlers.undo_post.append(_after_native_history)
    bpy.app.handlers.redo_post.append(_after_native_history)
    bpy.app.handlers.load_pre.append(_before_load)
    bpy.app.handlers.load_post.append(_after_load)
    bpy.app.handlers.exit_pre.append(_before_exit)
    bpy.utils.register_class(ANIMREF_OT_OpenExternalManager)


def unregister():
    _stop()
    bpy.utils.unregister_class(ANIMREF_OT_OpenExternalManager)
    bpy.app.handlers.load_pre.remove(_before_load)
    bpy.app.handlers.load_post.remove(_after_load)
    bpy.app.handlers.exit_pre.remove(_before_exit)
    bpy.app.handlers.undo_post.remove(_after_native_history)
    bpy.app.handlers.redo_post.remove(_after_native_history)
    history.clear()
    camera_overlay_manager.end_session()
