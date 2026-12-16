"""F-6 offscreen test of Manager shortcuts, drafts and history IPC."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] /
                       'scripts/addons/anim_reference_tool/qt'))

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import qt_manager_app as qt


def history(version, undo=None, redo=None, notice=''):
    return dict(version=version, undo=undo, redo=redo, notice=notice)


def exercise(root, app):
    for folder in ('requests', 'responses', 'state'):
        (root / folder).mkdir()
    window = qt.ManagerWindow(root, demo=True)
    window.poller.stop()
    window.demo = False
    original = dict(qt.demo_data(), project_token='active', state_version=1,
                    history=history(1), display_frame=1, display_reference_uid='ref1')
    assert window._apply_snapshot(original)
    window._set_page('manager', refresh=False)
    window.show()
    window.activateWindow()
    app.processEvents()
    undo = window._history_buttons['undo']
    redo = window._history_buttons['redo']
    assert not undo.isEnabled() and not redo.isEnabled()
    edited = dict(original, state_version=2, history=history(2, undo='資料を登録'))
    assert window._apply_snapshot(edited)
    assert undo.isEnabled() and not redo.isEnabled() and '資料を登録' in undo.toolTip()

    def reply(response):
        path = root / 'requests' / f'{window.pending}.json'
        request = qt.read_json(path)
        path.unlink()
        qt.write_json_atomic(root / 'responses' / path.name, response)
        window._poll()
        return request

    note = window.instruction
    saved_note = note.toPlainText()
    note.setFocus()
    note.moveCursor(note.textCursor().MoveOperation.End)
    QTest.keyClicks(note, ' draft')
    assert note.toPlainText() == saved_note + ' draft'
    QTest.keyClick(note, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert note.toPlainText() == saved_note and not window.pending  # F6-T25
    window.assets.setFocus()
    QTest.keyClick(window.assets, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert window.pending and not undo.isEnabled()
    QTest.keyClick(window.assets, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert len(list((root / 'requests').glob('*.json'))) == 1  # F6-T31
    undone = dict(edited, state_version=3, history=history(3, redo='資料を登録'),
                  display_reference_uid=None)
    request = reply(dict(ok=True, state=undone))
    assert request['action'] == 'undo' and request['args']['history_version'] == 2
    assert not undo.isEnabled() and redo.isEnabled()
    assert not window._viewer_page.instruction.toPlainText()  # F6-T27
    window.assets.setFocus()
    QTest.keyClick(window.assets, Qt.Key.Key_Z,
                   Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
    restored = dict(edited, state_version=4, history=history(4, undo='資料を登録', redo='資料変更'))
    assert reply(dict(ok=True, state=restored))['action'] == 'redo'
    assert window._viewer_page.instruction.toPlainText() == saved_note
    window.assets.setFocus()
    QTest.keyClick(window.assets, Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier)
    restored = dict(restored, state_version=5, history=history(5, undo='資料変更'))
    assert reply(dict(ok=True, state=restored))['action'] == 'redo'

    note.setPlainText('未確定')
    with patch.object(window, '_confirm_history_draft', return_value='cancel'):
        undo.click()
    assert not window.pending and note.toPlainText() == '未確定'  # F6-T26
    window.duration.setValue(12)
    with patch.object(window, '_confirm_history_draft', return_value='discard'):
        undo.click()
    assert reply(dict(ok=False, message='復元失敗'))['action'] == 'undo'
    assert note.toPlainText() == '未確定' and window.duration.value() == 12

    with patch.object(window, '_confirm_history_draft', return_value='apply'):
        undo.click()
    request = reply(dict(ok=False, message='確定失敗'))
    assert request['action'] == 'update_reference' and not window.pending
    assert note.toPlainText() == '未確定' and window.duration.value() == 12

    with patch.object(window, '_confirm_history_draft', return_value='apply'):
        undo.click()
    changed = dict(restored, state_version=6, history=history(6, undo='表示尺・指示文を変更'))
    cut = restored['cuts'][0]
    category = restored['active_category']
    refs = cut['categories'][category]
    changed['cuts'] = [dict(cut, categories=dict(cut['categories'],
                                               **{category: [dict(refs[0], duration=12, instruction='未確定'),
                                                             *refs[1:]]}))]
    request = reply(dict(ok=True, state=changed))
    assert request['action'] == 'update_reference' and request['args']['instruction'] == '未確定'
    after = dict(restored, state_version=7, history=history(7, redo='表示尺・指示文を変更'))
    assert reply(dict(ok=True, state=after))['args']['history_version'] == 6
    assert note.toPlainText() == saved_note and window._pages.currentWidget() is window._manager_page

    state = dict(restored, state_version=8, history=history(8, undo='資料変更'))
    assert window._apply_snapshot(state)
    note.setPlainText('取り消す下書き')
    with patch.object(window, '_confirm_history_draft', return_value='discard'):
        undo.click()
    assert note.toPlainText() == '取り消す下書き'
    reply(dict(ok=True, state=dict(after, state_version=9)))
    assert note.toPlainText() == saved_note
    with patch.object(qt.QInputDialog, 'getText', return_value=('', False)):
        window._new_project()
    assert window.state['history']['version'] == 7 and not window.pending  # F6-T21
    window.close()


if __name__ == '__main__':
    app = QApplication([])
    with TemporaryDirectory(prefix='animref_f6_qt_') as directory:
        exercise(Path(directory), app)
    print('PASS F-6 Qt: shortcuts, local text undo, draft decisions, stale clicks and Viewer')
