"""AnimRef V-4: camera-background reference overlay, owned by AnimRef only.

Blender/main-thread module. No Qt imports. The user's existing background-image
slots and images are never edited or deleted. The selected camera must be in
Camera View for its background to be visible (Numpad 0).
"""
from pathlib import Path
from stat import S_ISREG

import bpy
from ..core.project_context import find_project_store, project_token

OWNER_KEY = "_animref_v4_overlay_owner"
OLD_VISIBILITY_KEY = "_animref_v4_previous_background_visibility"

# Cache only scalar data. Camera and Image RNA objects belong to the file.
_RUNTIME = {}


def _owned(slot, token):
    image = getattr(slot, "image", None)
    return bool(token and image is not None and image.get(OWNER_KEY) == token)


def _camera(scene):
    obj = getattr(scene, "camera", None)
    return obj.data if obj is not None and obj.type == 'CAMERA' else None


def _redraw():
    for wm in bpy.data.window_managers:
        for win in wm.windows:
            for area in win.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()


def _any_owned(camera, token):
    return any(_owned(slot, token) for slot in camera.background_images)


def _any_animref_slot(camera):
    """Identify only image blocks tagged with an AnimRef V-4 UUID owner."""
    for slot in camera.background_images:
        image = getattr(slot, 'image', None)
        owner = image.get(OWNER_KEY) if image is not None else None
        if (isinstance(owner, str) and len(owner) == 32
                and all(char in '0123456789abcdef' for char in owner)):
            return True
    return False


def _remove_animref_slot(camera, slot):
    image = slot.image
    # Removing a background slot alone leaves an Image user in Blender 5.2.
    slot.image = None
    camera.background_images.remove(slot)
    if image is not None and image.users == 0:
        bpy.data.images.remove(image)


def _restore_visibility_if_empty(camera):
    if not _any_animref_slot(camera) and OLD_VISIBILITY_KEY in camera:
        camera.show_background_images = bool(camera[OLD_VISIBILITY_KEY])
        del camera[OLD_VISIBILITY_KEY]


def _retire_foreign_slots(camera, current_token):
    """Remove tagged slots while preserving the user's camera backgrounds."""
    removed = 0
    for slot in list(camera.background_images):
        image = getattr(slot, 'image', None)
        owner = image.get(OWNER_KEY) if image is not None else None
        if (isinstance(owner, str) and len(owner) == 32
                and all(char in '0123456789abcdef' for char in owner)
                and owner != current_token):
            _remove_animref_slot(camera, slot)
            removed += 1
    _restore_visibility_if_empty(camera)
    if removed:
        _redraw()
    return removed


def set_opacity(project, scene, fraction):
    """Opacity can change without changing the pinned reference."""
    value = float(fraction)
    if not 0.0 <= value <= 1.0:
        raise ValueError("不透明度は0〜100%で指定してください")
    project.overlay_opacity = value
    sync_overlay(project, scene)
    return value


def sync_overlay(project, scene):
    """Move the shared display reference to the working Scene's camera."""
    from .timeline_manager import display_reference
    _, ref, asset = display_reference(project, scene)
    camera = _camera(scene)
    token = project_token()
    for other in bpy.data.cameras:
        keep = token if other == camera and project.overlay_enabled else None
        _retire_foreign_slots(other, keep)
    if not project.overlay_enabled or camera is None:
        _RUNTIME.clear()
        return 'DISABLED' if not project.overlay_enabled else 'NO_CAMERA'
    key = camera.as_pointer()
    old = _RUNTIME.get(key)
    _RUNTIME.clear()
    if ref is None:
        _retire_foreign_slots(camera, None)
        return 'NO_REFERENCE'
    if asset is None or not asset.filepath:
        _retire_foreign_slots(camera, None)
        return 'NO_ASSET'
    path = Path(bpy.path.abspath(asset.filepath)).expanduser()
    try:
        stat = path.stat()
    except OSError:
        stat = None
    if stat is None or not S_ISREG(stat.st_mode):
        _retire_foreign_slots(camera, None)
        return 'MISSING_FILE'
    file_version = (str(path), stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_ino)

    if old and old.get('file_version') == file_version and old.get('unreadable'):
        _RUNTIME[key] = old
        return 'LOAD_ERROR'
    # Different references can use the same source image.
    if old and old.get('file_version') == file_version and _any_owned(camera, token):
        _RUNTIME[key] = old
        for slot in camera.background_images:
            if _owned(slot, token) and abs(slot.alpha - project.overlay_opacity) > 1e-6:
                slot.alpha = project.overlay_opacity
                _redraw()
        return 'OK'

    try:
        # A separate Image datablock is vital: never tag/delete a user image.
        image = bpy.data.images.load(str(path), check_existing=False)
    except RuntimeError:
        image = None
    if image is None:
        _retire_foreign_slots(camera, None)
        return 'LOAD_ERROR'
    if not all(image.size):
        if image.users == 0:
            bpy.data.images.remove(image)
        _retire_foreign_slots(camera, None)
        _RUNTIME[key] = {'file_version': file_version, 'unreadable': True}
        return 'LOAD_ERROR'

    slot = None
    saved_visibility = False
    try:
        image[OWNER_KEY] = token
        image.name = f"AnimRef Overlay | {path.name}"
        if OLD_VISIBILITY_KEY not in camera and not _any_owned(camera, token):
            camera[OLD_VISIBILITY_KEY] = bool(camera.show_background_images)
            saved_visibility = True
        slot = camera.background_images.new()
        slot.image = image
        slot.display_depth = 'FRONT'
        slot.show_on_foreground = True
        slot.frame_method = 'FIT'
        slot.alpha = float(project.overlay_opacity)
        slot.show_background_image = True
        camera.show_background_images = True
        # Old slot is removed only after new one is fully prepared.
        for previous in list(camera.background_images):
            if previous.as_pointer() != slot.as_pointer() and _owned(previous, token):
                _remove_animref_slot(camera, previous)
        _RUNTIME[key] = {'file_version': file_version}
        _redraw()
        return 'OK'
    except Exception:
        if slot is not None:
            assigned = slot.image is not None
            _remove_animref_slot(camera, slot)
            if assigned:
                image = None
        if image is not None and image.users == 0:
            bpy.data.images.remove(image)
        if saved_visibility and OLD_VISIBILITY_KEY in camera:
            camera.show_background_images = bool(camera[OLD_VISIBILITY_KEY])
            del camera[OLD_VISIBILITY_KEY]
        raise


def frame_changed(project, scene):
    return sync_overlay(project, scene)


def set_enabled(project, scene, enabled):
    if not isinstance(enabled, bool):
        raise ValueError("カメラ重畳はON/OFFで指定してください")
    previous = project.overlay_enabled
    project.overlay_enabled = enabled
    try:
        return sync_overlay(project, scene)
    except Exception:
        project.overlay_enabled = previous
        raise


def clear_owned_overlays():
    """Retire tagged slots and discard the corresponding runtime cache."""
    for camera in bpy.data.cameras:
        _retire_foreign_slots(camera, None)
    _RUNTIME.clear()


def end_session():
    """Disable the shared overlay and retire only AnimRef-owned slots."""
    clear_owned_overlays()
    store = find_project_store()
    if store is not None:
        store.animref_project.overlay_enabled = False
