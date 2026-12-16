"""Offscreen F-5 tests covering selection, drop handlers and incremental rendering."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] /
                       'scripts/addons/anim_reference_tool/qt'))

from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import qt_manager_app as qt


ROLE = Qt.ItemDataRole.UserRole


def start(root, state):
    for folder in ('requests', 'responses', 'state'):
        (root / folder).mkdir(parents=True, exist_ok=True)
    window = qt.ManagerWindow(root, demo=True)
    window.poller.stop()
    window.demo = False
    assert window._apply_snapshot(state)
    window._set_page('manager', refresh=False)
    window.show()
    QApplication.processEvents()
    return window


def reply(window, state):
    path = window.session_dir / 'requests' / f'{window.pending}.json'
    request = qt.read_json(path)
    path.unlink()
    qt.write_json_atomic(window.session_dir / 'responses' / path.name, dict(ok=True, state=state))
    window._poll()
    QApplication.processEvents()
    return request


def fixture():
    state = qt.demo_data()
    state.update(project_token='project', state_version=1, auto_sync=False)
    state['images'] = [dict(uid=f'i{i}', name=f'Image {i}', path='', categories=[]) for i in range(105)]
    return with_refs(state, list(range(50)))


def with_refs(state, indices, version=1, edit=None):
    refs = []
    frame = 1
    for index in indices:
        duration, note = edit[1:] if edit and edit[0] == index else (1, '')
        refs.append(dict(uid=f'r{index}', image_id=f'i{index}', duration=duration,
                         start=frame, end=frame + duration - 1, instruction=note))
        frame += duration
    used = {ref['image_id'] for ref in refs}
    images = [dict(image, categories=['STORYBOARD'] if image['uid'] in used else [])
              for image in state['images']]
    cut = dict(state['cuts'][0], categories=dict(STORYBOARD=refs, LAYOUT=[], KEYFRAME=[]))
    return dict(state, state_version=version, cuts=[cut], images=images)


def visible_anchor(view):
    for row in range(view.count()):
        item = view.item(row)
        rect = view.visualItemRect(item)
        if rect.intersects(view.viewport().rect()):
            return item, rect.top()
    raise AssertionError('no visible item')


def selected(view):
    return {item.data(ROLE) for item in view.selectedItems()}


def click_row(view, row, modifier=Qt.KeyboardModifier.NoModifier):
    item = view.item(row)
    view.scrollToItem(item)
    position = view.visualItemRect(item).center()
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, modifier, position)


class Event:
    def __init__(self, source, mime, y):
        self._source = source
        self._mime = mime
        self._y = y
        self.accepted = False

    def source(self):
        return self._source

    def mimeData(self):
        return self._mime

    def position(self):
        return QPointF(15, self._y)

    def acceptProposedAction(self):
        self.accepted = True

    def ignore(self):
        self.accepted = False


def drop_data(window):
    captured = []

    class Drag:
        def __init__(self, _source):
            pass
        def setMimeData(self, data):
            captured.append(data)
        def setPixmap(self, _pixmap):
            pass
        def exec(self, action):
            assert action == Qt.DropAction.CopyAction

    with patch.object(qt, 'QDrag', Drag):
        window.assets.startDrag(Qt.DropAction.CopyAction)
    assert len(captured) == 1
    return captured[0]


def test_updates(root):
    state = fixture()
    window = start(root, state)
    pool, refs = window.assets, window.ref_list
    click_row(pool, 3)
    click_row(pool, 5, Qt.KeyboardModifier.ShiftModifier)
    click_row(pool, 8, Qt.KeyboardModifier.ControlModifier)
    assert selected(pool) == {'i3', 'i4', 'i5', 'i8'}  # F5-T03
    assert '選択 4枚' in window.image_count.text()
    pool.setFocus()
    QTest.keyClick(pool, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    assert len(pool.selectedItems()) == 105  # F5-T04
    assert '選択 105枚' in window.image_count.text()
    refs.setCurrentRow(18)
    window.duration.setValue(12)
    window.instruction.setPlainText('未確定の指示')
    window.instruction.setFocus()
    QTest.keyClick(window.instruction, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    assert window.instruction.textCursor().selectedText() == '未確定の指示'
    assert len(pool.selectedItems()) == 105

    pool.verticalScrollBar().setValue(pool.verticalScrollBar().maximum() // 3)
    refs.verticalScrollBar().setValue(refs.verticalScrollBar().maximum() // 4)
    pool_anchor, pool_offset = visible_anchor(pool)
    ref_anchor, ref_offset = visible_anchor(refs)
    active = refs.currentItem()
    window._add_selected_image()
    assert len(list((root / 'requests').glob('*.json'))) == 1  # F5-T02, T09
    added = with_refs(state, list(range(105)), version=2)
    request = reply(window, added)
    assert request['action'] == 'add_references'
    assert request['args']['uids'] == [f'i{i}' for i in range(105)]
    assert request['args']['insertion_index'] is None
    assert pool.visualItemRect(pool_anchor).top() == pool_offset  # F5-T14
    assert refs.visualItemRect(ref_anchor).top() == ref_offset
    assert refs.currentItem() is active and len(pool.selectedItems()) == 105  # F5-T16
    assert window.duration.value() == 12 and window.instruction.toPlainText() == '未確定の指示'  # F5-T20

    # 100-image timeline/scene snapshots and a save-only update do not rebuild rows.
    first_asset = pool.item(0)
    first_widget = refs.itemWidget(refs.item(0))
    live = root / 'state' / 'latest.json'
    with patch.object(qt, '_thumbnail', side_effect=AssertionError('unexpected thumbnail rebuild')):
        for frame in range(40):
            new = dict(added, frame=frame, scene='B', scene_token='b', state_version=frame + 3)
            qt.write_json_atomic(live, {'state': new})
            window._poll_live_state()
        assert window._apply_snapshot(dict(new, project_filepath='saved.json', state_version=43))
    assert pool.item(0) is first_asset and refs.itemWidget(refs.item(0)) is first_widget
    assert pool.visualItemRect(pool_anchor).top() == pool_offset
    assert refs.visualItemRect(ref_anchor).top() == ref_offset
    assert window.instruction.toPlainText() == '未確定の指示'  # F5-T17, T18, T23

    # Send the existing reference reorder MIME and keep the editor on the same UID.
    mime = qt.QMimeData()
    mime.setData(qt.MIME_REFERENCE_TYPE, b'r18')
    destination = refs.visualItemRect(refs.item(20)).bottom() - 1
    event = Event(refs, mime, destination)
    refs.dropEvent(event)
    assert event.accepted
    indices = list(range(105))
    indices.insert(20, indices.pop(18))
    reordered = with_refs(added, indices, version=44)
    request = reply(window, reordered)
    assert request['action'] == 'reorder_reference' and request['args']['to_index'] == 20  # F5-T25
    assert refs.currentItem().data(ROLE) == 'r18' and window.ref_index == 20
    assert refs.itemWidget(refs.currentItem()) is not None
    assert refs.visualItemRect(ref_anchor).top() == ref_offset  # F5-T15
    assert window.instruction.toPlainText() == '未確定の指示'
    window._submit_project_save(str(root / 'out.json'))
    saved = with_refs(reordered, indices, version=45, edit=(18, 12, '未確定の指示'))
    request = reply(window, saved)
    assert request['args']['ref_update']['uid'] == 'r18' and window._editor_update_for_save() is None

    indices.pop(0)
    removed = with_refs(saved, indices, version=46, edit=(18, 12, '未確定の指示'))
    assert window._apply_snapshot(removed)
    assert refs.visualItemRect(ref_anchor).top() == ref_offset and refs.currentItem().data(ROLE) == 'r18'
    window._set_page('viewer', refresh=False)
    window._set_page('manager', refresh=False)
    assert refs.visualItemRect(ref_anchor).top() == ref_offset and len(pool.selectedItems()) == 105  # F5-T19

    blank = dict(removed, project_token='new', images=[], cuts=[], state_version=47)
    assert window._apply_snapshot(blank, allow_project_change=True)
    assert not selected(pool) and window.ref_index == -1 and window.instruction.toPlainText() == ''  # F5-T27
    window.close()


def test_drop_slots(root):
    state = fixture()
    window = start(root, state)
    pool, refs = window.assets, window.ref_list
    click_row(pool, 10)
    click_row(pool, 7, Qt.KeyboardModifier.ControlModifier)
    mime = drop_data(window)
    assert json.loads(bytes(mime.data(qt.MIME_TYPE)))['uids'] == ['i7', 'i10']
    # Issue drops against the current authoritative state; a duplicate-only
    # acknowledgment leaves every row unchanged between the position checks.
    for case in ('first', 'middle', 'last', 'empty'):
        if case == 'first':
            refs.verticalScrollBar().setValue(0)
            y, expected = refs.visualItemRect(refs.item(0)).top() + 2, 0
        elif case == 'middle':
            refs.scrollToItem(refs.item(9), refs.ScrollHint.PositionAtCenter)
            y, expected = refs.visualItemRect(refs.item(9)).bottom() - 1, 10
        elif case == 'last':
            refs.verticalScrollBar().setValue(refs.verticalScrollBar().maximum())
            y, expected = refs.visualItemRect(refs.item(49)).bottom() - 1, 50
        else:
            state = with_refs(state, [], version=2)
            assert window._apply_snapshot(state)
            mime = drop_data(window)
            y, expected = 5, 0
        event = Event(pool, mime, y)
        refs.dragMoveEvent(event)
        assert event.accepted and not refs._insertion_marker.isHidden()
        refs.dropEvent(event)
        assert refs._insertion_marker.isHidden()
        request = reply(window, state)
        assert request['args']['insertion_index'] == expected  # F5-T05–T08
        assert request['args']['uids'] == ['i7', 'i10']
    window.close()

    window = start(root / 'edge', fixture())
    pool, refs = window.assets, window.ref_list
    click_row(pool, 1)
    mime = drop_data(window)
    event = Event(pool, mime, refs.viewport().height() - 2)
    before = refs.verticalScrollBar().value()
    refs.dragMoveEvent(event)
    assert refs._drag_autoscroll.isActive()
    refs._scroll_while_dragging()
    assert refs.verticalScrollBar().value() > before  # F5-T26
    assert window._apply_snapshot(with_refs(window.state, list(reversed(range(50))), version=2))
    refs.dropEvent(event)
    assert window.pending is None and '資料順が変わりました' in window.status.text()
    window.close()


if __name__ == '__main__':
    app = QApplication([])
    with TemporaryDirectory(prefix='animref_f5_qt_') as directory:
        root = Path(directory)
        test_updates(root / 'updates')
        test_drop_slots(root / 'drop')
    print('PASS F-5 Qt: selection, insertion, anchor preservation, draft, 105 images and edge scroll')
