"""Blender main-thread access to the file Project and the working Scene."""
from contextlib import contextmanager
from uuid import uuid4

import bpy

from .project_defaults import DEFAULT_PROJECT_FPS, DEFAULT_PROJECT_NAME, validate_project_name

_STORE_MARKER = "_animref_project_store_v1"
_project_token = uuid4().hex
source_window_pointer = None


def get_active_window():
    if source_window_pointer is None:
        return bpy.context.window
    for wm in bpy.data.window_managers:
        for window in wm.windows:
            if window.as_pointer() == source_window_pointer:
                return window
    return None


def get_active_scene():
    window = get_active_window()
    if source_window_pointer is not None and window is None:
        return None
    return window.scene if window is not None else bpy.context.scene


def project_token():
    return _project_token


def renew_project_token():
    global _project_token
    _project_token = uuid4().hex


def _project_data(group):
    """Copy all declared RNA fields, including nested collection indices."""
    data = {}
    for field in group.bl_rna.properties:
        if field.identifier not in type(group).__annotations__:
            continue
        value = getattr(group, field.identifier)
        data[field.identifier] = (
            [_project_data(item) for item in value] if field.type == 'COLLECTION' else value
        )
    return data


def _copy_data(group, data):
    for name, value in data.items():
        if isinstance(value, list):
            collection = getattr(group, name)
            for item in value:
                _copy_data(collection.add(), item)
        else:
            setattr(group, name, value)


def _legacy_project():
    candidates = []
    for scene in bpy.data.scenes:
        project = scene.animref_project
        if (project.images or project.cuts or project.project_filepath
                or project.project_name != DEFAULT_PROJECT_NAME or project.fps != DEFAULT_PROJECT_FPS
                or project.active_image_index or project.active_cut_index
                or project.active_category != 'STORYBOARD' or project.auto_sync):
            candidates.append((scene, _project_data(project)))
    if not candidates:
        return get_active_scene(), {}
    data = candidates[0][1]
    if any(other != data for _, other in candidates[1:]):
        names = ", ".join(scene.name for scene, _ in candidates)
        raise RuntimeError(f"AnimRef: 内容の異なる旧Projectが複数あるため移行を中止しました ({names})")
    scene = get_active_scene()
    return next((item for item in candidates if item[0] == scene), candidates[0])


def find_project_store():
    stores = [text for text in bpy.data.texts if text.library is None and text.get(_STORE_MARKER)]
    if len(stores) > 1:
        raise RuntimeError("AnimRef: 共通Projectストアが複数あります")
    return stores[0] if stores else None


def _create_store(data, scene=None):
    store = bpy.data.texts.new("AnimRef Project")
    try:
        project = store.animref_project
        _copy_data(project, data)
        if scene is not None:
            project.overlay_enabled = scene.animref_overlay_enabled
            project.overlay_opacity = scene.animref_overlay_opacity
        store.use_fake_user = True
    except Exception:
        bpy.data.texts.remove(store)
        raise
    return store


def get_active_project():
    store = find_project_store()
    if store is None:
        scene, data = _legacy_project()
        store = _create_store(data, scene)
        try:
            store[_STORE_MARKER] = True
        except Exception:
            bpy.data.texts.remove(store)
            raise
    return store.animref_project


@contextmanager
def stage_project_store(data):
    """Activate a replacement only after its caller has finished preparing it."""
    previous = find_project_store()
    store = _create_store(data)
    try:
        yield store.animref_project
        store[_STORE_MARKER] = True
        if previous is not None:
            bpy.data.texts.remove(previous)
    except Exception:
        bpy.data.texts.remove(store)
        raise


@contextmanager
def stage_new_project(name):
    """Replace the active store and change Project identity on success."""
    from ..storage.project_io import project_revision

    global _project_token
    name = validate_project_name(name)
    token = uuid4().hex
    with stage_project_store({"project_name": name}) as project:
        project.json_baseline = project_revision(project)
        yield
    _project_token = token
