"""F-4 startup and preconnection contracts without Blender or PySide6."""
import ast
from pathlib import Path
from types import SimpleNamespace as NS
from uuid import uuid4

from test_scene_switch_contract import BASE, functions

QT = 'qt/qt_manager_app.py'


def test_startup():
    tree = ast.parse((BASE / QT).read_text(encoding='utf-8'))
    window = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                  and node.name == 'ManagerWindow')
    setup = next(node for node in window.body if isinstance(node, ast.FunctionDef)
                 and node.name == '_setup_page_switcher')
    page_calls = [node for stmt in setup.body for node in ast.walk(stmt)
                  if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                  and node.func.attr == '_set_page']
    default = next(call for call in page_calls if any(
        arg.arg == 'refresh' and isinstance(arg.value, ast.Constant) and arg.value.value is False
        for arg in call.keywords))
    assert default.args[0].value == 'viewer'

    calls = []
    scope = dict(Path=Path, time=NS(monotonic=lambda: 100), super=lambda: NS(__init__=lambda: None),
                 QTimer=lambda parent: NS(timeout=NS(connect=lambda _: None),
                                          setTimerType=lambda _: None,
                                          start=lambda _: calls.append('poller started')),
                 Qt=NS(TimerType=NS(PreciseTimer=object())), LIVE_INTERVAL_MS=40,
                 STYLE='', demo_data=lambda: {'project': 'Demo'})
    init, = functions(QT, ['__init__'], scope, 'ManagerWindow')

    def make_window():
        return NS(_setup_ui=lambda: calls.append('Manager constructed'),
                  _setup_page_switcher=lambda: calls.append('pages constructed'),
                  _manager_page=NS(setEnabled=lambda enabled: calls.append(('editor', enabled))),
                  _setup_history_shortcuts=lambda: None,
                  _poll=lambda: None, _render=lambda: calls.append('rendered'),
                  _set_status=lambda *_: None, command=lambda action: calls.append(action),
                  setWindowTitle=lambda _: None, resize=lambda *_: None,
                  setMinimumSize=lambda *_: None, setStyleSheet=lambda _: None)

    init(make_window(), 'session')
    assert calls == ['Manager constructed', 'pages constructed', ('editor', False),
                     'snapshot', 'poller started']
    calls.clear()
    demo = make_window()
    init(demo, demo=True)
    assert demo.state == {'project': 'Demo'}
    assert calls == ['Manager constructed', 'pages constructed', 'rendered']


def test_connection_gates():
    requests = []
    scope = dict(time=NS(monotonic=lambda: 100), uuid4=uuid4, LIVE_SCHEMA=2,
                 QApplication=NS(activeModalWidget=lambda: None),
                 write_json_atomic=lambda path, data: requests.append(data))
    command, fallback, set_page = functions(QT,
        ['command', '_poll_viewer_snapshot_fallback', '_set_page'], scope, 'ManagerWindow')
    manager, viewer = object(), object()
    page = [viewer]
    ui = NS(demo=False, session_dir=Path('session'), state=None, pending=None,
            _live_needs_snapshot=False, _live_schema=None,
            _blocked_project_change=False, _manager_page=manager, _viewer_page=viewer,
            _pages=NS(currentWidget=lambda: page[0], setCurrentWidget=lambda value: page.__setitem__(0, value)),
            _editor_update_for_save=lambda: None, _set_status=lambda *_: None,
            _refresh_history_controls=lambda: None,
            viewer_nav=NS(setChecked=lambda _: None), manager_nav=NS(setChecked=lambda _: None))
    ui.command = lambda action: command(ui, action)

    command(ui, 'set_auto_sync', enabled=True)
    fallback(ui)
    set_page(ui, 'manager')
    set_page(ui, 'viewer')
    assert not requests and page[0] is viewer
    command(ui, 'snapshot')
    ui._viewer_probe_pending = False
    fallback(ui)
    command(ui, 'snapshot')
    assert len(requests) == 1 and requests[0]['action'] == 'snapshot'
    assert requests[0]['args'] == {} and 'expect_project_token' not in requests[0]


if __name__ == '__main__':
    test_startup()
    test_connection_gates()
    print('PASS F-4 startup: Viewer default, widgets before IPC, one initial read, no preconnection edits')
