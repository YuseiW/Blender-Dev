import bpy
from threading import current_thread, main_thread

from bpy.app.handlers import persistent

from .reference_manager import get_reference_collection
from ..core.utils import find_image_by_uid
from ..core.project_context import find_project_store, get_active_project, get_active_scene, project_token



def calculate_reference_ranges(
    collection,
    start_frame=1
):
    """
    ReferenceItemのdurationから、
    各ReferenceItemの開始・終了フレームを計算する。

    例:
        A = 8f
        B = 12f
        C = 6f

    start_frame=1 の場合:

        A = 1～8
        B = 9～20
        C = 21～26
    """

    current_frame = start_frame

    result = []

    for reference in collection:

        frame_start = current_frame

        frame_end = (
            frame_start
            + reference.duration
            - 1
        )

        result.append({
            "reference": reference,
            "start": frame_start,
            "end": frame_end,
        })

        current_frame = frame_end + 1

    return result


def find_reference_at_frame(
    collection,
    frame,
    start_frame=1
):
    """
    指定フレームに対応するReferenceItemを探す。

    Returns:
        (reference, frame_start, frame_end)

    見つからない場合:
        (None, None, None)
    """

    current_frame = start_frame

    for reference in collection:

        frame_start = current_frame

        frame_end = (
            frame_start
            + reference.duration
            - 1
        )

        if frame_start <= frame <= frame_end:

            return (
                reference,
                frame_start,
                frame_end,
            )

        current_frame = frame_end + 1

    return None, None, None


def resolve_reference_at_frame(
    project,
    cut,
    category,
    frame
):
    """
    指定Cut・Category・Frameから、

    ReferenceItem
    ImageAsset
    開始フレーム
    終了フレーム

    を解決する。
    """

    collection = get_reference_collection(
        cut,
        category
    )

    reference, frame_start, frame_end = (
        find_reference_at_frame(
            collection,
            frame,
            cut.timeline_start
        )
    )

    if reference is None:

        return (
            None,
            None,
            None,
            None,
        )

    image_asset = find_image_by_uid(
        project,
        reference.image_id
    )

    return (
        reference,
        image_asset,
        frame_start,
        frame_end,
    )

# Store only scalar values so no RNA references survive a file load.
_display_context = None


def display_reference(project, scene, explicit=False):
    """Return the display frame and pinned asset for the current working Scene."""
    global _display_context
    frame = scene.frame_current
    scene_id = scene.as_pointer()
    index = project.active_cut_index
    cut = project.cuts[index] if 0 <= index < len(project.cuts) else None
    category = project.active_category
    scope = (project_token(), cut.uid if cut is not None else None, category)
    previous = _display_context
    new_scope = previous is None or scope != previous[0]
    resolve = explicit or new_scope
    waiting_for_frame = False
    if not resolve:
        _, previous_scene, previous_frame, displayed_frame, uid, waiting_for_frame = previous
        if scene_id != previous_scene:
            waiting_for_frame = True
        elif frame != previous_frame:
            waiting_for_frame = False
        resolve = project.auto_sync and not waiting_for_frame
    if resolve:
        displayed_frame = frame
        ref, asset, _, _ = (
            resolve_reference_at_frame(project, cut, category, frame)
            if cut is not None else (None, None, None, None)
        )
        uid = ref.uid if ref is not None else None
    else:
        ref = next((item for item in get_reference_collection(cut, category)
                    if item.uid == uid), None) if cut is not None and uid is not None else None
        asset = find_image_by_uid(project, ref.image_id) if ref is not None else None
    _display_context = (scope, scene_id, frame, displayed_frame, uid, waiting_for_frame)
    return displayed_frame, ref, asset


# UI_V5_2_LEGACY_IMAGE_EDITOR_RETIRED
# LEGACY_VIEWER_RETIRED: Qt Viewer owns reference display.
def sync_reference_display(scene):
    """Resolve the current reference without writing to any Image Editor.

    Keep the result contract for existing callers. Qt displays its snapshot;
    camera overlay is reconciled by its own handler and the Qt bridge.
    """
    project = get_active_project()
    reference = image_asset = frame_start = frame_end = None
    if not project.cuts:
        status = "NO_CUT"
    elif not 0 <= project.active_cut_index < len(project.cuts):
        status = "INVALID_CUT"
    else:
        reference, image_asset, frame_start, frame_end = resolve_reference_at_frame(
            project, project.cuts[project.active_cut_index],
            project.active_category, scene.frame_current,
        )
        status = ("NO_REFERENCE" if reference is None else
                  "MISSING_IMAGE_ASSET" if image_asset is None else "OK")
    return dict(status=status, reference=reference, image_asset=image_asset,
                frame_start=frame_start, frame_end=frame_end)


# ============================================================
# Timeline Handler
# ============================================================

@persistent
def on_frame_change(scene, depsgraph=None):
    """Update only the camera overlay; Qt receives live state via IPC."""
    if current_thread() is not main_thread() or scene != get_active_scene():
        return
    try:
        from .camera_overlay_manager import frame_changed
        store = find_project_store()
        if store is not None:
            frame_changed(store.animref_project, scene)
    except Exception as error:
        print("[AnimRef] Camera overlay sync error:", error)


@persistent
def on_scene_evaluated(scene, depsgraph=None):
    """Observe a newly active Scene before its first subsequent frame change."""
    if (current_thread() is not main_thread() or _display_context is None
            or scene.as_pointer() == _display_context[1] or scene != get_active_scene()):
        return
    try:
        store = find_project_store()
        if store is not None:
            display_reference(store.animref_project, scene)
    except RuntimeError as error:
        print("[AnimRef] Scene sync error:", error)


# ============================================================
# Handler Registration
# ============================================================

def register_handlers():
    """
    Timeline変更Handlerを登録する。
    """

    if on_scene_evaluated not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(on_scene_evaluated)
    handlers = bpy.app.handlers.frame_change_post

    if on_frame_change not in handlers:

        handlers.append(
            on_frame_change
        )


def unregister_handlers():
    """
    Timeline変更Handlerを解除する。
    """

    if on_scene_evaluated in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(on_scene_evaluated)
    handlers = bpy.app.handlers.frame_change_post

    if on_frame_change in handlers:

        handlers.remove(
            on_frame_change
        )