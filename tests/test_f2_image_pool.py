"""F2-T01–T14 with the real manager and bridge, fake RNA, and Qt method contracts."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace as NS

from test_scene_switch_contract import functions

ADDON = Path(__file__).resolve().parents[1] / 'scripts/addons/anim_reference_tool'


class Collection(list):
    def __init__(self, factory):
        super().__init__()
        self.factory = factory

    def add(self):
        value = self.factory()
        self.append(value)
        return value

    def remove(self, index):
        del self[index]

    def move(self, source, destination):
        self.insert(destination, self.pop(source))


def make_cut():
    return NS(uid='', name='', timeline_start=1, storyboard_items=Collection(NS),
              layout_items=Collection(NS), keyframe_items=Collection(NS),
              active_storyboard_index=0, active_layout_index=0, active_keyframe_index=0)


class ImageStore(dict):
    def load(self, path, check_existing):
        assert check_existing
        return self.setdefault(path, NS(size=(4, 4)))


def load_bridge():
    # Load the actual Project context, image/reference managers and JSON codec.
    addon = ModuleType('anim_reference_tool')
    addon.__path__ = [str(ADDON)]
    bpy = ModuleType('bpy')
    app = ModuleType('bpy.app')
    handlers = ModuleType('bpy.app.handlers')
    handlers.persistent = lambda fn: fn
    app.handlers = handlers
    bpy.app = app
    bpy.types = NS(Operator=object)
    bpy.path = NS(abspath=lambda path: path)
    image_store = ImageStore()
    bpy.data = NS(images=image_store)
    sys.modules.update({'anim_reference_tool': addon, 'bpy': bpy, 'bpy.app': app,
                        'bpy.app.handlers': handlers})
    module_name = 'anim_reference_tool.managers.camera_overlay_manager'
    overlay = ModuleType(module_name)
    overlay.sync_overlay = lambda *_: None
    overlay.clear_owned_overlays = lambda: None
    sys.modules[module_name] = overlay
    operators = ModuleType('anim_reference_tool.operators')
    operators.__path__ = [str(ADDON / 'operators')]
    sys.modules[operators.__name__] = operators
    from anim_reference_tool.operators import manager_external as bridge
    return bpy, image_store, bridge


def test_bridge(root):
    bpy, image_store, bridge = load_bridge()
    first = NS(name='A', frame_current=1, as_pointer=lambda: 1)
    second = NS(name='B', frame_current=10, as_pointer=lambda: 2)
    bpy.context = NS(window=NS(scene=first))
    project = NS(project_name='F2', project_filepath='', active_image_index=0,
                 active_cut_index=0, active_category='STORYBOARD', auto_sync=False,
                 overlay_enabled=True, overlay_opacity=.25, fps=24,
                 cuts=Collection(make_cut), images=Collection(NS))
    bpy.data.texts = [NS(library=None, get=lambda key: True, animref_project=project)]

    def request(action, **args):
        return bridge._process_request(dict(action=action, args=args,
                                            expect_project_token=bridge.project_token()))

    def state():
        return request('snapshot')['state']

    def remove(*uids):
        return request('remove_images', uids=list(uids))

    def ids():
        return [image.uid for image in project.images]

    names = ['current', 'other_cut', 'other_category', 'single', 'batch1', 'batch2', 'keep']
    paths = {name: root / f'{name}.png' for name in names}
    for path in paths.values():
        path.write_bytes(b'fixture image')
    assert request('import_images', paths=[str(path) for path in paths.values()])['ok']
    uid = dict(zip(names, ids()))
    original_file = str(paths['single'])
    original_image = image_store[original_file]
    for name in ('C001', 'C002'):
        cut = project.cuts.add()
        cut.uid = cut.name = name
    a, b = project.cuts
    refs = ((a.storyboard_items, 'current'), (b.storyboard_items, 'other_cut'),
            (a.layout_items, 'other_category'), (b.keyframe_items, 'other_category'),
            (b.keyframe_items, 'other_category'))
    for index, (collection, name) in enumerate(refs):
        ref = collection.add()
        ref.uid = f'ref-{index}'
        ref.image_id = uid[name]
        ref.duration = 12
        ref.instruction = '指示'

    before = state()
    for name, usages in (
            ('current', [('C001', 'STORYBOARD', 1)]),
            ('other_cut', [('C002', 'STORYBOARD', 1)]),
            ('other_category', [('C001', 'LAYOUT', 1), ('C002', 'KEYFRAME', 2)])):
        rejected = remove(uid[name])
        assert not rejected['ok'] and rejected['state'] == before
        assert [(entry['cut_name'], entry['category'], entry['count'])
                for entry in rejected['image_usage']] == usages
        assert {entry['image_name'] for entry in rejected['image_usage']} == {f'{name}.png'}
    assert not remove(uid['single'], uid['current'])['ok']  # F2-T06
    for invalid in ([uid['single'], 'missing'], [uid['single']] * 2, [],
                    [uid['single'], 1], {'uid': uid['single']}):
        rejected = request('remove_images', uids=invalid)
        assert not rejected['ok'] and rejected['state'] == before  # F2-T07

    project.active_image_index = names.index('keep')
    assert remove(uid['single'])['ok']  # F2-T01
    assert ids() == [uid[name] for name in names if name != 'single']
    assert project.images[project.active_image_index].uid == uid['keep']
    assert paths['single'].read_bytes() == b'fixture image'  # F2-T08
    assert image_store[original_file] is original_image
    assert request('import_images', paths=[original_file])['ok']  # F2-T09
    replacement = project.images[-1].uid
    assert replacement != uid['single'] and project.images[-1].filepath == original_file
    assert not remove(uid['single'])['ok']
    assert request('import_images', paths=[original_file])['ok'] and ids().count(replacement) == 1

    token = bridge.project_token()
    bpy.context.window.scene = second
    result = remove(uid['batch2'], uid['batch1'])  # F2-T02, F2-T11
    assert result['ok'] and result['state']['scene'] == 'B'
    assert result['state']['project_token'] == token
    bpy.context.window.scene = first
    remaining = [uid[name] for name in names if name not in ('single', 'batch1', 'batch2')]
    assert ids() == remaining + [replacement]
    for key in ('cuts', 'active_cut_index', 'active_category', 'auto_sync', 'overlay_enabled',
                'overlay_opacity', 'display_reference_uid'):
        assert state()[key] == before[key]

    filepath = str(root / 'project.json')
    assert request('save_project', path=filepath)['ok']
    assert request('load_project', path=filepath)['ok']  # F2-T10
    assert ids() == remaining + [replacement] and state()['cuts'] == before['cuts']
    stale = bridge._process_request(dict(action='remove_images', args={'uids': [uid['keep']]},
                                         expect_project_token=token))
    assert stale['code'] == 'PROJECT_CHANGED' and uid['keep'] in ids()  # F2-T13
    print('PASS F2-T01-T11, T13: validation, protection, reimport, JSON and shared Project')


def test_qt_methods():
    qt = 'qt/qt_manager_app.py'
    buttons = NS(Yes=1, No=2)
    result = [buttons.No]

    class Dialog:
        Icon = NS(Question=1)
        StandardButton = buttons

        def __init__(self, parent):
            pass

        def __getattr__(self, name):
            assert name.startswith('set')
            return lambda *_: None

        def exec(self):
            return result[0]

        def deleteLater(self):
            pass

    scope = dict(json=json, QMessageBox=Dialog,
                 Qt=NS(ItemDataRole=NS(UserRole=1), TextFormat=NS(PlainText=1)))
    key, = functions(qt, ['manager_data_key'], scope)
    remove, apply = functions(qt, ['_remove_selected_images', '_apply_snapshot'], scope, 'ManagerWindow')
    calls = []
    asset = NS(text=lambda: 'sample.png', data=lambda _: 'sample')
    previous = dict(project_token='shared', project='P', scene='A', scene_token='1', frame=1,
                    images=[{'uid': 'sample'}], cuts=[])
    incoming = dict(previous, images=[], scene='B', scene_token='2')
    manager = object()
    ui = NS(state=previous, pending=None, demo=False, _blocked_project_change=False,
            assets=NS(selectedItems=lambda: [asset]), command=lambda *a, **kw: calls.append((a, kw)),
            _apply_asset_removals=lambda old, new: old is previous and new is incoming,
            _manager_page=manager, _pages=NS(currentWidget=lambda: manager),
            _manager_data_key=key(previous), project_label=NS(setText=lambda _: None),
            _viewer_page=NS(set_snapshot=lambda _: None))
    remove(ui)
    assert not calls and ui.state is previous  # F2-T12
    result[0] = buttons.Yes
    remove(ui)
    assert calls == [(('remove_images',), {'uids': ['sample']})]
    # The fake has no _render(). Rebuilding would reset the actual form.
    assert apply(ui, incoming) and ui.state is incoming and not ui._manager_needs_render
    assert ui._manager_data_key == key(incoming)  # F2-T14
    print('PASS F2-T12, T14: cancel sends no request; deletion bypasses editor rebuild')


if __name__ == '__main__':
    with TemporaryDirectory(prefix='animref_f2_') as directory:
        test_bridge(Path(directory))
    test_qt_methods()
