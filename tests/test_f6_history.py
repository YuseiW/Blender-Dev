"""F-6 metadata history, real IPC routing and transaction tests with fake RNA."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import patch

from test_f2_image_pool import load_bridge
from test_f3_project import Stores


def run(root):
    bpy, _, bridge = load_bridge()
    from anim_reference_tool.storage import project_io

    context = bridge.project_context
    a = NS(name='A', frame_current=1, as_pointer=lambda: 1)
    b = NS(name='B', frame_current=9, as_pointer=lambda: 2)
    bpy.context = NS(window=NS(scene=a))
    bpy.data.texts = Stores()
    initial = bpy.data.texts.new('F-6')
    initial[context._STORE_MARKER] = True

    def command(action, **args):
        return bridge._process_request(dict(action=action, args=args,
                                            expect_project_token=context.project_token()))

    def state():
        return command('snapshot')['state']

    def materials():
        return project_io.capture_materials(context.get_active_project())

    def step(direction, version=None):
        version = state()['history']['version'] if version is None else version
        return command(direction, history_version=version)

    def round_trip(action, **args):
        before = materials()
        old_version = state()['history']['version']
        response = command(action, **args)
        assert response['ok'], response
        after = materials()
        assert before != after and response['state']['history']['version'] == old_version + 1
        assert step('undo')['ok'] and materials() == before
        assert step('redo')['ok'] and materials() == after
        return response['state']

    assert not state()['history']['undo'] and not step('undo')['ok']  # F6-T17
    paths = []
    for index in range(51):
        path = root / f'{index:02}.png'
        path.write_bytes(b'untouched image')
        paths.append(str(path))
    round_trip('import_images', paths=paths[:1])  # F6-T01
    round_trip('import_images', paths=paths[1:])  # F6-T09
    uid = [asset['uid'] for asset in state()['images']]
    round_trip('remove_images', uids=[uid[-1]])  # F6-T02
    round_trip('remove_images', uids=uid[-3:-1])  # F6-T11
    assert all(Path(path).read_bytes() == b'untouched image' for path in paths)  # F6-T32
    cut_state = round_trip('add_cut')  # F6-T03
    cut = cut_state['cuts'][0]['uid']
    round_trip('update_cut', name='Changed cut', timeline_start=6)  # F6-T05
    round_trip('add_reference', image_id=uid[0])  # F6-T06
    first_ref = state()['cuts'][0]['categories']['STORYBOARD'][0]['uid']
    round_trip('add_references', cut_uid=cut, category='STORYBOARD',
               expected_refs=[first_ref], insertion_index=0, uids=[uid[3], uid[2], uid[1]])  # F6-T10
    refs = state()['cuts'][0]['categories']['STORYBOARD']
    round_trip('reorder_reference', index=0, uid=refs[0]['uid'], to_index=2)  # F6-T07
    current = state()['cuts'][0]['categories']['STORYBOARD'][0]['uid']
    round_trip('update_reference', index=0, uid=current, duration=7, instruction='work')  # F6-T08
    round_trip('remove_reference', index=0, uid=current)
    assert step('undo')['ok']  # Restore the removed reference before deleting the cut.
    previous = materials()
    assert command('remove_cut')['ok'] and materials()['cuts'] == []
    assert not state()['history']['redo']  # F6-T12
    bpy.context.window.scene = b
    assert step('undo')['ok'] and materials() == previous  # F6-T04, T18
    b.frame_current = 29
    before = state()
    assert before['history']['redo'] and before['frame'] == 29  # F6-T13
    assert command('set_auto_sync', enabled=True)['ok']
    assert command('select_category', category='LAYOUT')['ok']
    assert command('select_category', category='STORYBOARD')['ok']
    assert command('add_reference', image_id=uid[0])['ok']  # Existing reference, no change.
    assert not command('remove_images', uids=[uid[0]])['ok']  # Active reference.
    assert state()['history'] == before['history']  # F6-T14, T15, T36
    assert step('redo')['ok'] and state()['auto_sync'] and state()['frame'] == 29
    assert step('undo')['ok']

    path = root / 'saved.json'
    version = state()['history']['version']
    assert command('save_project', path=str(path))['ok']
    saved = state()
    assert not saved['project_dirty'] and saved['history']['version'] == version  # F6-T22
    assert command('update_reference', index=0, uid=current, duration=9, instruction='changed')['ok']
    dirty = state()
    assert dirty['project_dirty']
    assert step('undo')['state']['project_dirty'] is False  # F6-T23
    assert step('redo')['state']['project_dirty'] is True  # F6-T24
    assert not step('undo', version=dirty['history']['version'])['ok']  # F6-T31
    assert state()['project_filepath'] == str(path)

    next_path = root / 'save_as.json'
    update = dict(index=0, uid=current, expected_duration=9, expected_instruction='changed',
                  duration=13, instruction='saved draft')
    assert command('save_project', path=str(next_path), ref_update=update)['ok']
    disk = next_path.read_bytes()
    undo_state = step('undo')['state']
    assert undo_state['cuts'][0]['categories']['STORYBOARD'][0]['instruction'] == 'changed'
    assert undo_state['project_filepath'] == str(next_path) and undo_state['project_dirty']
    assert next_path.read_bytes() == disk  # F6-T35
    assert not step('redo')['state']['project_dirty']

    old_store = context.find_project_store()
    before = state()
    def fail_restore(project, data, *args, **kwargs):
        project.images.clear()
        raise RuntimeError('restore fixture')
    with patch.object(project_io, '_apply_project_data', fail_restore):
        try:
            step('undo')
        except RuntimeError:
            pass
        else:
            raise AssertionError('restore fault must be visible')
    assert context.find_project_store() is old_store and state() == before  # F6-T30
    assert len(bpy.data.texts) == 1

    with patch.object(bridge.camera_overlay_manager, 'end_session', create=True):
        bridge._process = object()
        bridge._cleanup()
    assert state()['history'] == before['history']  # F6-T34
    context.get_active_project().cuts[0].name = 'external mutation'
    assert not step('undo', version=before['history']['version'])['ok']
    assert not state()['history']['undo'] and '外でProject' in state()['history']['notice']  # F6-T33

    for index in range(53):
        assert command('update_cut', name=f'Edit {index}', timeline_start=6)['ok']
    for _ in range(50):
        assert step('undo')['ok']
    assert not state()['history']['undo'] and state()['cuts'][0]['name'] == 'Edit 2'  # F6-T16
    assert step('redo')['ok']

    old_token = context.project_token()
    old_version = state()['history']['version']
    try:
        command('load_project', path=str(root / 'missing.json'))
    except (OSError, ValueError):
        pass
    else:
        raise AssertionError('opening a missing file must fail')
    assert state()['history']['version'] == old_version
    assert command('load_project', path=str(next_path))['ok']
    assert not state()['history']['undo'] and not state()['history']['redo']  # F6-T20
    stale = bridge._process_request(dict(action='undo', args={'history_version': old_version},
                                        expect_project_token=old_token))
    assert stale['code'] == 'PROJECT_CHANGED'  # F6-T29
    assert command('add_cut')['ok']
    prior = state()
    try:
        command('create_project', name='', expected_revision=prior['project_revision'])
    except ValueError:
        pass
    else:
        raise AssertionError('invalid Project name must fail')
    assert state()['history'] == prior['history']
    assert command('create_project', name='New', expected_revision=prior['project_revision'])['ok']
    assert not state()['history']['undo'] and not state()['history']['redo']  # F6-T19
    print('PASS F-6 IPC: edit units, limit, branches, selection, saved baseline, stale requests and staged rollback')


if __name__ == '__main__':
    with TemporaryDirectory(prefix='animref_f6_') as directory:
        run(Path(directory))
