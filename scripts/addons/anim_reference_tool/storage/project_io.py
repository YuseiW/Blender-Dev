from hashlib import sha256
import json
import os
from tempfile import NamedTemporaryFile

from ..core.project_defaults import DEFAULT_PROJECT_FPS, DEFAULT_PROJECT_NAME
from ..core.utils import generate_uid
from .validation import validate_project_data

PROJECT_FORMAT = "AnimationReferenceProject"
PROJECT_VERSION = 1


# ============================================================
# ReferenceItem -> dict
# ============================================================

def reference_to_dict(reference):

    return {
        "uid": reference.uid,
        "image_id": reference.image_id,
        "duration": reference.duration,
        "instruction": reference.instruction,
    }


# ============================================================
# ImageAsset -> dict
# ============================================================

def image_to_dict(image, project_directory):

    filepath = image.filepath

    # 相対パスへ変換を試みる
    if filepath:

        absolute_path = os.path.abspath(filepath)

        try:

            filepath = os.path.relpath(
                absolute_path,
                project_directory
            )

        except ValueError:
            # Windowsで別ドライブの場合など
            filepath = absolute_path

    return {
        "uid": image.uid,
        "name": image.name,
        "filepath": filepath,
    }


# ============================================================
# Cut -> dict
# ============================================================

def cut_to_dict(cut):

    return {
        "uid": cut.uid,
        "name": cut.name,
        "timeline_start": cut.timeline_start,

        "storyboard": [
            reference_to_dict(item)
            for item in cut.storyboard_items
        ],

        "layout": [
            reference_to_dict(item)
            for item in cut.layout_items
        ],

        "keyframe": [
            reference_to_dict(item)
            for item in cut.keyframe_items
        ],
    }


# ============================================================
# Project -> dict
# ============================================================

def project_to_dict(project, project_filepath):

    project_directory = os.path.dirname(
        os.path.abspath(project_filepath)
    )

    return {
        "format": PROJECT_FORMAT,
        "version": PROJECT_VERSION,

        "project_name": project.project_name,
        "fps": project.fps,

        "images": [
            image_to_dict(
                image,
                project_directory
            )
            for image in project.images
        ],

        "cuts": [
            cut_to_dict(cut)
            for cut in project.cuts
        ],
    }


def _json_revision(data):
    encoded = json.dumps(data, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return sha256(encoded.encode("ascii")).hexdigest()


def project_revision(project):
    return _json_revision(project_to_dict(project, project.project_filepath))


def project_is_dirty(project, revision):
    baseline = getattr(project, "json_baseline", "")
    if baseline:
        return revision != baseline
    # A pre-F-3 .blend has no record of the last JSON state.
    return bool(project.project_filepath or project.images or project.cuts
                or project.project_name != DEFAULT_PROJECT_NAME or project.fps != DEFAULT_PROJECT_FPS)


# ============================================================
# Save
# ============================================================

def save_project(project, filepath):

    filepath = os.path.abspath(filepath)

    # 保存先フォルダを取得
    project_directory = os.path.dirname(filepath)

    # フォルダが存在しなければ作成
    if project_directory:
        os.makedirs(
            project_directory,
            exist_ok=True
        )

    data = project_to_dict(
        project,
        filepath
    )

    # Write beside the destination so a failed save cannot truncate its JSON.
    temp_path = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=project_directory,
                                suffix=".tmp", delete=False) as file:
            temp_path = file.name
            json.dump(data, file, ensure_ascii=False, indent=4)
        os.replace(temp_path, filepath)
        temp_path = None
    finally:
        if temp_path is not None:
            os.unlink(temp_path)

    project.project_filepath = filepath
    project.json_baseline = _json_revision(data)


# ============================================================
# dict -> ReferenceItem
# ============================================================

def load_reference(collection, data):

    reference = collection.add()

    reference.uid = data.get(
        "uid",
        generate_uid("ref")
    )

    reference.image_id = data.get(
        "image_id",
        ""
    )

    reference.duration = data.get(
        "duration",
        1
    )

    reference.instruction = data.get(
        "instruction",
        ""
    )

    return reference



# ==========================================
# Load Project with Rollback
# ==========================================

def load_project(project, filepath):

    filepath = os.path.abspath(filepath)

    # ----------------------------------
    # 1. JSON読み込み
    # ----------------------------------

    with open(
        filepath,
        "r",
        encoding="utf-8"
    ) as file:
        data = json.load(file)

    # ----------------------------------
    # 2. データ検証
    # ----------------------------------

    project_directory = os.path.dirname(filepath)

    warnings = validate_project_data(
        data,
        project_directory,
        PROJECT_FORMAT,
        PROJECT_VERSION,
    )

    # ----------------------------------
    # 3. 変更前の状態を退避
    # ----------------------------------

    backup = _capture_project_state(project)

    previous_auto_sync = project.auto_sync

    # 中途半端な状態で同期されないよう停止
    project.auto_sync = False

    recovery_ok = True

    # ----------------------------------
    # 4. 新しいProjectを適用
    # ----------------------------------

    try:

        _apply_project_data(
            project,
            data,
            filepath,
            resolve_paths=True,
            restore_selection=False,
        )
        project.json_baseline = project_revision(project)

    # ----------------------------------
    # 5. エラー時は復元する
    # ----------------------------------

    except Exception as load_error:

        print(
            "[AnimRef] Load failed:",
            load_error
        )

        try:

            _apply_project_data(
                project,
                backup,
                backup["project_filepath"],
                resolve_paths=False,
                restore_selection=True,
            )

            print(
                "[AnimRef] Previous project restored"
            )

        except Exception as rollback_error:

            recovery_ok = False

            raise RuntimeError(
                "読み込みと復元の両方に失敗しました。"
                f" 読み込みエラー: {load_error}"
                f" 復元エラー: {rollback_error}"
            ) from rollback_error

        raise

    # ----------------------------------
    # 6. 同期状態を戻す
    # ----------------------------------

    finally:

        if recovery_ok:
            project.auto_sync = previous_auto_sync
        else:
            project.auto_sync = False

    # ----------------------------------
    # 7. 警告を出力
    # ----------------------------------

    for warning in warnings:

        print(
            "[AnimRef][Warning]",
            warning
        )

    return project


