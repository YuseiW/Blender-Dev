"""Offscreen test of F-3 confirmation, real Qt mailbox and editor protection."""
import os
from pathlib import Path
import sys
import time
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] /
                       'scripts/addons/anim_reference_tool/qt'))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
from qt_manager_app import ManagerWindow, QInputDialog, demo_data, read_json, write_json_atomic


def test(root, app):
    for folder in ('requests', 'responses', 'state'):
        (root / folder).mkdir()
    state = dict(demo_data(), project_token='old', project_revision='old-state',
                 project_dirty=False, state_version=1, fps=24)
    window = ManagerWindow(root, demo=True)
    window.poller.stop()
    window.demo = False
    assert window._apply_snapshot(state)
    window._set_page('manager', refresh=False)

    def reply(response):
        ident = window.pending
        request_path = root / 'requests' / f'{ident}.json'
        request = read_json(request_path)
        request_path.unlink()
        write_json_atomic(root / 'responses' / f'{ident}.json', response)
        window._poll()
        return request

    def choose(text):
        def click():
            dialog = app.activeModalWidget()
            button = next(button for button in dialog.buttons() if text in button.text())
            button.click()
        QTimer.singleShot(0, click)

    window.instruction.setPlainText('未適用の指示')
    window.duration.setValue(13)
    size = window.size()
    page = window._pages.currentWidget()
    path = root / 'previous.json'
    with patch.object(QInputDialog, 'getText', return_value=('New Project', True)):
        choose('Cancel')
        window._new_project()
        assert not window.pending and window.instruction.toPlainText() == '未適用の指示'
        choose('保存して新規作成')
        with patch.object(QFileDialog, 'getSaveFileName', return_value=('', '')):
            window._new_project()
        assert not window.pending and window.duration.value() == 13

        choose('保存して新規作成')
        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(path), '')):
            window._new_project()
        assert window.pending and not window._manager_page.isEnabled()
        window._new_project()  # A second click cannot start another operation.
        window._submit_project_save(str(path))  # No second save request while waiting.
        assert len(list((root / 'requests').glob('*.json'))) == 1
        req = reply(dict(ok=False, message='書き込み失敗'))
        assert req['action'] == 'save_project' and req['args']['ref_update']['duration'] == 13
        assert req['args']['ref_update']['instruction'] == '未適用の指示'
        assert not window.pending and window._manager_page.isEnabled()
        assert window.instruction.toPlainText() == '未適用の指示'

        choose('保存して新規作成')
        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(path), '')):
            window._new_project()
        (root / 'requests' / f'{window.pending}.json').unlink()
        window.pending_since = time.monotonic() - 31
        window._poll()
        assert not window.pending and window._new_after_save is None and window._manager_page.isEnabled()
        assert window.instruction.toPlainText() == '未適用の指示'

        choose('保存して新規作成')
        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(path), '')):
            window._new_project()
        updated = dict(state, project_filepath=str(path), project_revision='saved', state_version=2)
        req = reply(dict(ok=True, state=updated))
        assert req['args']['expected_revision'] == 'old-state'
        new = dict(updated, project='New Project', project_token='new', project_revision='empty',
                   state_version=3, images=[], cuts=[], active_cut_index=0, active_category='STORYBOARD',
                   auto_sync=False, overlay_enabled=False, overlay_opacity=.5, project_filepath='',
                   display_frame=1, display_reference_uid=None)
        req = reply(dict(ok=True, state=new))
        assert req['action'] == 'create_project' and req['expect_project_token'] == 'old'
        assert req['args'] == {'name': 'New Project', 'expected_revision': 'saved'}
        assert window._pages.currentWidget() is page and window.size() == size
        assert not window.pending and window._manager_page.isEnabled()
        assert not window.instruction.toPlainText() and not window._viewer_page.instruction.toPlainText()
        assert window._viewer_page._held_uid is None and window._viewer_page.preview._original.isNull()
        assert window.assets.count() == window.ref_list.count() == 0

    # Suffix completion must still confirm replacement of an existing JSON file.
    path.write_text('old data', encoding='utf-8')
    with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(path.with_suffix('')), '')) as choose_path:
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.No) as overwrite:
            window._save_project()
    assert choose_path.called and overwrite.called and not window.pending
    assert path.read_text(encoding='utf-8') == 'old data'
    window.close()


if __name__ == '__main__':
    app = QApplication([])
    with TemporaryDirectory(prefix='animref_f3_qt_') as directory:
        test(Path(directory), app)
    print('PASS F-3 Qt: dirty draft, cancellation, Save ACK, failure/timeout, and empty widgets')
