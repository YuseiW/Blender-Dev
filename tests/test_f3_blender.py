"""F-3 background test with real Project RNA, .blend reload and camera ownership."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/addons"))
import anim_reference_tool as addon
from anim_reference_tool.core import project_context
from anim_reference_tool.operators import manager_external as bridge


def request(action, **args):
    return bridge._process_request(dict(action=action, args=args,
                                        expect_project_token=project_context.project_token()))


def command(action, **args):
    response = request(action, **args)
    assert response['ok'], response
    return response['state']


def test(directory):
    window = bpy.context.window
    scene = window.scene
    scene_name = scene.name
    scene.render.fps = 30
    scene.animref_project.project_name = 'Legacy backup'
    camera = scene.camera.data
    user_image = bpy.data.images.new('User background', width=2, height=2)
    image_path = directory / 'source.png'
    user_image.filepath_raw = str(image_path)
    user_image.file_format = 'PNG'
    user_image.save()
    disk_image = image_path.read_bytes()
    slot = camera.background_images.new()
    slot.image = user_image
    slot.alpha = .7
    camera.show_background_images = False
    cube = bpy.data.objects['Cube']
    material = bpy.data.materials.new('User material')
    cube.data.materials.append(material)

    command('import_images', paths=[str(image_path)])
    asset_id = command('snapshot')['images'][0]['uid']
    command('add_cut')
    command('add_reference', image_id=asset_id)
    command('refresh_viewer')
    command('set_overlay_enabled', enabled=True)
    command('set_overlay_opacity', percent=23)
    command('set_auto_sync', enabled=True)
    assert len(camera.background_images) == 2 and camera.show_background_images
    old_path = directory / 'previous.json'
    saved = command('save_project', path=str(old_path))
    old_bytes = old_path.read_bytes()
    revision = saved['project_revision']
    original_store = project_context.find_project_store()
    from anim_reference_tool.storage import project_io
    with patch.object(project_io, 'project_revision', side_effect=RuntimeError('staging failed')):
        try:
            request('create_project', name='Failed', expected_revision=revision)
        except RuntimeError:
            pass
        else:
            raise AssertionError('new project should fail')
    assert project_context.find_project_store() == original_store and len(camera.background_images) == 2

    clear = bridge.camera_overlay_manager.clear_owned_overlays

    def fail_after_clear():
        clear()
        raise RuntimeError('retiring the overlay failed')

    with patch.object(bridge.camera_overlay_manager, 'clear_owned_overlays', fail_after_clear):
        try:
            request('create_project', name='Failed overlay', expected_revision=revision)
        except RuntimeError:
            pass
        else:
            raise AssertionError('overlay failure should abort activation')
    assert project_context.find_project_store() == original_store
    assert len(camera.background_images) == 2 and camera.background_images[0].image == user_image
    assert command('snapshot')['project_token'] == saved['project_token']

    # Start from an explicitly loaded JSON, as in PJ-02.
    loaded = command('load_project', path=str(old_path))
    assert loaded['images'] and loaded['cuts'] and len(camera.background_images) == 2
    current = command('create_project', name='New production',
                      expected_revision=loaded['project_revision'])
    assert current['project_token'] != loaded['project_token']
    assert not current['project_filepath'] and not current['images'] and not current['cuts']
    assert not current['project_dirty'] and current['fps'] == 24 and scene.render.fps == 30
    assert not current['auto_sync'] and not current['overlay_enabled'] and current['overlay_opacity'] == .5
    assert current['active_category'] == 'STORYBOARD' and current['display_reference_uid'] is None
    assert len(camera.background_images) == 1 and not camera.show_background_images
    assert camera.background_images[0].image == user_image
    assert abs(camera.background_images[0].alpha - .7) < 1e-6
    assert cube.data.materials[-1] == material
    assert scene.animref_project.project_name == 'Legacy backup'
    assert old_path.read_bytes() == old_bytes and image_path.read_bytes() == disk_image

    next_scene = bpy.data.scenes.new('New Scene')
    window.scene = next_scene
    assert command('snapshot')['project'] == 'New production'
    window.scene = scene
    assert command('snapshot')['project_token'] == current['project_token']
    blend_path = directory / 'new.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    # Register the add-on from scratch in a separate Blender process.
    addon_path = str(Path(__file__).resolve().parents[1] / "scripts/addons")
    check = (
        f"import sys; sys.dont_write_bytecode=True; sys.path.insert(0,{addon_path!r}); "
        "import anim_reference_tool as addon; addon.register(); "
        "from anim_reference_tool.core.project_context import get_active_project; "
        "p=get_active_project(); assert p.project_name=='New production'; "
        "assert not p.project_filepath and not p.cuts and not p.images; "
        "print('PASS F-3 fresh Blender process reload')"
    )
    subprocess.run([bpy.app.binary_path, '-b', '-t', '1', '--factory-startup', str(blend_path),
                    '--python-exit-code', '1', '--python-expr', check],
                   env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'), check=True, timeout=60)
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    reopened = command('snapshot')
    assert reopened['project_token'] != current['project_token']
    assert reopened['project'] == 'New production' and not reopened['project_dirty']
    assert not reopened['project_filepath'] and not reopened['cuts'] and not reopened['images']
    assert bpy.data.scenes[scene_name].animref_project.project_name == 'Legacy backup'
    empty_path = directory / 'empty.json'
    command('save_project', path=str(empty_path))
    assert not command('load_project', path=str(empty_path))['project_dirty']
    assert old_path.read_bytes() == old_bytes


addon.register()
try:
    with TemporaryDirectory(prefix='animref_f3_blender_') as directory:
        test(Path(directory))
finally:
    addon.unregister()
print('PASS F-3 Blender: staged failure, owned overlay, user data, Scene switch and .blend reload')