# ==========================================
# Backup Current Project
# ==========================================

def capture_materials(project):
    """Independent, path-preserving metadata shared by backup and edit history."""
    return {
        "project_name": project.project_name,
        "fps": project.fps,
        "images": [
            {"uid": img.uid, "name": img.name, "filepath": img.filepath}
            for img in project.images
        ],
        "cuts": [cut_to_dict(cut) for cut in project.cuts],
    }


def _capture_project_state(project):
    data = capture_materials(project)
    for cut, cut_data in zip(project.cuts, data["cuts"]):
        for prop in ("active_storyboard_index", "active_layout_index", "active_keyframe_index"):
            cut_data[prop] = getattr(cut, prop)
    return dict(data, project_filepath=project.project_filepath,
                active_image_index=project.active_image_index,
                active_cut_index=project.active_cut_index, active_category=project.active_category)


def _restore_index(previous_items, previous_index, restored_items):
    if 0 <= previous_index < len(previous_items):
        uid = previous_items[previous_index].uid
        for index, item in enumerate(restored_items):
            if item.uid == uid:
                return index
    return max(0, min(previous_index, len(restored_items) - 1))


def restore_materials(project, data):
    """Prepare new RNA before committing, preserving current save and view state."""
    from ..core.project_context import stage_project_store

    with stage_project_store({}) as restored:
        _apply_project_data(restored, data, project.project_filepath, resolve_paths=False)
        restored.json_baseline = project.json_baseline
        restored.auto_sync = project.auto_sync
        restored.overlay_enabled = project.overlay_enabled
        restored.overlay_opacity = project.overlay_opacity
        restored.active_category = project.active_category
        restored.active_image_index = _restore_index(project.images, project.active_image_index, restored.images)
        restored.active_cut_index = _restore_index(project.cuts, project.active_cut_index, restored.cuts)
        previous_cuts = {cut.uid: cut for cut in project.cuts}
        for cut in restored.cuts:
            previous = previous_cuts.get(cut.uid)
            if previous is None:
                continue
            for category in ("storyboard", "layout", "keyframe"):
                items = f"{category}_items"
                prop = f"active_{category}_index"
                setattr(cut, prop, _restore_index(
                    getattr(previous, items), getattr(previous, prop), getattr(cut, items)))
    return restored


# ==========================================
# Apply Project Data
# ==========================================

def _apply_project_data(
    project,
    data,
    filepath,
    *,
    resolve_paths=True,
    restore_selection=False,
):
    """
    辞書データをBlenderのProjectに反映する。

    resolve_paths:
        True: JSONの相対パスを解決する
        False: 退避時のパスをそのまま復元する

    restore_selection:
        True: 選択位置も復元する
    """

    project.images.clear()
    project.cuts.clear()

    project.project_name = data["project_name"]
    project.fps = data["fps"]
    project.project_filepath = filepath

    # ----------------------------------
    # Images
    # ----------------------------------

    for image_data in data["images"]:

        image = project.images.add()

        image.uid = image_data["uid"]
        image.name = image_data["name"]

        path = image_data["filepath"]

        if resolve_paths and path:

            if not os.path.isabs(path):
                path = os.path.normpath(
                    os.path.join(
                        os.path.dirname(filepath),
                        path,
                    )
                )

        image.filepath = path

    # ----------------------------------
    # Cuts
    # ----------------------------------

    for cut_data in data["cuts"]:

        cut = project.cuts.add()

        cut.uid = cut_data["uid"]
        cut.name = cut_data["name"]
        cut.timeline_start = cut_data["timeline_start"]

        categories = (
            ("storyboard", cut.storyboard_items),
            ("layout", cut.layout_items),
            ("keyframe", cut.keyframe_items),
        )

        for key, collection in categories:
            for ref_data in cut_data[key]:
                load_reference(collection, ref_data)

        if restore_selection:

            for prop in (
                "active_storyboard_index",
                "active_layout_index",
                "active_keyframe_index",
            ):
                setattr(
                    cut,
                    prop,
                    cut_data[prop],
                )

    # ----------------------------------
    # Active Selection
    # ----------------------------------

    if restore_selection:

        project.active_image_index = (
            data["active_image_index"]
        )

        project.active_cut_index = (
            data["active_cut_index"]
        )

        project.active_category = (
            data["active_category"]
        )

    else:

        project.active_image_index = 0
        project.active_cut_index = 0
