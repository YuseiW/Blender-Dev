"""F7.1-T01–T16 using real PySide6 widgets with a temporary IPC mailbox."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from test_f4_qt import QApplication, QFileDialog, QMessageBox, QInputDialog, ack, reply, start
from qt_manager_app import ManagerWindow, demo_data, write_json_atomic
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QAccessible, QFont, QFontDatabase
from PySide6.QtTest import QTest


def assert_page(window, page):
    viewer = page == 'viewer'
    assert window._pages.currentWidget() is (window._viewer_page if viewer else window._manager_page)
    assert window.viewer_nav.isChecked() == viewer
    assert window.manager_nav.isChecked() != viewer


def test_ipc(root):
    window = start(root)
    assert_page(window, 'viewer')
    window._poll()  # Initial response has not arrived.
    assert_page(window, 'viewer')
    reply(window, {'ok': False, 'message': '初期接続に失敗'})
    assert window.state is None and window._viewer_page.status.text() == '初期接続に失敗'
    assert_page(window, 'viewer')

    state = dict(demo_data(), project_token='original', project_revision='revision',
                 state_version=1, project_dirty=False)
    window.command('snapshot')
    ack(window, state)
    assert_page(window, 'viewer')
    window.manager_nav.click()
    assert_page(window, 'manager')
    window.manager_nav.click()
    assert_page(window, 'manager')

    window.instruction.setPlainText('未確定の指示')

    def check_during_warning(*_):
        assert_page(window, 'manager')

    with patch.object(QMessageBox, 'information', side_effect=check_during_warning) as warning:
        window.viewer_nav.click()
    assert warning.called and window.instruction.toPlainText() == '未確定の指示'
    assert_page(window, 'manager')
    window.instruction.setPlainText(window._current_refs()[0]['instruction'])

    state = dict(state, scene='Next Scene', frame=10, state_version=2)
    write_json_atomic(root / 'state' / 'latest.json', {'state': state})
    window._poll()
    assert window.state['scene'] == 'Next Scene'
    assert_page(window, 'manager')

    empty = dict(state, project='New Project', project_token='new', project_revision='empty',
                 cuts=[], images=[], state_version=3)
    with patch.object(QInputDialog, 'getText', return_value=('New Project', True)):
        window._new_project()
    assert_page(window, 'manager')  # The selected button remains checked when disabled.
    assert not window.manager_nav.isEnabled()
    assert ack(window, empty)['action'] == 'create_project'
    assert_page(window, 'manager')

    with (
        patch.object(QFileDialog, 'getOpenFileName', return_value=(str(root / 'saved.json'), '')),
        patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes),
    ):
        window._load_project()
    loaded = dict(state, project_token='loaded', state_version=4)
    assert ack(window, loaded)['action'] == 'load_project'
    assert_page(window, 'manager')

    edited = dict(loaded, state_version=5,
                  history={'undo': '資料変更', 'redo': None, 'version': 1})
    assert window._apply_snapshot(edited)
    window._history_buttons['undo'].click()
    assert_page(window, 'manager')
    undone = dict(edited, state_version=6,
                  history={'undo': None, 'redo': '資料変更', 'version': 2})
    assert ack(window, undone)['action'] == 'undo'
    assert_page(window, 'manager')
    window._history_buttons['redo'].click()
    assert ack(window, dict(edited, state_version=7))['action'] == 'redo'
    assert_page(window, 'manager')

    window.viewer_nav.click()
    assert_page(window, 'viewer')
    ack(window, dict(edited, state_version=7))
    assert_page(window, 'viewer')
    window.manager_nav.click()
    window.close()
    reopened = start(root / 'reopened')
    assert_page(reopened, 'viewer')
    reopened.close()


def color(button, feature='background'):
    image = button.grab().toImage()
    scale = image.devicePixelRatio()
    point = {
        'background': (round(10 * scale), round(6 * scale)),
        'indicator': (image.width() // 2, image.height() - 2),
        'focus': (image.width() // 2, 0),
    }[feature]
    return image.pixelColor(*point).name()


def test_interaction(app):
    window = ManagerWindow(demo=True)
    window.show()
    app.processEvents()
    viewer, manager = window.viewer_nav, window.manager_nav
    assert_page(window, 'viewer')
    viewer_accessible = QAccessible.queryAccessibleInterface(viewer)
    manager_accessible = QAccessible.queryAccessibleInterface(manager)
    assert viewer_accessible.state().checkable and viewer_accessible.state().checked
    assert manager_accessible.state().checkable and not manager_accessible.state().checked
    selected_line = color(viewer, 'indicator')
    assert selected_line == '#eee5ff'
    assert color(viewer) != color(manager)
    inactive = color(manager)

    QTest.mouseMove(manager, manager.rect().center())
    app.processEvents()
    assert_page(window, 'viewer')
    assert color(viewer, 'indicator') == selected_line
    assert color(manager) != inactive
    hovered = color(manager)
    QTest.mousePress(manager, Qt.MouseButton.LeftButton, pos=manager.rect().center())
    assert_page(window, 'viewer')
    assert color(manager) != hovered
    QTest.mouseRelease(manager, Qt.MouseButton.LeftButton, pos=manager.rect().center())
    assert_page(window, 'manager')
    assert manager_accessible.state().checked and not viewer_accessible.state().checked
    assert color(manager, 'indicator') == selected_line

    manager.setFocus()
    QTest.keyClick(manager, Qt.Key.Key_Backtab, Qt.KeyboardModifier.ShiftModifier)
    assert viewer.hasFocus()
    assert_page(window, 'manager')
    assert color(viewer, 'focus') == '#ffe5a6'
    assert color(manager, 'indicator') == selected_line
    QTest.keyClick(viewer, Qt.Key.Key_Space)
    assert_page(window, 'viewer')
    QTest.mouseMove(window, QPoint(4, window.height() - 10))

    hints = (viewer.sizeHint(), manager.sizeHint())
    for size in ((900, 560), (1400, 800), (1024, 640)):
        window.resize(*size)
        app.processEvents()
        geometry = (viewer.geometry(), manager.geometry())
        assert not geometry[0].intersects(geometry[1])
        assert all(button.width() >= button.sizeHint().width() for button in (viewer, manager))
        for _ in range(6):
            manager.click()
            assert_page(window, 'manager')
            app.processEvents()
            assert geometry == (viewer.geometry(), manager.geometry())
            viewer.click()
            assert_page(window, 'viewer')
            app.processEvents()
        assert geometry == (viewer.geometry(), manager.geometry())
        assert hints == (viewer.sizeHint(), manager.sizeHint())

    window._pages.setCurrentWidget(window._manager_page)
    assert_page(window, 'manager')
    window._set_project_edit_busy(True)
    assert not manager.isEnabled() and not viewer.isEnabled()
    assert_page(window, 'manager')
    assert color(manager, 'indicator') == '#ccbaf0'
    window.close()


if __name__ == '__main__':
    app = QApplication([])
    # The Windows offscreen plugin can start without the system font database.
    fonts = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
    for name in ('YuGothM.ttc', 'YuGothB.ttc'):
        if (fonts / name).is_file():
            QFontDatabase.addApplicationFont(str(fonts / name))
    app.setFont(QFont('Yu Gothic UI', 10))
    with TemporaryDirectory(prefix='animref_f7_1_') as directory:
        test_ipc(Path(directory))
        test_interaction(app)
    print('PASS F7.1-T01 to T16: navigation, IPC, hover, press, keyboard and layout')
