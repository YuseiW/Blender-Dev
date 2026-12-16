"""F-5 background test of batch insertion and rollback with Blender RNA."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/addons"))
import anim_reference_tool as addon
from anim_reference_tool.core import project_context
from anim_reference_tool.managers import reference_manager
from anim_reference_tool.operators import manager_external as bridge


def command(action, **args):
    return bridge._process_request(dict(action=action, args=args,
                                        expect_project_token=project_context.project_token()))


def test(root):
    image = bpy.data.images.new('RNA fixture', width=2, height=2)
    image_path = str(root / 'asset.png')
    image.filepath_raw = image_path
    image.file_format = 'PNG'
    image.save()
    project = project_context.get_active_project()
    for index in range(105):
        asset = project.images.add()
        asset.uid, asset.name, asset.filepath = f'i{index}', f'Asset {index}', image_path

    result = command('add_cut')
    assert result['ok']
    cut_uid = result['state']['cuts'][0]['uid']
    cut = project.cuts[0]
    refs = cut.storyboard_items
    before = command('add_reference', image_id='i88')
    assert before['ok']
    refs[0].duration = 24
    refs[0].instruction = '既存の指示'
    original = refs[0].uid
    bpy.context.window.scene = bpy.data.scenes.new('Scene B')

    def insert(uids, slot):
        return command('add_references', uids=uids, cut_uid=cut_uid, category='STORYBOARD',
                       insertion_index=slot, expected_refs=[ref.uid for ref in refs])

    result = insert([f'i{i}' for i in reversed(range(100))], 0)
    assert result['reference_counts'] == dict(added=99, duplicates=1, failed=0)
    expected = [f'i{i}' for i in range(100) if i != 88] + ['i88']
    assert [ref.image_id for ref in refs] == expected
    assert (refs[-1].uid, refs[-1].duration, refs[-1].instruction) == (original, 24, '既存の指示')
    assert cut.active_storyboard_index == 98

    append = reference_manager._append_reference

    def fail_second(collection, uid):
        if uid == 'i102':
            collection.add()
            raise RuntimeError('injected RNA property failure')
        return append(collection, uid)

    with patch.object(reference_manager, '_append_reference', side_effect=fail_second):
        assert not insert(['i101', 'i102', 'i103'], 5)['ok']
    assert [ref.image_id for ref in refs] == expected and cut.active_storyboard_index == 98
    assert insert(['i104', 'i103'], 10)['ok']
    expected[10:10] = ['i103', 'i104']
    assert [ref.image_id for ref in refs] == expected
    path = str(root / 'roundtrip.json')
    assert command('save_project', path=path)['ok']
    loaded = command('load_project', path=path)
    assert loaded['ok']
    snapshot_refs = loaded['state']['cuts'][0]['categories']['STORYBOARD']
    assert [ref['image_id'] for ref in snapshot_refs] == expected
    assert snapshot_refs[-1]['instruction'] == '既存の指示' and snapshot_refs[-1]['duration'] == 24
    assert Path(image_path).is_file() and bpy.data.images.get('RNA fixture') == image


addon.register()
try:
    with TemporaryDirectory(prefix='animref_f5_blender_') as directory:
        test(Path(directory))
finally:
    addon.unregister()
print('PASS F-5 Blender: real RNA batch, insert, rollback, Scene sharing and JSON round-trip')
