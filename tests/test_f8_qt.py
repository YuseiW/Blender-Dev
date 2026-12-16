"""F-8 Project/draft lifecycle across Qt widgets, JSON mailbox and fake Blender RNA."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from types import SimpleNamespace as NS
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from test_f2_image_pool import load_bridge
from test_f3_project import Stores
from test_f4_qt import start
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QApplication, QFileDialog
from qt_manager_app import QInputDialog, read_json


def exercise(root, paced=False):
    bpy, _, bridge = load_bridge()
    scene = NS(name="Scene A", frame_current=1, as_pointer=lambda: 1)
    bpy.context = NS(window=NS(scene=scene))
    # The mock Blender filesystem supports real JSON loading, and the staged
    # Project store mirrors the swap without needing native RNA in the Qt process.
    bpy.data.texts = Stores()
    bpy.data.texts.new("F8")[bridge.project_context._STORE_MARKER] = True
    bridge._session_dir, bridge._process = str(root), NS(poll=lambda: None)
    window = start(root)

    def pump():
        ident = window.pending
        assert ident
        request = read_json(root / "requests" / f"{ident}.json")
        bridge._pump()
        window._poll()
        return request

    def command(action, **args):
        window.command(action, **args)
        return pump()

    def new_project():
        with (patch.object(QInputDialog, "getText", return_value=("Project B", True)),
              patch.object(window, "_confirm_new_project", return_value="save")):
            window._new_project()

    pump()
    assert window.viewer_nav.isChecked()
    window.manager_nav.click()
    file = root / "日本語 資料.png"
    image = QPixmap(24, 24)
    image.fill(QColor("blue"))
    assert image.save(str(file))
    command("import_images", paths=[str(file)])
    command("add_cut")
    asset = window.state["images"][0]
    command("add_reference", image_id=asset["uid"])
    window.instruction.setPlainText("保存先決定前の入力")
    with patch.object(QFileDialog, "getSaveFileName", return_value=("", "")) as cancel:
        new_project()
    assert cancel.called and window.pending is None
    assert window.instruction.toPlainText() == "保存先決定前の入力"

    path_a = root / "Project A.json"
    command("save_project", path=str(path_a))
    command("load_project", path=str(path_a))
    a_token = window.state["project_token"]
    original = path_a.read_bytes()
    window.duration.setValue(7)
    window._apply_ref()
    assert pump()["action"] == "update_reference"
    window.instruction.setPlainText("確定前の指示文")
    with (patch.object(QInputDialog, "getText", return_value=("Project B", True)),
          patch.object(window, "_confirm_new_project", return_value="cancel"),
          patch.object(QFileDialog, "getSaveFileName") as dialog):
        window._new_project()
    assert not dialog.called and not window.pending and path_a.read_bytes() == original
    assert window.state["project_token"] == a_token and window.instruction.toPlainText() == "確定前の指示文"

    # Inject a failed write to the real JSON path via the real IPC pump.
    new_project()
    with patch.object(bridge, "save_project", side_effect=PermissionError("F8 denied destination")):
        assert pump()["action"] == "save_project"
    assert window.pending is None and window.state["project_token"] == a_token
    assert window.instruction.toPlainText() == "確定前の指示文" and path_a.read_bytes() == original

    new_project()
    first = pump()
    assert first["action"] == "save_project" and first["args"]["path"] == str(path_a)
    assert window.pending and window.state["project_token"] == a_token
    assert pump()["action"] == "create_project"
    b_token = window.state["project_token"]
    assert window.manager_nav.isChecked() and b_token != a_token
    assert not window.state["images"] and not window.state["project_filepath"]
    assert window.state["history"]["undo"] is None
    assert "確定前の指示文" in path_a.read_text(encoding="utf-8")

    command("import_images", paths=[str(file)])
    command("add_cut")
    command("add_reference", image_id=window.state["images"][0]["uid"])
    assert window.state["images"][0]["uid"] != asset["uid"]
    command("load_project", path=str(path_a))
    assert window.state["project_token"] not in (a_token, b_token)
    assert window.state["project_filepath"] == str(path_a) and not window.state["project_dirty"]
    assert window.instruction.toPlainText() == "確定前の指示文" and window.duration.value() == 7
    assert window.state["history"]["undo"] is None
    print("PASS F8 C: actual JSON and mailbox, save cancellation/failure, draft ACK, separate Project B and reload A")

    command("set_auto_sync", enabled=True)
    window.viewer_nav.click()
    if window.pending:
        pump()
    viewer = window._viewer_page
    assert not viewer.preview._original.isNull()
    corrupt = root / "broken.png"
    corrupt.write_bytes(b"broken image")
    corrupt.replace(file)
    viewer.refresh_preview_file(check_now=True)
    assert viewer.preview._original.isNull()
    assert image.save(str(file))
    viewer.refresh_preview_file(check_now=True)
    assert not viewer.preview._original.isNull()
    before = window.state["state_version"]
    start_time = monotonic()
    updates = 900 if paced else 160
    for index in range(updates):
        tick = monotonic()
        scene.frame_current = index % 9 + 1
        bridge._publish_viewer_state(root)
        window._poll_live_state()
        if index % 4 == 0:
            window.manager_nav.click()
            assert window.manager_nav.isChecked()
            window._set_page("viewer", refresh=False)
            assert window.viewer_nav.isChecked()
        QApplication.processEvents()
        if paced:
            sleep(max(0, .04 - (monotonic() - tick)))
    assert window.state["state_version"] > before and window.state["frame"] == scene.frame_current
    assert viewer.preview._cache_bytes <= 16 * 1024 * 1024
    print("F8 QT SOAK " + json.dumps(dict(updates=updates, page_roundtrips=updates // 4,
          cache_bytes=viewer.preview._cache_bytes, seconds=round(monotonic() - start_time, 3))))
    window.close()
    print("PASS F8 QT: frame/display coherence, corrupt image recovery, page navigation and cache bounds")


if __name__ == "__main__":
    app = QApplication([])
    with TemporaryDirectory(prefix="animref_f8_qt_") as directory:
        exercise(Path(directory), paced="--paced" in sys.argv)
