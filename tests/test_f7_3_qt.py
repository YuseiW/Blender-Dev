"""F-7.3 with real offscreen Viewer widgets and a temporary IPC mailbox."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from test_f4_qt import ack, start
from qt_manager_app import QApplication, demo_data, read_json, write_json_atomic
from qt_viewer_page import QImageReader
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QListWidget
from ipc.manager_ipc import LIVE_SCHEMA, split_live_state


def write_picture(path, color):
    image = QPixmap(24, 24)
    image.fill(QColor(color))
    assert image.save(str(path))


def exercise(root):
    image_path = root / "first.png"
    write_picture(image_path, "red")
    assets = [dict(uid="asset", name="Image", path=str(image_path), categories=["STORYBOARD"])]
    refs = [dict(uid=f"ref-{i}", image_id="asset", duration=3, start=3 * i + 1,
                 end=3 * i + 3, instruction=f"note-{i}") for i in range(2)]
    cuts = [dict(uid="cut", name="Cut", timeline_start=1, categories={"STORYBOARD": refs})]
    initial = dict(demo_data(), images=assets, cuts=cuts, active_cut_index=0,
                   project_token="active", active_category="STORYBOARD", structure_version=1,
                   state_version=1, frame=1, auto_sync=True, display_frame=1,
                   display_reference_uid="ref-0", project_dirty=False, fps=24,
                   project_filepath="", project_revision="saved")
    window = start(root)
    viewer = window._viewer_page
    ack(window, initial)
    window.show()
    QApplication.processEvents()
    assert viewer.instruction.toPlainText() == "note-0"
    assert viewer.references.selectionMode() == QListWidget.SelectionMode.NoSelection
    row = viewer.references.visualItemRect(viewer.references.item(1))
    QTest.mouseClick(viewer.references.viewport(), Qt.MouseButton.LeftButton, pos=row.center())
    assert window.pending is None and window.state["frame"] == 1
    latest = root / "state/latest.json"
    catalog_path = root / "state/catalog.json"

    def publish(state, *, catalog=True):
        structure, live = split_live_state(state)
        if catalog:
            write_json_atomic(catalog_path, dict(schema=LIVE_SCHEMA, state=structure))
        write_json_atomic(latest, dict(schema=LIVE_SCHEMA, state=live))
        window._poll_live_state()

    viewer.preview.scale(2, 2)
    transform = viewer.preview.transform()
    first_item = viewer.references.item(0)
    with (patch("qt_viewer_page.QImageReader", wraps=QImageReader) as decode,
          patch.object(viewer.references, "scrollToItem", wraps=viewer.references.scrollToItem) as scroll,
          patch.object(viewer.cut_combo, "clear", wraps=viewer.cut_combo.clear) as clear):
        publish(dict(initial, state_version=2, frame=2, display_frame=2))
        assert not decode.called and not scroll.called and not clear.called
        live = dict(initial, state_version=3, frame=4, display_frame=4, display_reference_uid="ref-1")
        publish(live)
        assert viewer.instruction.toPlainText() == "note-1" and scroll.call_count == 1
        assert viewer.references.item(0) is first_item
        assert not decode.called and not clear.called and viewer.preview.transform() == transform

        publish(initial)  # An old complete catalog/live pair cannot overwrite newer data.
        assert window.state["frame"] == 4 and viewer._highlight_uid == "ref-1"
        window._last_live_state_at = 0
        window._poll_viewer_snapshot_fallback()
        assert window.pending is None  # Healthy schema 2 idle.

        def displayed_color():
            return viewer.preview._original.toImage().pixelColor(0, 0)

        replacement = root / "replacement.png"
        write_picture(replacement, "blue")
        replacement.replace(image_path)
        viewer.refresh_preview_file(check_now=True)
        assert displayed_color() == QColor("blue") and decode.call_count == 1
        image_path.unlink()
        viewer.refresh_preview_file(check_now=True)
        assert viewer.preview._original.isNull()
        viewer.refresh_preview_file(check_now=True)
        assert decode.call_count == 1
        write_picture(image_path, "green")
        viewer.refresh_preview_file(check_now=True)
        assert displayed_color() == QColor("green") and decode.call_count == 2

        # Recently visited images reload from cache across reference changes.
        for count in range(10):
            path = root / f"{count}.png"
            write_picture(path, "yellow")
            viewer.preview.show_file(str(path), (count,))
        assert len(viewer.preview._cache) <= 8 and viewer.preview._cache_bytes <= 16 * 1024 * 1024
        recent = root / "9.png"
        viewer.preview.show_file(str(recent), (9,))
        assert decode.call_count == 12

    window._set_page("manager", refresh=False)
    window.instruction.setPlainText("編集中")
    window.duration.setValue(7)
    draft_item = window.ref_list.item(0)
    moved = dict(live, state_version=4, frame=6, display_frame=6)
    publish(moved)
    assert window.manager_nav.isChecked() and window.ref_list.item(0) is draft_item
    assert window.instruction.toPlainText() == "編集中" and window.duration.value() == 7
    assert read_json(latest)["schema"] == LIVE_SCHEMA

    # A stale catalog during a Project change cannot be merged. Recover from a
    # full response, even when the Manager is active and the live file is lost.
    switched = dict(moved, project_token="replacement", state_version=5, structure_version=2,
                    images=[], cuts=[], display_reference_uid=None)
    publish(switched, catalog=False)
    assert window.state["project_token"] == "active" and window._live_needs_snapshot
    assert window.instruction.toPlainText() == "編集中"
    window.instruction.setPlainText("note-0")
    window.duration.setValue(3)
    latest.unlink()
    window._last_live_state_at = 0
    window._poll_viewer_snapshot_fallback()
    assert window.pending
    ack(window, switched)
    assert window.state == switched and window.manager_nav.isChecked()
    assert viewer.preview._original.isNull() and not viewer.preview._cache
    assert not window._apply_snapshot(moved)
    publish(switched)
    assert not window._live_needs_snapshot
    window.state = None
    window._poll_live_state()
    assert window.state == switched
    window.close()


if __name__ == "__main__":
    app = QApplication([])
    with TemporaryDirectory(prefix="animref_f7_3_qt_") as directory:
        exercise(Path(directory))
    print("PASS F-7.3 Qt: partial updates, identity guards, recovery, file changes, cache and draft preservation")
