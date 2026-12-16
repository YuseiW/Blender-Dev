"""Exercise F-2 selection, dialogs and widget updates with offscreen PySide6."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] /
                       'scripts/addons/anim_reference_tool/qt'))

from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox
from qt_manager_app import ManagerWindow, demo_data, read_json, write_json_atomic


def test(root, app):
    for name in ('requests', 'responses', 'state'):
        (root / name).mkdir()
    window = ManagerWindow(root, demo=True)
    window.poller.stop()
    window.demo = False
    state = dict(demo_data(), project_token='shared', state_version=1, auto_sync=False,
                 display_frame=1, display_reference_uid='ref1',
                 overlay_enabled=True, overlay_opacity=.35)
    state['images'].extend(dict(uid=f'extra{i}', name=f'Extra {i}', path='', categories=[])
                           for i in range(30))
    assert window._apply_snapshot(state)
    window._set_page('manager', refresh=False)
    window.show()
    app.processEvents()

    pool = window.assets
    role = Qt.ItemDataRole.UserRole
    remove = window.remove_images_button

    def click_row(row, modifier=Qt.KeyboardModifier.NoModifier):
        item = pool.item(row)
        pool.scrollToItem(item)
        pos = pool.visualItemRect(item).center()
        QTest.mouseClick(pool.viewport(), Qt.MouseButton.LeftButton, modifier, pos)

    def selected():
        return {item.data(role) for item in pool.selectedItems()}

    def dialog_click(button):
        seen = []

        def respond():
            dialog = app.activeModalWidget()
            seen.append((dialog.text(), dialog.informativeText()))
            dialog.button(button).click()

        QTimer.singleShot(0, respond)
        return seen

    def reply(response):
        ident = window.pending
        request_path = root / 'requests' / f'{ident}.json'
        request = read_json(request_path)
        request_path.unlink()
        write_json_atomic(root / 'responses' / f'{ident}.json', response)
        window._poll()
        return request

    assert not remove.isEnabled()
    click_row(5)
    click_row(6, Qt.KeyboardModifier.ShiftModifier)
    assert selected() == {'img6', 'img7'}
    click_row(8, Qt.KeyboardModifier.ControlModifier)
    assert selected() == {'img6', 'img7', 'img9'} and remove.isEnabled()

    cancelled = dialog_click(QMessageBox.StandardButton.No)
    remove.click()
    assert not window.pending and pool.count() == len(state['images'])
    heading, names = cancelled[0]
    assert '3枚' in heading and {'Frame06.png', 'Frame07.png', 'Frame09.png'} == set(names.splitlines())

    window.instruction.setPlainText('編集中の指示')
    window.duration.setValue(14)
    reference = window.ref_list.item(0)
    highlight = window._viewer_page._highlight_uid
    dialog_click(QMessageBox.StandardButton.Yes)
    remove.click()
    assert window.pending is not None
    click_row(9, Qt.KeyboardModifier.ControlModifier)  # An unrelated selection made while waiting.
    scroll = pool.verticalScrollBar()
    scroll.setValue(scroll.maximum() // 2)
    anchor = next(pool.item(row) for row in range(pool.count())
                  if pool.visualItemRect(pool.item(row)).intersects(pool.viewport().rect()))
    offset = pool.visualItemRect(anchor).top()
    survivor = pool.item(9)
    remaining = [image for image in state['images'] if image['uid'] not in {'img6', 'img7', 'img9'}]
    incoming = dict(state, images=remaining, scene='B', state_version=2)
    request = reply(dict(ok=True, state=incoming, message='画像プールから3枚削除しました'))
    app.processEvents()
    assert request['expect_project_token'] == 'shared' and request['action'] == 'remove_images'
    assert set(request['args']['uids']) == {'img6', 'img7', 'img9'}
    assert selected() == {'img10'} and survivor.isSelected()
    assert pool.visualItemRect(anchor).top() == offset and window.ref_list.item(0) is reference
    assert window.instruction.toPlainText() == '編集中の指示' and window.duration.value() == 14
    assert window._viewer_page._highlight_uid == highlight
    assert window.state['overlay_enabled'] and window.state['overlay_opacity'] == .35
    assert not window.state['auto_sync']

    click_row(0)
    dialog_click(QMessageBox.StandardButton.Yes)
    remove.click()
    details = dialog_click(QMessageBox.StandardButton.Ok)
    reply(dict(ok=False, state=incoming, message='使用中の画像です', image_usage=[
        dict(image_name='Frame01.png', cut_name='C001', category='STORYBOARD', count=2),
    ]))
    assert details == [('使用中の画像です', 'Frame01.png / C001 / 絵コンテ / 2件')]
    assert window.instruction.toPlainText() == '編集中の指示' and window.duration.value() == 14

    pool.clearSelection()
    assert not remove.isEnabled()
    window._add_selected_image()
    assert not window.pending
    window.close()


if __name__ == '__main__':
    app = QApplication([])
    with TemporaryDirectory(prefix='animref_f2_qt_') as directory:
        test(Path(directory), app)
    print('PASS F-2 Qt offscreen: Ctrl/Shift, confirmation, warning, selection, scroll and draft')
