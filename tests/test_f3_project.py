"""F-3 project lifecycle and Manager save/confirm contracts without Blender or Qt."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import patch

from test_f2_image_pool import Collection, load_bridge, make_cut
from test_scene_switch_contract import functions


class Store(dict):
    library = None

    def __init__(self):
        super().__init__()
        self.animref_project = NS(
            project_name='Untitled Project', project_filepath='', fps=24,
            active_image_index=0, active_cut_index=0, active_category='STORYBOARD',
            auto_sync=False, overlay_enabled=False, overlay_opacity=.5, json_baseline='',
            images=Collection(NS), cuts=Collection(make_cut),
        )


class Stores(list):
    def new(self, name):
        store = Store()
        self.append(store)
        return store


def test_project(root):
    bpy, _, bridge = load_bridge()
    from anim_reference_tool.storage import project_io
    context = bridge.project_context
    a = NS(name='A', frame_current=1, as_pointer=lambda: 1)
    b = NS(name='B', frame_current=19, as_pointer=lambda: 2)
    bpy.context = NS(window=NS(scene=a))
    bpy.data.texts = Stores()
    initial = bpy.data.texts.new('old')
    initial[context._STORE_MARKER] = True

    def command(action, **args):
        return bridge._process_request(dict(action=action, args=args,
                                            expect_project_token=context.project_token()))

    def state():
        return command('snapshot')['state']

    def create(name, **args):
        args.setdefault('expected_revision', state()['project_revision'])
        return command('create_project', name=name, **args)

    assert not state()['project_dirty']
    token = context.project_token()
    first = create('  新規  ')['state']  # F3-T01
    assert first['project'] == '新規' and first['fps'] == 24 and not first['project_dirty']
    assert not first['project_filepath'] and not first['cuts'] and not first['images']
    assert first['project_token'] != token and len(bpy.data.texts) == 1

    path = root / 'empty.json'
    assert command('save_project', path=str(path))['ok']
    before = path.read_bytes()
    assert json.loads(before)['images'] == json.loads(before)['cuts'] == []
    assert command('load_project', path=str(path))['ok']  # F3-T09
    assert not state()['project_dirty']
    previous = context.project_token()
    assert create('Different')['ok'] and path.read_bytes() == before  # F3-T02
    assert not state()['project_filepath'] and state()['display_reference_uid'] is None
    stale = bridge._process_request(dict(action='add_cut', expect_project_token=previous))
    assert stale['code'] == 'PROJECT_CHANGED' and not state()['cuts']  # F3-T13
    bpy.context.window.scene = b
    assert state()['project'] == 'Different' and not state()['project_dirty']  # F3-T10
    b.frame_current = 25
    assert not state()['project_dirty']  # F3-T17
    assert command('set_auto_sync', enabled=True)['ok'] and not state()['project_dirty']

    image_path = root / 'image.png'
    image_path.write_bytes(b'image data')
    assert command('import_images', paths=[str(image_path)])['ok'] and state()['project_dirty']
    uid = state()['images'][0]['uid']
    assert command('add_cut')['ok']
    assert command('add_reference', image_id=uid)['ok']
    ref = state()['cuts'][0]['categories']['STORYBOARD'][0]
    save_path = root / 'current.json'
    saved = command('save_project', path=str(save_path))['state']
    assert not saved['project_dirty']
    update = dict(index=0, uid=ref['uid'], expected_duration=1, duration=8,
                  expected_instruction='', instruction='draft')
    disk = save_path.read_bytes()
    with patch.object(project_io.os, 'replace', side_effect=PermissionError('write failure')):
        try:
            command('save_project', path=str(save_path), ref_update=update)
        except PermissionError:
            pass
        else:
            raise AssertionError('expected save error')
    assert save_path.read_bytes() == disk and not list(root.glob('*.tmp'))
    assert state()['cuts'] == saved['cuts'] and not state()['project_dirty']  # F3-T07
    assert command('update_reference', index=0, uid=ref['uid'], duration=4, instruction='other')['ok']
    assert state()['project_dirty']
    rejected = create('Unexpected', expected_revision=saved['project_revision'])
    assert not rejected['ok'] and state()['project'] == 'Different'
    rejected_save = command('save_project', path=str(save_path), expected_revision=saved['project_revision'])
    assert not rejected_save['ok'] and save_path.read_bytes() == disk

    old = state()
    old_store = context.find_project_store()
    with patch.object(context, '_copy_data', side_effect=RuntimeError('injected staging failure')):
        try:
            create('Cannot be created')
        except RuntimeError:
            pass
        else:
            raise AssertionError('expected staging error')
    assert context.find_project_store() is old_store and len(bpy.data.texts) == 1
    assert state() == old and image_path.read_bytes() == b'image data'  # F3-T15, T16
    for invalid in (' ', 'x' * 129, '\x00name', None):
        try:
            create(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError('invalid names must be rejected')
        assert state() == old
    print('PASS: F-3 staging, JSON round-trip, dirty state, save rollback and stale requests')


def test_manager():
    functions_path = 'qt/qt_manager_app.py'
    scope = dict(QInputDialog=NS(), QLineEdit=NS(EchoMode=NS(Normal=0)),
                 DEFAULT_PROJECT_FPS=24, DEFAULT_PROJECT_NAME='Untitled Project',
                 validate_project_name=lambda name: name.strip())
    new, finish, save = functions(functions_path, ['_new_project', '_finish_new_project_step',
        '_save_project'], scope, 'ManagerWindow')
    source = dict(project_token='old', project_revision='revision', project_dirty=False, project_filepath='')
    args = []
    choices = []
    draft = [None]
    path = ['']
    answer = [('New', False)]
    scope['QInputDialog'].getText = lambda *_: answer[0]
    ui = NS(demo=False, state=source, pending=None, _blocked_project_change=False,
            _new_after_save=None, _set_status=lambda *_: None,
            _editor_update_for_save=lambda: draft[0],
            _confirm_new_project=lambda: choices.pop(0),
            _choose_project_save_path=lambda: path[0],
            _set_project_edit_busy=lambda value: setattr(ui, 'busy', value),
            _save_project_as=lambda: args.append(('save_as', {})))

    def command(action, **kwargs):
        ui.pending = 'pending'
        ui._pending_action = action
        args.append((action, kwargs))

    ui.command = command
    ui._submit_project_save = lambda dest, **kw: command('save_project', path=dest, **kw)
    new(ui)  # F3-T05
    assert not args and ui.state is source
    answer[0] = ('New', True)
    draft[0] = {'instruction': 'draft'}
    choices.extend(['cancel', 'save'])
    new(ui)  # F3-T11 cancel
    new(ui)  # F3-T06 canceled Save As
    assert not args and ui.state is source and draft[0]
    choices.append('save')
    path[0] = 'old.json'
    new(ui)
    assert args == [('save_project', {'path': 'old.json', 'expected_revision': 'revision'})]
    new(ui)  # F3-T18
    assert len(args) == 1
    ui.pending = None
    finish(ui, False)  # F3-T07, or a missing/invalid ACK
    assert len(args) == 1 and not ui.busy and ui._new_after_save is None and draft[0]
    choices.append('save')
    new(ui)
    ui.pending = None
    ui.state = dict(source, project_revision='saved')
    finish(ui, True)  # F3-T03
    assert args[-1] == ('create_project', {'name': 'New', 'expected_revision': 'saved'}) and ui.busy
    ui.pending = None
    finish(ui, True)
    assert not ui.busy
    save(ui)  # F3-T08
    assert args[-1][0] == 'save_as'
    choices.append('discard')
    new(ui)  # F3-T04, T11 discard
    assert args[-1] == ('create_project', {'name': 'New', 'expected_revision': 'saved'})
    ui.pending = None
    finish(ui, True)
    draft[0] = None
    new(ui)  # F3-T17 clean snapshot doesn't ask for confirmation.
    assert args[-1][0] == 'create_project' and not choices
    print('PASS: F-3 confirm, Save As cancellation, ACK sequencing, draft and repeated click contracts')


if __name__ == '__main__':
    with TemporaryDirectory(prefix='animref_f3_') as directory:
        test_project(Path(directory))
    test_manager()
