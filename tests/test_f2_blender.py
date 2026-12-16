"""Blender background test for RNA removal, shared Scene state and user images."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/addons"))
import anim_reference_tool as addon
from anim_reference_tool.core import project_context
from anim_reference_tool.operators import manager_external as bridge


def command(action, **args):
    return bridge._process_request(dict(action=action, args=args,
                                        expect_project_token=project_context.project_token()))


def test(directory):
    path = directory / 'shared-user-image.png'
    user_image = bpy.data.images.new('User image', width=4, height=4)
    user_image.filepath_raw = str(path)
    user_image.file_format = 'PNG'
    user_image.save()
    disk_data = path.read_bytes()

    window = bpy.context.window
    first = window.scene
    camera = first.camera.data
    slot = camera.background_images.new()
    slot.image = user_image
    slot.alpha = .7
    material = bpy.data.materials.new('User material')
    material.use_nodes = True
    texture = material.node_tree.nodes.new('ShaderNodeTexImage')
    texture.image = user_image

    extra = directory / 'unused.png'
    extra.write_bytes(disk_data)
    assert command('import_images', paths=[str(path), str(extra)])['ok']
    project = project_context.get_active_project()
    uid = project.images[0].uid
    assert command('add_cut')['ok']
    assert command('add_reference', image_id=uid)['ok']
    assert command('refresh_viewer')['state']['display_reference_uid']
    assert command('set_overlay_enabled', enabled=True)['ok']
    owned = camera.background_images[1].image
    assert not command('remove_images', uids=[uid])['ok']
    assert camera.background_images[1].image == owned
    assert command('remove_images', uids=[project.images[1].uid])['ok']
    assert camera.background_images[1].image == owned and extra.read_bytes() == disk_data
    assert command('remove_reference', index=0, uid=project.cuts[0].storyboard_items[0].uid)['ok']

    window.scene = bpy.data.scenes.new('F-2 Scene')
    reply = command('remove_images', uids=[uid])
    assert reply['ok'] and not reply['state']['images']
    window.scene = first
    assert not project.images and path.read_bytes() == disk_data
    assert texture.image == user_image and camera.background_images[0].image == user_image
    assert abs(camera.background_images[0].alpha - .7) < 1e-6
    assert command('import_images', paths=[str(path)])['ok']
    assert len(project.images) == 1 and project.images[0].uid != uid


addon.register()
try:
    with TemporaryDirectory(prefix='animref_f2_blender_') as directory:
        test(Path(directory))
finally:
    addon.unregister()
print('PASS F-2 Blender background: shared RNA, source file, user camera/material image and reimport')
