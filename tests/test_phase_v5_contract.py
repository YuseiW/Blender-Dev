"""Phase V-5 stabilization / shared Camera data smoke tests.

Uses the recovered mock Blender API from overlay_test_support.py. The mock tests do not replace
an actual Blender 5.2 integration run.
"""
import ast
import importlib.util
from pathlib import Path
import sys
import tempfile
import types

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / 'scripts/addons/anim_reference_tool'


def load_v4_fakes():
    path = ROOT / 'tests/overlay_test_support.py'
    if not path.is_file():
        raise RuntimeError('tests/overlay_test_support.py が必要です（V-4を先に適用してください）')
    spec = importlib.util.spec_from_file_location('_animref_v4_test_support', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_project(tmp, item='A'):
    asset = types.SimpleNamespace(uid='asset'+item, filepath=str(Path(tmp)/(item+'.png')))
    Path(asset.filepath).write_bytes(b'fake blender loaded image')
    ref = types.SimpleNamespace(uid='ref'+item, image_id=asset.uid, start=1, end=10)
    cut = types.SimpleNamespace(uid='cut'+item, categories={'KEYFRAME':[ref]})
    return types.SimpleNamespace(images=[asset], cuts=[cut], active_cut_index=0,
                                 active_category='KEYFRAME', auto_sync=True,
                                 overlay_enabled=False, overlay_opacity=.6)


def assert_user_image_survives(support, cam):
    user = support.FakeImage('existing-user-background.png')
    slot = cam.background_images.new()
    slot.image = user
    slot.alpha = 0.87
    return slot, user


def test_camera_switch_and_cleanup():
    f = load_v4_fakes()
    bpy, mod = f.mock_blender()
    with tempfile.TemporaryDirectory() as tmp:
        ca, cb = f.FakeCamera(), f.FakeCamera()
        bpy.data.cameras.extend([ca, cb])
        project = make_project(tmp)
        bpy.data.store = types.SimpleNamespace(animref_project=project)
        a, b = f.FakeScene(ca, project), f.FakeScene(cb, project)
        bpy.data.scenes.extend([a,b])
        slot_a, user_a = assert_user_image_survives(f, ca)
        slot_b, user_b = assert_user_image_survives(f, cb)
        assert mod.set_enabled(project, a, True) == 'OK'
        token = mod.project_token()
        assert mod._any_owned(ca, token)
        # Scene B's actual frame has no reference. Use the shared display frame.
        project.display_frame = 1
        b.frame_current = 70
        assert mod.sync_overlay(project, b) == 'OK'
        assert ca.background_images == [slot_a] and not ca.show_background_images
        assert mod._any_owned(cb, token) and abs(cb.background_images[1].alpha - .6) < 1e-8
        assert mod.set_opacity(project, b, .3) == .3
        assert abs(cb.background_images[1].alpha - .3) < 1e-8
        b.camera = None
        assert mod.sync_overlay(project, b) == 'NO_CAMERA'
        assert cb.background_images == [slot_b] and not cb.show_background_images
        b.camera = a.camera
        assert mod.sync_overlay(project, a) == 'OK'
        loads = bpy.data.images.load_count
        assert mod.sync_overlay(project, b) == 'OK'
        assert bpy.data.images.load_count == loads and len(ca.background_images) == 2
        assert mod.set_enabled(project, b, False) == 'DISABLED'
        assert ca.background_images == [slot_a] and not ca.show_background_images
        assert mod.set_enabled(project, b, True) == 'OK'
        bpy.data.scenes.clear()
        mod.end_session()
        assert not project.overlay_enabled and project.overlay_opacity == .3
        assert ca.background_images == [slot_a] and cb.background_images == [slot_b]
        assert slot_a.image is user_a and slot_b.image is user_b
        assert abs(slot_a.alpha - .87) < 1e-8 and not ca.show_background_images
        assert not bpy.data.images
    print('PASS: camera movement, no camera, shared Camera, disable, orphan cleanup, user backgrounds')


def test_source_contract():
    p = ADDON/'managers/camera_overlay_manager.py'
    code = p.read_text(encoding='utf-8')
    ast.parse(code, filename=str(p))
    assert 'def _retire_foreign_slots(' in code
    assert 'def _restore_visibility_if_empty(' in code
    assert 'old.get' in code  # hold semantics retained
    assert 'slot.display_depth = \'FRONT\'' in code
    assert "slot.frame_method = 'FIT'" in code
    assert 'bpy.data.images.remove(image)' in code
    assert 'camera.show_background_images' in code
    assert "def frame_changed(project, scene):" in code
    for filename in ('qt/qt_manager_app.py','qt/qt_viewer_page.py','operators/manager_external.py'):
        src = (ADDON/filename).read_text(encoding='utf-8')
        ast.parse(src, filename=str(ADDON/filename))
    print('PASS V5 source/AST contract')


if __name__ == '__main__':
    test_source_contract()
    test_camera_switch_and_cleanup()
    print('PASS Phase V-5 stabilization mock tests')
