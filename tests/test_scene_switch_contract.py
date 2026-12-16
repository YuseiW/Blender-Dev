"""F-1 Qt snapshot and Timeline contracts without Blender or Qt."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'scripts/addons/anim_reference_tool'


def functions(path, names, scope, cls=None):
    tree = ast.parse((BASE / path).read_text(encoding='utf-8-sig'))
    parent = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                  and node.name == cls) if cls else tree
    nodes = [node for node in parent.body if isinstance(node, ast.FunctionDef)
             and node.name in names]
    assert {node.name for node in nodes} == set(names)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), path, 'exec'), scope)
    return [scope[name] for name in names]


def test_qt_snapshot():
    path = 'qt/qt_manager_app.py'
    scope = dict(json=json, QApplication=NS(activeModalWidget=lambda: None))
    key, = functions(path, ['manager_data_key'], scope)
    apply, = functions(path, ['_apply_snapshot'], scope, 'ManagerWindow')
    a = dict(project_token='one', project='Project', scene='A', scene_token='1',
             frame=1, display_frame=1, state_version=1, images=['img'],
             cuts=['cut'], project_filepath='saved.json')
    b = dict(a, scene='B', scene_token='2', frame=70, state_version=2)
    other = dict(b, project_token='two', state_version=3)
    events = []
    manager = object()
    viewer = NS(set_snapshot=lambda state: events.append(('viewer', state)))
    ui = NS(state=a, _manager_page=manager, _viewer_page=viewer,
            _pages=NS(currentWidget=lambda: manager), _manager_data_key=key(a),
            _editor_update_for_save=lambda: {'instruction': '未適用'},
            _clear_project_intents=lambda: events.append('clear intents'),
            _set_status=lambda *args: events.append('status'),
            project_label=NS(setText=lambda _: None),
            selected_uid='ref', ref_index=0,
            _render=lambda: events.append('render'))
    assert apply(ui, b)
    assert ui.state is b and ui.selected_uid == 'ref' and ui.ref_index == 0
    assert events == [('viewer', b)] and not ui._manager_needs_render
    assert not apply(ui, a) and ui.state is b  # Delayed IPC/live snapshot.
    assert not apply(ui, other) and ui.state is b and ui._blocked_project_change
    assert events[-2:] == ['clear intents', 'status']
    assert apply(ui, other, allow_project_change=True)  # Explicit Load ACK.
    assert ui.selected_uid is None and ui.ref_index == -1 and events[-1] == 'render'
    assert not ui._blocked_project_change


def test_display_context():
    path = 'managers/timeline_manager.py'
    identity = ['one']
    scope = dict(_display_context=None, project_token=lambda: identity[0],
                 get_reference_collection=lambda cut, cat: cut.refs,
                 find_image_by_uid=lambda p, uid: next(
                     (asset for asset in p.images if asset.uid == uid), None))
    _, _, display = functions(path, ['find_reference_at_frame',
        'resolve_reference_at_frame', 'display_reference'], scope)
    assets = [NS(uid='a'), NS(uid='b')]
    r1 = NS(uid='r1', image_id='a', duration=10)
    r2 = NS(uid='r2', image_id='b', duration=10)
    cut = NS(uid='cut', timeline_start=1, refs=[r1, r2])
    project = NS(cuts=[cut], images=assets, active_cut_index=0,
                 active_category='STORYBOARD', auto_sync=True)
    a = NS(as_pointer=lambda: 1, frame_current=1)
    b = NS(as_pointer=lambda: 2, frame_current=15)
    assert display(project, a) == (1, r1, assets[0])
    assert display(project, b) == (1, r1, assets[0])
    assert display(project, b) == (1, r1, assets[0])
    b.frame_current = 16
    assert display(project, b) == (16, r2, assets[1])
    project.auto_sync = False
    assert display(project, a) == (16, r2, assets[1])
    a.frame_current = 2
    cut.refs.reverse()
    assert display(project, a) == (16, r2, assets[1])
    assert display(project, a, explicit=True) == (2, r2, assets[1])
    cut.refs.reverse()
    project.active_category = 'LAYOUT'
    assert display(project, a) == (2, r1, assets[0])
    identity[0] = 'two'
    assert display(project, b) == (16, r2, assets[1])


if __name__ == '__main__':
    test_qt_snapshot()
    test_display_context()
    print('PASS: shared Timeline display, Qt draft preservation, Project and stale snapshot guards')
