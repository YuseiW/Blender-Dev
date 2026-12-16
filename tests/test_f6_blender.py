"""F-6 Blender background integration for restored RNA, overlays and native Undo."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/addons'))
import anim_reference_tool as addon
from anim_reference_tool.core import project_context
from anim_reference_tool.operators import manager_external as bridge
from anim_reference_tool.storage import project_io


def send(action, **args):
    return bridge._process_request(dict(action=action, args=args,
                                        expect_project_token=project_context.project_token()))


def command(action, **args):
    result = send(action, **args)
    assert result['ok'], result
    return result['state']


def step(direction):
    return command(direction, history_version=command('snapshot')['history']['version'])


def exercise(directory):
    scene = bpy.context.window.scene
    camera = scene.camera.data
    user_image = bpy.data.images.new('User camera image', width=4, height=4)
    camera.background_images.new().image = user_image
    paths = []
    for index in range(2):
        image = bpy.data.images.new(f'F6 {index}', width=4, height=4)
        image.filepath_raw = str(directory / f'file{index}.png')
        image.file_format = 'PNG'
        image.save()
        paths.append(image.filepath_raw)

    images = command('import_images', paths=paths)['images']
    assert len(images) == 2 and not step('undo')['images']
    assert step('redo')['images'] == images
    assert bpy.ops.animref.add_cut() == {'FINISHED'}
    assert not step('undo')['cuts']  # Direct Blender edit is in the same history.
    cut = step('redo')['cuts'][0]
    refs = command('add_references', uids=[image['uid'] for image in images],
                   cut_uid=cut['uid'], category='STORYBOARD',
                   expected_refs=[], insertion_index=0)['cuts'][0]['categories']['STORYBOARD']
    right_uid = refs[1]['uid']
    scene.frame_set(2)
    command('refresh_viewer')
    command('set_overlay_enabled', enabled=True)
    command('set_overlay_opacity', percent=34)
    path = directory / 'materials.json'
    saved = command('save_project', path=str(path))
    assert saved['display_reference_uid'] == right_uid
    assert len(camera.background_images) == 2 and camera.background_images[0].image == user_image

    command('remove_reference', index=1, uid=right_uid)
    assert command('snapshot')['display_reference_uid'] is None and len(camera.background_images) == 1
    restored = step('undo')
    assert restored['display_reference_uid'] == right_uid and restored['project_token'] == saved['project_token']
    assert not restored['auto_sync'] and restored['overlay_enabled'] and not restored['project_dirty']
    assert restored['project_filepath'] == str(path) and abs(restored['overlay_opacity'] - .34) < .001
    assert Path(camera.background_images[1].image.filepath) == Path(paths[1])
    assert camera.background_images[0].image == user_image and scene.frame_current == 2
    assert step('redo')['display_reference_uid'] is None and len(camera.background_images) == 1
    assert step('undo')['display_reference_uid'] == right_uid

    old_store = project_context.find_project_store()
    original = command('snapshot')
    with patch.object(project_io, '_apply_project_data', side_effect=RuntimeError('RNA restore fault')):
        try:
            step('redo')
        except RuntimeError:
            pass
        else:
            raise AssertionError('expected staged restore failure')
    assert project_context.find_project_store() == old_store and command('snapshot') == original
    assert len(camera.background_images) == 2
    assert all(Path(path).is_file() for path in paths)

    # Native Blender Undo is independent from AnimRef. Use its in-memory stack
    # for a temporary object edit when this background context supports it.
    cube = bpy.data.objects['Cube']
    bpy.ops.ed.undo_push(message='F-6 native baseline')
    cube.location.x = 3
    bpy.ops.ed.undo_push(message='F-6 native edit')
    if bpy.ops.ed.undo.poll():
        assert bpy.ops.ed.undo() == {'FINISHED'}
        assert bpy.data.objects['Cube'].location.x == 0
        print('PASS F-6 native Blender Undo handler')
    else:
        assert bridge._after_native_history in bpy.app.handlers.undo_post
        bridge._after_native_history(None)
        print('NOT RUN: native Blender Undo in background (handler invoked directly)')
    after = command('snapshot')
    assert not after['history']['undo'] and not after['history']['redo']
    assert 'Blender本体' in after['history']['notice']

    command('add_cut')
    filepath = directory / 'history_reset.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(filepath))
    bpy.ops.wm.open_mainfile(filepath=str(filepath))
    assert command('snapshot')['history']['undo'] is None


addon.register()
try:
    with TemporaryDirectory(prefix='animref_f6_blender_') as directory:
        exercise(Path(directory))
finally:
    addon.unregister()
print('PASS F-6 Blender: direct edits, staged rollback, display and overlay, file reset')
