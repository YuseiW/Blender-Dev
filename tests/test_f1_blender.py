"""Run with Blender background and --factory-startup. Uses temporary files only."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy

sys.dont_write_bytecode = True

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/addons"))
import anim_reference_tool as addon
from anim_reference_tool.core import project_context as context
from anim_reference_tool.operators import manager_external as bridge


def snapshot():
    return bridge._process_request({"action": "snapshot"})["state"]


def command(action, **args):
    response = bridge._process_request({
        "action": action, "args": args, "expect_project_token": context.project_token(),
    })
    assert response["ok"], response
    return response["state"]


def add_camera(scene, name, user_image):
    data = bpy.data.cameras.new(name)
    camera = bpy.data.objects.new(name, data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    slot = data.background_images.new()
    slot.image = user_image
    slot.alpha = .8
    data.show_background_images = False
    return data


def assert_backgrounds(camera, user_image, overlay_path=None):
    slots = camera.background_images
    assert len(slots) == (2 if overlay_path else 1)
    assert slots[0].image == user_image and abs(slots[0].alpha - .8) < 1e-6
    assert camera.show_background_images == bool(overlay_path)
    if overlay_path:
        assert Path(slots[1].image.filepath) == overlay_path
        assert abs(slots[1].alpha - .35) < 1e-6


def main(directory):
    addon.register()
    window = bpy.context.window
    scene_a = window.scene
    legacy = scene_a.animref_project
    legacy.project_name = 'Legacy Project'
    legacy.auto_sync = True
    legacy.project_filepath = str(directory / 'project.json')
    scene_a.animref_overlay_opacity = .35
    scene_a.frame_set(1)
    user_image = bpy.data.images.new('User background', width=2, height=2)
    camera_a = add_camera(scene_a, 'Camera A', user_image)
    cut = legacy.cuts.add()
    cut.uid = 'cut'
    paths = []
    for index in range(2):
        image = bpy.data.images.new(f'Fixture {index}', width=2, height=2)
        path = directory / f'{index}.png'
        paths.append(path)
        image.filepath_raw = str(path)
        image.file_format = 'PNG'
        image.save()
        asset = legacy.images.add()
        asset.uid, asset.name, asset.filepath = str(index), path.name, str(path)
        ref = cut.storyboard_items.add()
        ref.uid, ref.image_id, ref.duration = f'r{index}', asset.uid, 10
        ref.instruction = f'指示 {index}'
    cut.active_storyboard_index = 1
    scene_conflict = bpy.data.scenes.new('Conflict')
    scene_conflict.animref_project.project_name = 'Other Project'
    try:
        context.get_active_project()
    except RuntimeError as exc:
        assert scene_conflict.name in str(exc)
    else:
        raise AssertionError('Conflicting legacy Projects must stop migration')
    assert context.find_project_store() is None and len(legacy.images) == 2
    assert scene_conflict.animref_project.project_name == 'Other Project'
    bpy.data.scenes.remove(scene_conflict)

    legacy_path = directory / 'legacy.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(legacy_path))
    bpy.ops.wm.open_mainfile(filepath=str(legacy_path))
    window = bpy.context.window
    scene_a = window.scene
    legacy = scene_a.animref_project
    camera_a = scene_a.camera.data
    user_image = camera_a.background_images[0].image

    project = context.get_active_project()
    assert context.get_active_project() == project
    assert project.project_name == legacy.project_name and len(project.images) == 2
    assert project.cuts[0].active_storyboard_index == 1
    assert project.cuts[0].storyboard_items[0].instruction == '指示 0'
    assert snapshot()['display_reference_uid'] == 'r0'
    token = context.project_token()
    command('set_overlay_enabled', enabled=True)
    assert_backgrounds(camera_a, user_image, paths[0])

    scene_b = bpy.data.scenes.new('New Scene')
    camera_b = add_camera(scene_b, 'Camera B', user_image)
    scene_b.frame_set(15)
    window.scene = scene_b
    state = snapshot()
    assert (state['frame'], state['display_frame'], state['display_reference_uid']) == (15, 1, 'r0')
    assert state['project_token'] == token and state['project_filepath'] == legacy.project_filepath
    assert state['overlay_enabled'] and abs(state['overlay_opacity'] - .35) < 1e-6
    command('set_overlay_enabled', enabled=True)
    assert_backgrounds(camera_a, user_image)
    assert_backgrounds(camera_b, user_image, paths[0])

    scene_b.frame_set(16)
    assert snapshot()['display_reference_uid'] == 'r1'
    assert_backgrounds(camera_b, user_image, paths[1])
    # A frame change immediately after a Scene switch must work without a snapshot poll.
    window.scene = scene_a
    scene_a.frame_set(2)
    assert snapshot()['display_reference_uid'] == 'r0'
    window.scene = scene_b
    scene_b.frame_set(16)
    assert snapshot()['display_reference_uid'] == 'r0'
    scene_b.frame_set(17)
    assert snapshot()['display_reference_uid'] == 'r1'
    command('set_auto_sync', enabled=False)
    command('update_reference', index=1, uid='r1', duration=12, instruction='B で編集')
    command('save_project', path=project.project_filepath)
    window.scene = scene_a
    scene_a.frame_set(3)
    state = snapshot()
    assert state['display_reference_uid'] == 'r1' and state['display_frame'] == 17
    assert state['cuts'][0]['categories']['STORYBOARD'][1]['instruction'] == 'B で編集'
    assert legacy.cuts[0].storyboard_items[1].instruction == '指示 1'

    assert command('refresh_viewer')['display_reference_uid'] == 'r0'
    assert_backgrounds(camera_b, user_image)
    assert_backgrounds(camera_a, user_image, paths[0])
    window.scene = scene_b
    assert snapshot()['display_reference_uid'] == 'r0'
    bridge.camera_overlay_manager.end_session()
    assert not project.overlay_enabled and abs(project.overlay_opacity - .35) < 1e-6
    assert_backgrounds(camera_a, user_image)
    bpy.data.scenes.remove(scene_a)
    path = directory / 'shared.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(path))

    bpy.ops.wm.open_mainfile(filepath=str(legacy_path))
    assert context.find_project_store() is None
    assert context.get_active_project().cuts[0].storyboard_items[1].instruction == '指示 1'
    bpy.ops.wm.open_mainfile(filepath=str(path))
    assert context.project_token() != token
    restored = context.get_active_project()
    assert len(bpy.data.scenes) == 1 and len(restored.images) == 2
    assert restored.project_filepath == str(directory / 'project.json')
    assert restored.cuts[0].storyboard_items[1].instruction == 'B で編集'
    assert restored.cuts[0].storyboard_items[1].duration == 12
    assert restored.cuts[0].active_storyboard_index == 1
    assert not restored.overlay_enabled and abs(restored.overlay_opacity - .35) < 1e-6
    previous = context.project_token()
    assert command('load_project', path=restored.project_filepath)['project_token'] != previous
    stale = bridge._process_request({"action": "add_cut", "expect_project_token": previous})
    assert stale["code"] == "PROJECT_CHANGED" and len(restored.cuts) == 1
    addon.unregister()


with TemporaryDirectory(prefix='animref_f1_') as directory:
    main(Path(directory))
print('PASS: Blender F-1 migration, Scene/Project separation, camera overlay, blend and JSON reload')
