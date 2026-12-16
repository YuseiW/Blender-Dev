"""F4-T01 to T16 using real PySide6 widgets and a temporary IPC mailbox."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] /
                       'scripts/addons/anim_reference_tool/qt'))

from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
from qt_manager_app import ManagerWindow, QInputDialog, demo_data, read_json, write_json_atomic


def start(root, demo=False):
    for folder in ('requests', 'responses', 'state'):
        (root / folder).mkdir(parents=True, exist_ok=True)
    window = ManagerWindow(root, demo=demo)
    window.poller.stop()
    return window


def reply(window, response):
    ident = window.pending
    request_file = window.session_dir / 'requests' / f'{ident}.json'
    request = read_json(request_file)
    request_file.unlink()
    write_json_atomic(window.session_dir / 'responses' / f'{ident}.json', response)
    window._poll()
    return request


def ack(window, state):
    return reply(window, {'ok': True, 'state': state, 'message': 'Blenderに接続しました'})


def is_viewer(window):
    return window._pages.currentWidget() is window._viewer_page


def test_registered(root):
    root.mkdir()
    image_path = root / 'preview.png'
    pixmap = QPixmap(48, 64)
    pixmap.fill(QColor('steelblue'))
    assert pixmap.save(str(image_path))

    a = demo_data()
    cut = a['cuts'][0]
    current = dict(cut['categories']['STORYBOARD'][0], instruction='最初の指示')
    a['images'][0]['path'] = str(image_path)
    a['cuts'].append(dict(cut, name='C002', uid='cut2',
                          categories={'STORYBOARD': [], 'LAYOUT': [current], 'KEYFRAME': []}))
    a.update(project_token='active', project_revision='clean', project_dirty=False, state_version=1,
             project='登録済み Project', frame=4, display_frame=4, display_reference_uid=current['uid'],
             active_cut_index=1, active_category='LAYOUT', auto_sync=False,
             overlay_enabled=True, overlay_opacity=.31)
    window = start(root)
    viewer = window._viewer_page
    assert is_viewer(window) and window.viewer_nav.isChecked() and not window.manager_nav.isChecked()
    assert '接続待ち' in viewer.frame_label.text() and window.state is None
    assert not viewer.sync_toggle.isEnabled() and not viewer.overlay_toggle.isEnabled()
    assert not viewer.opacity_slider.isEnabled() and not viewer.cut_combo.isEnabled()
    window.manager_nav.click()
    assert not window._manager_page.isEnabled()
    window.viewer_nav.click()
    viewer.refreshRequested.emit()
    window._poll()
    assert window.state is None and is_viewer(window)
    requests = list((root / 'requests').glob('*.json'))
    assert len(requests) == 1 and read_json(requests[0])['action'] == 'snapshot'
    initial = ack(window, a)
    assert initial['args'] == {} and 'expect_project_token' not in initial
    window._poll()
    assert not window.pending and not list((root / 'requests').glob('*.json'))
    assert is_viewer(window) and window.state['project_dirty'] is False
    assert '登録済み Project' in viewer.frame_label.text() and 'Frame 4' in viewer.frame_label.text()
    assert viewer.cut_combo.currentText() == 'C002' and viewer.category_buttons['LAYOUT'].isChecked()
    assert viewer._preview_path == str(image_path) and not viewer.preview._original.isNull()
    assert viewer.instruction.toPlainText() == '最初の指示'
    assert not viewer.sync_toggle.isChecked() and viewer.sync_toggle.isEnabled()
    assert viewer.overlay_toggle.isChecked() and viewer.opacity_slider.value() == 31

    window.manager_nav.click()
    assert window._pages.currentWidget() is window._manager_page and window._manager_page.isEnabled()
    assert window.cut_combo.currentText() == 'C002' and window.category_buttons['LAYOUT'].isChecked()
    assert window.instruction.toPlainText() == '最初の指示'
    window.duration.setValue(12)
    window.instruction.setPlainText('未確定の編集')
    with patch.object(QMessageBox, 'information') as warning:
        window.viewer_nav.click()
    assert warning.called and not is_viewer(window) and window.pending is None
    assert window.duration.value() == 12 and window.instruction.toPlainText() == '未確定の編集'

    b = dict(a, scene='New Scene', scene_token='new', frame=28, state_version=2)
    write_json_atomic(root / 'state' / 'latest.json', {'state': b})
    window._poll()
    assert not is_viewer(window) and window.state['scene'] == 'New Scene'
    assert window.instruction.toPlainText() == '未確定の編集'
    window._apply_ref()
    edited_ref = dict(current, duration=12, end=12, instruction='未確定の編集')
    edited_cut = dict(a['cuts'][1], categories={'STORYBOARD': [], 'LAYOUT': [edited_ref], 'KEYFRAME': []})
    edited = dict(b, cuts=[cut, edited_cut], project_dirty=True,
                  project_revision='edited', state_version=3)
    req = ack(window, edited)
    assert req['action'] == 'update_reference' and req['expect_project_token'] == 'active'
    assert not is_viewer(window) and window._editor_update_for_save() is None
    window.viewer_nav.click()
    assert is_viewer(window) and window.viewer_nav.isChecked()
    assert ack(window, edited)['action'] == 'snapshot'
    assert viewer.instruction.toPlainText() == '未確定の編集'

    window.manager_nav.click()
    blank = dict(edited, project='New Project', project_token='blank', project_dirty=False,
                 project_revision='blank', state_version=4, images=[], cuts=[], active_cut_index=0,
                 active_category='STORYBOARD', auto_sync=False, overlay_enabled=False,
                 display_frame=28, display_reference_uid=None)
    with (
        patch.object(QInputDialog, 'getText', return_value=('New Project', True)),
        patch.object(window, '_confirm_new_project', return_value='discard'),
    ):
        window._new_project()
    assert ack(window, blank)['action'] == 'create_project'
    assert not is_viewer(window) and window.assets.count() == window.ref_list.count() == 0
    with (
        patch.object(QFileDialog, 'getOpenFileName', return_value=(str(root / 'saved.json'), '')),
        patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes),
    ):
        window._load_project()
    assert ack(window, dict(a, project_token='loaded', state_version=5))['action'] == 'load_project'
    assert not is_viewer(window) and window.cut_combo.currentText() == 'C002'

    window.close()
    reopened = start(root)
    assert is_viewer(reopened) and reopened.state is None
    empty = dict(blank, project_token='reopened', state_version=1)
    assert ack(reopened, empty)['action'] == 'snapshot'
    assert is_viewer(reopened) and reopened.state['project_dirty'] is False
    assert '登録資料はありません' in reopened._viewer_page.preview_info.text()
    assert reopened._viewer_page.references.count() == 0
    assert reopened._viewer_page.preview._original.isNull()
    assert not reopened._viewer_page.sync_toggle.isChecked()
    reopened.close()


def test_failure_and_demo(root):
    window = start(root)
    viewer = window._viewer_page
    reply(window, {'ok': False, 'message': 'Projectに接続できません'})
    assert is_viewer(window) and window.state is None and not window._manager_page.isEnabled()
    assert viewer.status.text() == 'Projectに接続できません'
    window._poll()
    assert window.pending is None and not list((root / 'requests').glob('*.json'))
    viewer.refreshRequested.emit()
    assert window.pending and '接続待ち' in viewer.status.text()
    ack(window, {})
    assert '初期Snapshot' in viewer.status.text() and window.state is None
    viewer.refreshRequested.emit()
    (root / 'requests' / f'{window.pending}.json').unlink()
    window.pending_since = time.monotonic() - 31
    window._poll()
    assert not window.pending and window.state is None and '応答がありません' in viewer.status.text()
    assert is_viewer(window)
    window.close()

    demo = start(root, demo=True)
    assert is_viewer(demo) and demo.state['images'] and 'デモモード' in demo._viewer_page.status.text()
    assert not demo.pending and not list((root / 'requests').glob('*.json'))
    demo.close()


if __name__ == '__main__':
    app = QApplication([])
    with TemporaryDirectory(prefix='animref_f4_qt_') as directory:
        root = Path(directory)
        test_registered(root / 'registered')
        test_failure_and_demo(root / 'failure')
    print('PASS F4-T01 to T16: Viewer startup, delayed/error IPC, page and draft preservation')
