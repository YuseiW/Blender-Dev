"""Optional offscreen PySide6 test for the real Qt mailbox and widgets."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] /
                       'scripts/addons/anim_reference_tool/qt'))

from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QApplication
from qt_manager_app import ManagerWindow, demo_data, read_json, write_json_atomic


def run_test(root):
    (root / 'requests').mkdir()
    (root / 'responses').mkdir()
    (root / 'state').mkdir()

    def response(state):
        ident = window.pending
        request_file = root / 'requests' / f'{ident}.json'
        request = read_json(request_file)
        request_file.unlink()
        write_json_atomic(root / 'responses' / f'{ident}.json', {'ok': True, 'state': state})
        window._poll()
        return request

    image = QPixmap(64, 64)
    image.fill(QColor('steelblue'))
    image_path = root / 'fixture.png'
    assert image.save(str(image_path))
    a = demo_data()
    a['images'][0]['path'] = str(image_path)
    a.update(project_token='shared', scene='A', scene_token='1', state_version=1,
             display_frame=1, display_reference_uid='ref1', project_filepath='saved.json')
    b = dict(a, scene='B', scene_token='2', frame=23, state_version=2)
    window = ManagerWindow(root)
    window.poller.stop()
    response(a)
    window._set_page('manager', refresh=False)
    asset_item = window.assets.item(0)
    ref_item = window.ref_list.item(0)
    window.instruction.setPlainText('未適用の編集')
    window.duration.setValue(12)

    live = root / 'state' / 'latest.json'
    write_json_atomic(live, {'state': b})
    window._poll_live_state()
    assert window.state['scene'] == 'B' and window.state['project_filepath'] == 'saved.json'
    assert window.assets.item(0) is asset_item and window.ref_list.item(0) is ref_item
    assert window.instruction.toPlainText() == '未適用の編集' and window.duration.value() == 12

    window.command('snapshot')
    response(dict(a, state_version=3))
    assert window.state['scene'] == 'A' and window.ref_list.item(0) is ref_item
    assert window.instruction.toPlainText() == '未適用の編集' and window.duration.value() == 12
    window.command('set_auto_sync', enabled=False)
    request = response(dict(a, state_version=4, auto_sync=False))
    assert request['expect_project_token'] == 'shared'
    assert window.instruction.toPlainText() == '未適用の編集'

    window.instruction.setPlainText(a['cuts'][0]['categories']['STORYBOARD'][0]['instruction'])
    window.duration.setValue(8)
    window._set_page('viewer', refresh=False)
    viewer = window._viewer_page
    viewer.preview.scale(2, 2)
    transform = viewer.preview.transform()
    viewer_item = viewer.references.item(0)
    window._last_live_state_at = 0
    window._poll_viewer_snapshot_fallback()
    assert response(dict(b, state_version=5, auto_sync=False))['action'] == 'snapshot'
    assert window._pages.currentWidget() is viewer and viewer.references.item(0) is viewer_item
    assert viewer._highlight_uid == 'ref1' and viewer.preview.transform() == transform
    assert viewer._preview_path == str(image_path)
    window.close()


if __name__ == '__main__':
    app = QApplication([])
    with TemporaryDirectory(prefix='animref_f1_qt_') as directory:
        run_test(Path(directory))
    print('PASS: PySide6 offscreen live/response/fallback, drafts, widgets and Viewer zoom')
