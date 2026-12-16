"""Check the navigation contract without a Qt runtime."""
import ast
from types import SimpleNamespace

from test_scene_switch_contract import BASE, functions


QT = 'qt/qt_manager_app.py'


def test_navigation():
    source = ast.parse((BASE / QT).read_text(encoding='utf-8'))
    navigation_button = next(node for node in source.body if isinstance(node, ast.ClassDef)
                             and node.name == 'PageNavigationButton')
    checked = [None]

    class Button:
        def setChecked(self, value):
            if value:
                assert checked[0] in (None, self)
                checked[0] = self
            elif checked[0] is self:
                checked[0] = None

    scope = dict(QPushButton=Button)
    exec(compile(ast.Module(body=[navigation_button], type_ignores=[]), QT, 'exec'), scope)
    viewer_button, manager_button = (scope['PageNavigationButton']() for _ in range(2))
    sync, set_page = functions(QT, ['_sync_page_navigation', '_set_page'], scope, 'ManagerWindow')
    viewer, manager = object(), object()
    current = [viewer]
    draft = [None]
    notified = []

    def change(page):
        current[0] = page
        sync(window)

    def notify(*_):
        assert current[0] is manager and checked[0] is manager_button
        notified.append(True)

    scope['QMessageBox'] = SimpleNamespace(information=notify)
    window = SimpleNamespace(
        _pages=SimpleNamespace(currentWidget=lambda: current[0], setCurrentWidget=change),
        _viewer_page=viewer, _manager_page=manager, state=None,
        _editor_update_for_save=lambda: draft[0], viewer_nav=viewer_button, manager_nav=manager_button,
    )

    sync(window)
    assert checked[0] is viewer_button
    viewer_button.nextCheckState()
    assert checked[0] is viewer_button  # Clicking the current page cannot uncheck it.
    manager_button.nextCheckState()
    assert checked[0] is viewer_button  # The button waits for an actual page change.
    set_page(window, 'manager', refresh=False)
    assert current[0] is manager and checked[0] is manager_button
    draft[0] = {'instruction': '未確定'}
    viewer_button.nextCheckState()
    set_page(window, 'viewer', refresh=False)
    assert notified and current[0] is manager and checked[0] is manager_button
    draft[0] = None
    set_page(window, 'viewer', refresh=False)
    assert current[0] is viewer and checked[0] is viewer_button


if __name__ == '__main__':
    test_navigation()
    print('PASS F-7.1: checked state follows the page, including a rejected switch')
