"""AnimRef Manager UI-1, independent PySide6 process. No Blender imports.

Start through Blender's '資料管理ツールを開く' button.  --demo permits
checking the layout without a Blender connection.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import (
    Qt, QSize, QTimer, Signal, QMimeData, QSignalBlocker, QItemSelectionModel,
)
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QPen, QDrag, QFont, QShortcut, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QGridLayout, QStackedWidget,
    QLabel, QPushButton, QListWidget, QListWidgetItem, QComboBox, QSpinBox,
    QPlainTextEdit, QFileDialog, QMessageBox, QFrame, QSplitter, QInputDialog, QLineEdit,
    QTextEdit, QAbstractSpinBox,
)
# Shared IPC lives alongside qt/; do not import the Blender addon.
_addon_root = str(Path(__file__).resolve().parents[1])
if _addon_root not in sys.path:
    sys.path.insert(1, _addon_root)
from core.project_defaults import DEFAULT_PROJECT_FPS, DEFAULT_PROJECT_NAME, validate_project_name
from ipc.manager_ipc import (
    CATALOG_ID_FIELDS, LIVE_INTERVAL_MS, LIVE_SCHEMA, merge_live_state, read_json, write_json_atomic,
)
from qt_viewer_page import ViewerPage


COLORS = {
    "STORYBOARD": "#54a640",
    "LAYOUT": "#4c95fa",
    "KEYFRAME": "#ff686c",
}
CATEGORY_NAMES = {"STORYBOARD": "絵コンテ", "LAYOUT": "レイアウト", "KEYFRAME": "原画"}
MIME_TYPE = "application/x-animref-image-uids"
# UI_QT_SAVE_REORDER_V1
MIME_REFERENCE_TYPE = "application/x-animref-reference-uid"

# UI_QT_REFERENCE_AUTOSCROLL_V1
# Called while the reference list is receiving an internal drag.
def _reference_edge_scroll_step(y, viewport_height):
    """Signed pixel movement per timer tick: negative=up, positive=down.

    Uses viewport coordinates, so it works even after the list has scrolled.
    The 64 px outer band scrolls; closer to an edge means faster scrolling.
    """
    if viewport_height <= 0 or y < 0 or y >= viewport_height:
        return 0
    margin = min(64, max(20, int(viewport_height * 0.15)), max(1, viewport_height // 3))
    if y < margin:
        return -max(4, int(4 + 22 * (margin - y) / margin))
    if y >= viewport_height - margin:
        distance = viewport_height - 1 - y
        return max(4, int(4 + 22 * (margin - distance) / margin))
    return 0

# UI1_EXPLORER_IMAGE_DROP_V1
# Keep supported suffixes aligned with Blender's image_manager.py.
SUPPORTED_IMAGE_EXTENSIONS = frozenset({
    ".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp", ".exr"
})


def _has_local_image_urls(mime_data):
    """Check Explorer file drag MIME without doing disk IO on each mouse move."""
    if not mime_data.hasUrls():
        return False
    return any(
        url.isLocalFile()
        and Path(url.toLocalFile()).suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS
        for url in mime_data.urls()
    )


def _dropped_image_paths(mime_data):
    """Return supported existing local image paths, removing duplicate URLs.

    Return at most 101 entries so caller can reject >100 files explicitly.
    Directories, web URLs and unsupported file types are ignored.
    """
    if not mime_data.hasUrls():
        return []
    result = []
    seen = set()
    for url in mime_data.urls():
        if not url.isLocalFile():
            continue
        filename = url.toLocalFile()
        if not filename:
            continue
        path = Path(filename)
        if path.suffix.lower() not in SUPPORTED_IMAGE_EXTENSIONS:
            continue
        try:
            if not path.is_file():
                continue
        except (OSError, ValueError):
            continue
        key = os.path.normcase(os.path.normpath(filename))
        if key in seen:
            continue
        seen.add(key)
        result.append(filename)
        if len(result) > 100:
            break
    return result

STYLE = """
QWidget { background: #0b0820; color: #f2f0fa; font-size: 13px; }
QMainWindow { background: #0b0820; }
QLabel { background: transparent; }
QFrame#pane { border: 1px solid #33304a; border-radius: 6px; background: #100c2b; }
QFrame#referenceRow { background: #100c2b; border-bottom: 1px solid #55516c; }
QLabel#heading { color: #f4f1fb; font-size: 17px; font-weight: 600; }
QLabel#muted { color: #bbb7ce; }
QLabel#status { color: #aaa5c5; font-size: 11px; }
QPushButton { background: #2b2750; border: 1px solid #4d4974; border-radius: 5px;
              padding: 7px 10px; }
QPushButton:hover { background: #403966; }
QPushButton:pressed { background: #585080; }
QPushButton#pageNav {
    background: #252047; color: #e3dff2;
    border: 1px solid #575078; border-bottom: 3px solid #575078;
    padding: 7px 14px; font-weight: 600;
}
QPushButton#pageNav:hover:enabled { background: #3a325f; }
QPushButton#pageNav:pressed:enabled { background: #30274f; }
QPushButton#pageNav:checked {
    background: #514080; color: #ffffff;
    border-color: #9383c9; border-bottom-color: #eee5ff;
}
QPushButton#pageNav:checked:hover:enabled { background: #604b94; }
QPushButton#pageNav:checked:pressed:enabled { background: #413265; }
QPushButton#pageNav:focus:enabled {
    border-top-color: #ffe5a6;
    border-left-color: #ffe5a6;
    border-right-color: #ffe5a6;
}
QPushButton#pageNav:disabled {
    background: #19162c; color: #9e98b2; border-color: #413a57;
}
QPushButton#pageNav:checked:disabled {
    background: #382d59; color: #dad2eb;
    border-color: #73639b; border-bottom-color: #ccbaf0;
}
QPushButton#primary { background: #2a5b45; border: 1px solid #488b6b; }
QPushButton#primary:hover { background: #327958; }
QPushButton#storyboard { background: #245d22; border: 0px; }
QPushButton#layout { background: #1c4b8c; border: 0px; }
QPushButton#keyframe { background: #83383e; border: 0px; }
QPushButton#storyboard:checked { background: #3e9739; border: 2px solid #c8ffc2; }
QPushButton#layout:checked { background: #357cdc; border: 2px solid #bcdfff; }
QPushButton#keyframe:checked { background: #e05b62; border: 2px solid #ffcbce; }
QComboBox, QSpinBox, QPlainTextEdit { background: #191532; border: 1px solid #48435d;
                                  border-radius: 4px; padding: 5px; }
QListWidget { background: #0f0b29; border: 1px solid #393451; outline: 0px; }
QListWidget::item:selected { background: #302957; border: 1px solid #9188be; }
QListWidget::item:hover { background: #211b43; }
QSplitter::handle { background: #55516a; width: 4px; }
QScrollBar:vertical { background: #121027; width: 12px; }
QScrollBar::handle:vertical { background: #635e83; border-radius: 5px; }
"""


def _thumbnail(path, size=QSize(152, 116), categories=()):
    canvas = QPixmap(size)
    canvas.fill(QColor("#211d37"))
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    img = QPixmap(str(path)) if path and Path(path).is_file() else QPixmap()
    if not img.isNull():
        scaled = img.scaled(
            size.width() - 10, size.height() - 14,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        x = (size.width() - scaled.width()) // 2
        y = (size.height() - scaled.height()) // 2
        painter.drawPixmap(x, y, scaled)
    else:
        painter.setPen(QColor("#c3bfd2"))
        painter.drawText(canvas.rect(), Qt.AlignmentFlag.AlignCenter, "IMAGE\n未取得")
    painter.setPen(QPen(QColor("#56516e"), 2))
    painter.drawRect(1, 1, size.width()-3, size.height()-3)
    cats = [c for c in COLORS if c in categories]
    if cats:
        width = (size.width()-8) // len(cats)
        for i, cat in enumerate(cats):
            painter.fillRect(4 + i*width, size.height()-9, width, 5, QColor(COLORS[cat]))
    painter.end()
    return canvas


class AssetGrid(QListWidget):
    filePathsDropped = Signal(list)

    def __init__(self, reference_target):
        super().__init__()
        self._reference_target = reference_target
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setFlow(QListWidget.Flow.LeftToRight)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setMovement(QListWidget.Movement.Static)
        self.setWrapping(True)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDragDropMode(QListWidget.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.CopyAction)
        self.setIconSize(QSize(152, 116))
        self.setGridSize(QSize(180, 163))
        self.setSpacing(7)
        self.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)

    def ordered_selection(self):
        return sorted(self.selectedItems(), key=self.row)

    def startDrag(self, supported_actions):
        selected = self.ordered_selection()
        if not selected:
            return
        payload = {
            "uids": [item.data(Qt.ItemDataRole.UserRole) for item in selected],
            "target": self._reference_target(),
        }
        data = QMimeData()
        data.setData(MIME_TYPE, json.dumps(payload).encode("utf-8"))
        drag = QDrag(self)
        drag.setMimeData(data)
        drag.setPixmap(selected[0].icon().pixmap(110, 86))
        drag.exec(Qt.DropAction.CopyAction)

    def dragEnterEvent(self, event):
        if _has_local_image_urls(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if _has_local_image_urls(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        if not _has_local_image_urls(event.mimeData()):
            event.ignore()
            return
        paths = _dropped_image_paths(event.mimeData())
        if not paths:
            event.ignore()
            return
        self.filePathsDropped.emit(paths)
        event.acceptProposedAction()


class ReferenceList(QListWidget):
    imagesDropped = Signal(dict, int)
    reorderRequested = Signal(str, int)  # reference UID, destination insertion slot

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QListWidget.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setDropIndicatorShown(False)
        self._insertion_marker = QFrame(self.viewport())
        self._insertion_marker.setStyleSheet("background-color: #bdadff")
        self._insertion_marker.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._insertion_marker.hide()
        self.setSpacing(4)
        self.setSelectionMode(QListWidget.SelectionMode.SingleSelection)

        # dragMoveEvent is overridden below, so Qt's default autoscroll
        # doesn't run. Use our own timer for smooth, stationary hover.
        self.setAutoScroll(False)
        self.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self._drag_hover_y = None
        self._drag_autoscroll = QTimer(self)
        self._drag_autoscroll.setInterval(35)
        self._drag_autoscroll.timeout.connect(self._scroll_while_dragging)

    def _stop_drag_autoscroll(self):
        self._drag_autoscroll.stop()
        self._drag_hover_y = None

    def _set_drag_autoscroll(self, y):
        step = _reference_edge_scroll_step(y, self.viewport().height())
        if step == 0:
            self._stop_drag_autoscroll()
            return
        self._drag_hover_y = y
        if not self._drag_autoscroll.isActive():
            self._drag_autoscroll.start()

    def _scroll_while_dragging(self):
        if self._drag_hover_y is None:
            self._stop_drag_autoscroll()
            return
        step = _reference_edge_scroll_step(
            self._drag_hover_y, self.viewport().height()
        )
        bar = self.verticalScrollBar()
        new_value = max(bar.minimum(), min(bar.maximum(), bar.value() + step))
        if step == 0 or new_value == bar.value():
            self._stop_drag_autoscroll()
            return
        bar.setValue(new_value)
        self._show_insertion_marker(self._drag_hover_y)

    def startDrag(self, supported_actions):
        # Internal drag carries the ReferenceItem's stable UID, NOT the image ID.
        item = self.currentItem()
        if item is None:
            return
        uid = item.data(Qt.ItemDataRole.UserRole)
        if not uid:
            return
        mime = QMimeData()
        mime.setData(MIME_REFERENCE_TYPE, str(uid).encode("utf-8"))
        drag = QDrag(self)
        drag.setMimeData(mime)
        try:
            drag.exec(Qt.DropAction.MoveAction)
        finally:
            # Also stop when a drag is cancelled with Escape or released outside.
            self._stop_drag_autoscroll()
            self._insertion_marker.hide()

    def _insertion_index_at(self, position):
        """Find a slot [0..count], including the gaps between item rectangles."""
        item = self.itemAt(position)
        if item is not None:
            return self.row(item) + (position.y() >= self.visualItemRect(item).center().y())
        return self._insertion_slot(position.y())

    def _insertion_slot(self, y):
        for row in range(self.count()):
            if y < self.visualItemRect(self.item(row)).center().y():
                return row
        return self.count()

    def _show_insertion_marker(self, y):
        slot = self._insertion_slot(y)
        if slot < self.count():
            edge = self.visualItemRect(self.item(slot)).top()
        elif self.count():
            edge = self.visualItemRect(self.item(slot - 1)).bottom() + 1
        else:
            edge = 2
        edge = max(0, min(edge, self.viewport().height() - 2))
        self._insertion_marker.setGeometry(0, edge, self.viewport().width(), 2)
        self._insertion_marker.raise_()
        self._insertion_marker.show()

    def _accepts_drag(self, event):
        return ((isinstance(event.source(), AssetGrid) and event.mimeData().hasFormat(MIME_TYPE))
                or (event.source() is self and event.mimeData().hasFormat(MIME_REFERENCE_TYPE)))

    def dragEnterEvent(self, event):
        if self._accepts_drag(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if self._accepts_drag(event):
            y = event.position().toPoint().y()
            self._set_drag_autoscroll(y)
            self._show_insertion_marker(y)
            event.acceptProposedAction()
        else:
            self._stop_drag_autoscroll()
            self._insertion_marker.hide()
            event.ignore()

    def dragLeaveEvent(self, event):
        self._stop_drag_autoscroll()
        self._insertion_marker.hide()
        event.accept()

    def dropEvent(self, event):
        self._stop_drag_autoscroll()
        self._insertion_marker.hide()
        if not self._accepts_drag(event):
            event.ignore()
            return
        insertion_index = self._insertion_index_at(event.position().toPoint())
        try:
            if event.mimeData().hasFormat(MIME_TYPE):
                payload = json.loads(bytes(event.mimeData().data(MIME_TYPE)))
                if not isinstance(payload, dict) or not isinstance(payload.get("uids"), list):
                    event.ignore()
                    return
                self.imagesDropped.emit(payload, insertion_index)
            else:
                uid = bytes(event.mimeData().data(MIME_REFERENCE_TYPE)).decode("utf-8")
                self.reorderRequested.emit(uid, insertion_index)
        except (UnicodeError, ValueError):
            event.ignore()
            return
        event.acceptProposedAction()


class RefRow(QFrame):
    def __init__(self, number, ref, asset, parent=None):
        super().__init__(parent)
        self.setObjectName("referenceRow")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 8, 10, 8)
        self.thumb = QLabel()
        self.thumb.setFixedSize(126, 91)
        h.addWidget(self.thumb)
        data = QVBoxLayout()
        self.labels = [QLabel() for _ in range(3)]
        self.labels[0].setStyleSheet("font-weight: 600")
        for i, label in enumerate(self.labels):
            label.setWordWrap(True)
            if i:
                label.setObjectName("muted")
            data.addWidget(label)
        h.addLayout(data, 1)
        self._path = None
        self.set_content(number, ref, asset)

    def set_content(self, number, ref, asset):
        path = asset.get("path", "")
        if path != self._path:
            self.thumb.setPixmap(_thumbnail(path, QSize(126, 91)))
            self._path = path
        name = asset.get("name", "画像が見つかりません")
        self.labels[0].setText(f"{number:02d}  {name}")
        self.labels[1].setText(f"{ref['start']}–{ref['end']}f   ({ref['duration']}f)")
        self.labels[2].setText(ref.get("instruction", "")[:65] or "指示なし")


# UI_V3_TIMELINE_LIVE_CLIENT

def manager_data_key(state):
    """Ignore playback-only changes when deciding to redraw Manager widgets."""
    if not state:
        return None
    return {k: v for k, v in state.items()
            if k not in ('scene', 'scene_token', 'frame', 'display_frame', 'display_reference_uid',
                         'state_version', 'structure_version', 'project_revision', 'project_dirty',
                         'history', 'auto_sync', 'overlay_enabled', 'overlay_opacity')}


def _list_scroll_position(view):
    """Capture the first visible UID and its pixel offset before relayout."""
    role = Qt.ItemDataRole.UserRole
    items = [view.item(row) for row in range(view.count())]
    for row, item in enumerate(items):
        rect = view.visualItemRect(item)
        if rect.intersects(view.viewport().rect()):
            nearby = items[row:] + list(reversed(items[:row]))
            return ([item.data(role) for item in nearby], rect.top(),
                    view.horizontalScrollBar().value(), view.verticalScrollBar().value())
    return ([], 0, view.horizontalScrollBar().value(), view.verticalScrollBar().value())


def _restore_list_scroll(view, position):
    view.doItemsLayout()
    if position is None:
        view.horizontalScrollBar().setValue(0)
        view.verticalScrollBar().setValue(0)
        return
    uids, offset, x, y = position
    role = Qt.ItemDataRole.UserRole
    items = {view.item(row).data(role): view.item(row) for row in range(view.count())}
    anchor = next((items[uid] for uid in uids if uid in items), None)
    bar = view.verticalScrollBar()
    if anchor is None:
        bar.setValue(y)
    else:
        bar.setValue(bar.value() + view.visualItemRect(anchor).top() - offset)
    view.horizontalScrollBar().setValue(x)


class PageNavigationButton(QPushButton):
    def nextCheckState(self):
        """Activation requests a page change. The stack sets the checked state."""


class ManagerWindow(QMainWindow):
    def __init__(self, session_dir=None, demo=False):
        super().__init__()
        self.session_dir = Path(session_dir) if session_dir else None
        self.demo = demo
        self.state = None
        self._live_file_version = None
        self._live_schema = None
        self._live_needs_snapshot = False
        self._last_live_state_at = 0.0
        self._last_viewer_probe_at = 0.0
        self._viewer_probe_pending = False
        self._queued_viewer_command = None
        self._queued_sync_enabled = None  # UI_V3_2_SYNC_INTENT_QUEUE
        self._sync_request_id = None
        self._queued_overlay_enabled = None  # UI_V4_CAMERA_OVERLAY
        self._queued_overlay_opacity = None
        self._overlay_request_id = None
        self._overlay_request_kind = None
        self._manager_data_key = None
        self._manager_needs_render = False
        self._rendered_project_token = None
        self._rendered_images = []
        self._rendered_cut_names = None
        self._rendered_ref_scope = None
        self._rendered_refs = []
        self._editor_reference = None
        self._blocked_project_change = False
        self._new_after_save = None
        self._history_after_edit = None
        self._discard_history_draft = False
        self.pending = None
        self.pending_since = 0.0
        self.last_response = time.monotonic()
        self.selected_uid = None
        self.ref_index = -1
        self.setWindowTitle("AnimRef Manager — 資料登録")
        self.resize(1280, 770)
        self.setMinimumSize(900, 560)
        self.setStyleSheet(STYLE)
        self._setup_ui()
        self._setup_page_switcher()
        self._setup_history_shortcuts()
        self.poller = QTimer(self)
        self.poller.setTimerType(Qt.TimerType.PreciseTimer)
        self.poller.timeout.connect(self._poll)
        if self.demo:
            self.state = demo_data()
            self._render()
            self._set_status("デモモード：Blenderには接続していません")
        else:
            self._manager_page.setEnabled(False)
            self.command("snapshot")
            self.poller.start(LIVE_INTERVAL_MS)

    def _setup_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        full = QVBoxLayout(root)
        full.setContentsMargins(14, 12, 14, 10)
        header = QHBoxLayout()
        title = QLabel("AnimRef Manager")
        title.setObjectName("heading")
        header.addWidget(title)
        self.project_label = QLabel("Blenderに接続中…")
        self.project_label.setObjectName("muted")
        header.addWidget(self.project_label, 1)
        refresh = QPushButton("更新")
        refresh.clicked.connect(lambda: self.command("refresh_viewer" if self.state else "snapshot"))
        header.addWidget(refresh)
        self._history_buttons = {}
        for direction, text in (("undo", "元に戻す"), ("redo", "やり直す")):
            button = QPushButton(text)
            button.setEnabled(False)
            button.clicked.connect(lambda checked=False, action=direction: self._request_history(action))
            self._history_buttons[direction] = button
            header.addWidget(button)
        new = QPushButton("新規作成")
        new.clicked.connect(self._new_project)
        header.addWidget(new)
        load = QPushButton("JSON読込")
        load.clicked.connect(self._load_project)
        header.addWidget(load)
        save = QPushButton("上書き保存")
        save.setToolTip("既存のAnimRef JSONへ保存（未保存の場合は名前を付けて保存）")
        save.clicked.connect(self._save_project)
        header.addWidget(save)
        save_as = QPushButton("名前を付けて保存…")
        save_as.clicked.connect(self._save_project_as)
        header.addWidget(save_as)
        full.addLayout(header)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        full.addWidget(splitter, 1)
        left = QFrame()
        left.setObjectName("pane")
        right = QFrame()
        right.setObjectName("pane")
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([810, 440])

        ll = QVBoxLayout(left)
        ll.setContentsMargins(14, 14, 14, 14)
        row = QHBoxLayout()
        self.category_buttons = {}
        for key, name, obj in [
            ("STORYBOARD", "絵コンテ", "storyboard"),
            ("LAYOUT", "レイアウト", "layout"),
            ("KEYFRAME", "原画", "keyframe"),
        ]:
            button = QPushButton(name)
            button.setObjectName(obj)
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, c=key: self.command("select_category", category=c))
            row.addWidget(button)
            self.category_buttons[key] = button
        ll.addLayout(row)
        cut_bar = QHBoxLayout()
        cut_bar.addWidget(QLabel("Cut"))
        self.cut_combo = QComboBox()
        self.cut_combo.currentIndexChanged.connect(self._cut_changed)
        cut_bar.addWidget(self.cut_combo, 1)
        add_cut = QPushButton("＋ カット")
        add_cut.clicked.connect(lambda: self.command("add_cut"))
        cut_bar.addWidget(add_cut)
        del_cut = QPushButton("カット削除")
        del_cut.clicked.connect(self._delete_cut)
        cut_bar.addWidget(del_cut)
        ll.addLayout(cut_bar)
        self.cut_name = QLabel("登録資料")
        self.cut_name.setObjectName("heading")
        ll.addWidget(self.cut_name)
        self.ref_list = ReferenceList()
        self.ref_list.currentRowChanged.connect(self._ref_changed)
        self.ref_list.imagesDropped.connect(self._add_dropped_images)
        self.ref_list.reorderRequested.connect(self._reorder_ref)
        ll.addWidget(self.ref_list, 1)
        ref_commands = QHBoxLayout()
        for label, callback in [
            ("上へ", lambda: self._move_ref(-1)),
            ("下へ", lambda: self._move_ref(1)),
            ("削除", self._delete_ref),
        ]:
            btn = QPushButton(label)
            btn.clicked.connect(callback)
            ref_commands.addWidget(btn)
        ref_commands.addStretch(1)
        ll.addLayout(ref_commands)
        editor = QFrame()
        editor.setObjectName("pane")
        detail = QVBoxLayout(editor)
        dtitle = QLabel("選択資料の編集")
        dtitle.setObjectName("heading")
        detail.addWidget(dtitle)
        duration_bar = QHBoxLayout()
        duration_bar.addWidget(QLabel("表示フレーム数"))
        self.duration = QSpinBox()
        self.duration.setRange(1, 1_000_000)
        duration_bar.addWidget(self.duration)
        duration_bar.addStretch(1)
        detail.addLayout(duration_bar)
        self.instruction = QPlainTextEdit()
        self.instruction.setPlaceholderText("作画・演出の指示を入力")
        self.instruction.setMaximumHeight(90)
        detail.addWidget(self.instruction)
        apply = QPushButton("表示尺・指示文を保存")
        apply.setObjectName("primary")
        apply.clicked.connect(self._apply_ref)
        detail.addWidget(apply)
        ll.addWidget(editor)

        rr = QVBoxLayout(right)
        rr.setContentsMargins(14, 14, 14, 14)
        right_head = QHBoxLayout()
        heading = QLabel("画像プール")
        heading.setObjectName("heading")
        right_head.addWidget(heading)
        self.image_count = QLabel("0枚")
        self.image_count.setObjectName("muted")
        self.image_count.setToolTip("画像プールで Ctrl+A を押すと全画像を選択します")
        right_head.addWidget(self.image_count)
        right_head.addStretch(1)
        rr.addLayout(right_head)
        self.assets = AssetGrid(self._reference_target)
        self.assets.filePathsDropped.connect(self._import_dropped_files)
        self.assets.itemDoubleClicked.connect(self._add_double_clicked_image)
        rr.addWidget(self.assets, 1)
        import_row = QHBoxLayout()
        import_images = QPushButton("画像を追加…")
        import_images.clicked.connect(self._import_images)
        import_row.addWidget(import_images)
        self.remove_images_button = QPushButton("選択画像を削除…")
        self.remove_images_button.setEnabled(False)
        self.remove_images_button.clicked.connect(self._remove_selected_images)
        self.assets.itemSelectionChanged.connect(self._refresh_asset_selection)
        import_row.addWidget(self.remove_images_button)
        register = QPushButton("← 選択画像を登録")
        register.setObjectName("primary")
        register.clicked.connect(self._add_selected_image)
        import_row.addWidget(register)
        rr.addLayout(import_row)
        note = QLabel("エクスプローラーから画像をここへドロップして追加できます。画像プールから左側へドラッグすると資料登録できます。")
        note.setObjectName("muted")
        note.setWordWrap(True)
        rr.addWidget(note)
        self.status = QLabel("起動中…")
        self.status.setObjectName("status")
        full.addWidget(self.status)

    # UI_QT_VIEWER_STACK_V1
    def _setup_page_switcher(self):
        """Wrap the existing manager widget without recreating its controls.

        The manager's original central widget remains alive in the stack; this
        protects reference-list scroll position, D&D connections and form state.
        """
        manager_page = self.takeCentralWidget()
        if manager_page is None:
            raise RuntimeError("Manager page not initialized")
        shell = QWidget()
        outer = QVBoxLayout(shell)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        navigation = QFrame()
        nav_layout = QHBoxLayout(navigation)
        nav_layout.setContentsMargins(16, 8, 16, 8)
        nav_layout.addWidget(QLabel("AnimRef"))
        self.viewer_nav = PageNavigationButton("閲覧（Viewer）")
        self.manager_nav = PageNavigationButton("登録・編集（Manager）")
        for button in (self.viewer_nav, self.manager_nav):
            button.setObjectName("pageNav")
            button.setCheckable(True)
            nav_layout.addWidget(button)
        nav_layout.addStretch(1)
        outer.addWidget(navigation)

        self._viewer_page = ViewerPage()
        self._viewer_page.categoryRequested.connect(
            lambda category: self.command("select_category", category=category)
        )
        self._viewer_page.refreshRequested.connect(
            lambda: self.command("refresh_viewer" if self.state else "snapshot")
        )
        self._viewer_page.syncRequested.connect(self._request_auto_sync)
        self._viewer_page.cutRequested.connect(self._request_viewer_cut)
        self._viewer_page.overlayRequested.connect(self._request_overlay_enabled)
        self._viewer_page.opacityRequested.connect(self._request_overlay_opacity)
        self._pages = QStackedWidget()
        self._pages.addWidget(self._viewer_page)
        self._pages.addWidget(manager_page)
        outer.addWidget(self._pages, 1)
        self.setCentralWidget(shell)
        self._manager_page = manager_page
        self.viewer_nav.clicked.connect(lambda: self._set_page("viewer"))
        self.manager_nav.clicked.connect(lambda: self._set_page("manager"))
        self._pages.currentChanged.connect(self._sync_page_navigation)
        self._set_page("viewer", refresh=False)
        self._sync_page_navigation()
        self.setWindowTitle("AnimRef — Viewer / Manager")

    def _sync_page_navigation(self):
        current = self._pages.currentWidget()
        if current is self._viewer_page:
            self.manager_nav.setChecked(False)
            self.viewer_nav.setChecked(True)
        elif current is self._manager_page:
            self.viewer_nav.setChecked(False)
            self.manager_nav.setChecked(True)

    def _setup_history_shortcuts(self):
        self._history_shortcuts = {"undo": [], "redo": []}
        for direction, keys in (("undo", "Ctrl+Z"), ("redo", "Ctrl+Y"), ("redo", "Ctrl+Shift+Z")):
            shortcut = QShortcut(QKeySequence(keys), self._manager_page)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda action=direction: self._request_history(action, shortcut=True))
            self._history_shortcuts[direction].append(shortcut)
        QApplication.instance().focusChanged.connect(self._refresh_history_controls)
        self._refresh_history_controls()

    def _history_text_focus(self):
        return isinstance(QApplication.focusWidget(), (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox))

    def _refresh_history_controls(self, *_):
        history = (self.state or {}).get("history", {})
        ready = not (self.demo or self.pending or self._blocked_project_change)
        shortcuts_allowed = not self._history_text_focus()
        for direction, shortcut_text in (("undo", "Ctrl+Z"), ("redo", "Ctrl+Y / Ctrl+Shift+Z")):
            button = self._history_buttons[direction]
            operation = history.get(direction)
            button.setEnabled(bool(ready and operation))
            button.setToolTip(f"{button.text()}：{operation}（{shortcut_text}）" if operation
                              else history.get("notice") or "対象の編集履歴がありません")
            for shortcut in self._history_shortcuts[direction]:
                shortcut.setEnabled(bool(ready and operation and shortcuts_allowed))

    def _confirm_history_draft(self, direction):
        dialog = QMessageBox(self)
        dialog.setWindowTitle("未確定の編集")
        dialog.setIcon(QMessageBox.Icon.Warning)
        dialog.setText("表示尺・指示文に未確定の編集があります。")
        dialog.setInformativeText(
            "確定すると、その編集が直後の「元に戻す」の対象になります。" if direction == "undo" else
            "確定すると新しい編集になるため、それまでの「やり直し」履歴は消去されます。")
        apply = dialog.addButton("編集を確定", QMessageBox.ButtonRole.AcceptRole)
        discard = dialog.addButton("未確定の編集を破棄して操作", QMessageBox.ButtonRole.DestructiveRole)
        dialog.addButton(QMessageBox.StandardButton.Cancel)
        dialog.setDefaultButton(QMessageBox.StandardButton.Cancel)
        dialog.exec()
        selected = dialog.clickedButton()
        dialog.deleteLater()
        if selected == apply:
            return "apply"
        if selected == discard:
            return "discard"
        return "cancel"

    def _request_history(self, direction, shortcut=False):
        if shortcut and self._history_text_focus():
            return
        if (self.demo or self.pending or not self.state or self._blocked_project_change
                or self._pages.currentWidget() is not self._manager_page):
            return
        history = self.state.get("history", {})
        if not history.get(direction):
            return
        token = self.state.get("project_token")
        version = history["version"]
        draft = self._editor_update_for_save()
        choice = self._confirm_history_draft(direction) if draft is not None else "none"
        if choice == "cancel":
            return
        if (self.pending or token != self.state.get("project_token")
                or version != self.state.get("history", {}).get("version")):
            self._set_status("Projectまたは編集履歴が変わりました。もう一度操作してください。", True)
            return
        self._set_project_edit_busy(True)
        if choice == "apply":
            self.command("update_reference", **draft)
            if self.pending:
                self._history_after_edit = (direction, token)
        else:
            self.command(direction, history_version=version)
            if self.pending:
                self._discard_history_draft = choice == "discard"
        if not self.pending:
            self._set_project_edit_busy(False)

    def _finish_history_step(self, applied):
        if self._pending_action == "update_reference" and self._history_after_edit is not None:
            direction, token = self._history_after_edit
            self._history_after_edit = None
            if applied and self.state.get("project_token") == token:
                history = self.state.get("history", {})
                if history.get(direction):
                    self.command(direction, history_version=history["version"])
                    if self.pending:
                        return
                elif direction == "redo":
                    self._set_status("編集を確定しました。以前のやり直し履歴は消去されました。")
            self._set_project_edit_busy(False)
        elif self._pending_action in {"undo", "redo"}:
            if applied and self._discard_history_draft:
                self._ref_changed(self.ref_list.currentRow())
            self._discard_history_draft = False
            self._set_project_edit_busy(False)
        self._refresh_history_controls()

    def _set_page(self, page, refresh=True):
        """Switch views without destroying Manager state or losing unsaved edits."""
        if page == "viewer":
            # A response snapshot re-renders the manager editor. Do not silently
            # replace unsaved duration/instruction text as we switch pages.
            if self._editor_update_for_save() is not None:
                QMessageBox.information(
                    self,
                    "未保存の編集内容",
                    "表示尺・指示文の変更を先に保存してからViewerへ切り替えてください。",
                )
                return
            self._pages.setCurrentWidget(self._viewer_page)
            if self.state is not None:
                self._viewer_page.set_snapshot(self.state)
            if refresh and self.state is not None and not self.demo and not self.pending:
                self.command("snapshot")
        else:
            self._pages.setCurrentWidget(self._manager_page)
            if self.state is not None and getattr(self, '_manager_needs_render', False):
                # Restore new Blender-side changes only when data changed;
                # Timeline ticks alone must not reset Manager scrolling.
                self._render()

    def _request_viewer_cut(self, index):
        if not self.state:
            return
        cuts = self.state.get('cuts', [])
        if not isinstance(index, int) or not 0 <= index < len(cuts):
            self._set_status('カットを選択できませんでした', True)
            return
        if index != self.state.get('active_cut_index'):
            self.command('select_cut', index=index)

    def _request_auto_sync(self, enabled):
        """Qt owns sync *interaction*; Blender Project is the source of truth.

        Queue the most recent user intent across all in-flight requests,
        including V-3.1's background snapshot probe. Never silently discard a
        toggle or let a stale notification flip it back before acknowledgement.
        """
        if self.demo or self._blocked_project_change:
            return
        if self.state is None:
            self._set_status('Blenderへの接続を確認してください', True)
            return
        wanted = bool(enabled)
        self._viewer_page._sync_pending = wanted
        if self.pending:
            self._queued_sync_enabled = wanted
            self._set_status('自動同期の切替を予約しました')
            return
        self.command('set_auto_sync', enabled=wanted)
        if self.pending:
            self._sync_request_id = self.pending
            self._set_status('自動同期の設定をBlenderへ反映中…')
        else:
            # Request creation failed; do not leave an unconfirmed setting.
            self._viewer_page._sync_pending = None
            self._viewer_page.set_snapshot(self.state)

    def _request_overlay_enabled(self, enabled):
        if self.demo or self.state is None or self._blocked_project_change:
            return
        wanted = bool(enabled)
        self._viewer_page._overlay_pending = wanted
        self._queued_overlay_enabled = wanted
        self._set_status('カメラ重畳の切替を予約しました')

    def _request_overlay_opacity(self, percent):
        if self.demo or self.state is None or self._blocked_project_change:
            return
        wanted = max(0, min(100, int(percent)))
        self._viewer_page._opacity_pending = wanted
        self._queued_overlay_opacity = wanted

    def _set_status(self, text, error=False):
        self.status.setText(text)
        self.status.setStyleSheet("color: #ff9999" if error else "color: #b6b3ce")
        if self.state is None or self._pages.currentWidget() is self._viewer_page:
            self._viewer_page.status.setText(text)

    # A queued interaction belongs to the Project that produced its UI.
    def _clear_project_intents(self):
        self._queued_viewer_command = None
        self._queued_sync_enabled = None
        self._queued_overlay_enabled = None
        self._queued_overlay_opacity = None
        self._sync_request_id = None
        self._overlay_request_id = None
        self._overlay_request_kind = None
        self._viewer_page._sync_pending = None
        self._viewer_page._overlay_pending = None
        self._viewer_page._opacity_pending = None
        self._viewer_page._opacity_timer.stop()
        self._viewer_page.opacity_slider.setSliderDown(False)

    def _apply_snapshot(self, incoming, allow_project_change=False):
        if self.state is not None and (
                incoming.get('state_version', 0) < self.state.get('state_version', 0)):
            return False
        if (self.state is not None and 'structure_version' in self.state
                and 'structure_version' in incoming
                and incoming.get('state_version') == self.state.get('state_version')
                and (incoming['structure_version'] != self.state['structure_version']
                     or incoming.get('project_token') != self.state.get('project_token'))):
            return False
        changed = (self.state is not None and
                   self.state.get('project_token') != incoming.get('project_token'))
        manager_visible = self._pages.currentWidget() is self._manager_page
        if changed:
            self._clear_project_intents()
            if not allow_project_change and (QApplication.activeModalWidget() is not None or
                    (manager_visible and self._editor_update_for_save() is not None)):
                self._blocked_project_change = True
                self._set_status(
                    "Projectが変わりました。未適用の入力を元に戻すまで操作を停止します。", True)
                return False
            self.selected_uid = None
            self.ref_index = -1
        self._blocked_project_change = False
        previous = self.state
        self.state = incoming
        self._manager_needs_render = manager_data_key(incoming) != self._manager_data_key
        if (not changed and previous is not None and self._manager_needs_render
                and previous['images'] != incoming['images']
                and self._apply_asset_removals(previous, incoming)):
            self._manager_data_key = manager_data_key(incoming)
            self._manager_needs_render = False
        if manager_visible and self._manager_needs_render:
            self._render()
        else:
            self.project_label.setText(
                f"{incoming['project']}  /  Scene: {incoming['scene']}  /  {incoming['frame']}f")
            self._viewer_page.set_snapshot(incoming)
        if "history" in incoming:
            self._refresh_history_controls()
            notice = incoming["history"].get("notice")
            if notice and (previous is None or previous.get("history") != incoming["history"]):
                self._set_status(notice, True)
        return True

    def command(self, action, **args):
        if self.demo:
            self._set_status("デモモードは読み取り専用です")
            return
        if self.session_dir is None:
            self._set_status("Blenderとの接続先が見つかりません", True)
            return
        if self._blocked_project_change and action != "snapshot":
            self._set_status("Sceneが変わりました。元のSceneに戻るか、入力を元に戻してください。", True)
            return
        if action != "snapshot" and not self.state:
            self._set_status("Blenderとの接続を確認してください", True)
            return
        if self.pending:
            if self._viewer_probe_pending and self._queued_viewer_command is None:
                # User commands take priority over the background snapshot probe.
                # Run them after its response without dropping the user's click.
                self._queued_viewer_command = (action, args)
                return
            self._set_status("前の操作を処理中です")
            return
        ident = uuid4().hex
        request = {"id": ident, "action": action, "args": args}
        if self.state is not None:
            request["expect_project_token"] = self.state.get("project_token")
        try:
            write_json_atomic(self.session_dir / "requests" / (ident + ".json"), request)
        except (OSError, ValueError) as exc:
            self._set_status(f"接続エラー: {exc}", True)
            return
        self.pending = ident
        self._pending_action = action
        self.pending_since = time.monotonic()
        self._refresh_history_controls()
        self._set_status("Blenderへの接続待ち…" if self.state is None else "Blenderで処理中…")

    def _poll(self):
        if self.demo:
            return
        if not self.pending:
            if getattr(self, '_queued_sync_enabled', None) is not None:
                wanted = self._queued_sync_enabled
                self._queued_sync_enabled = None
                # A prior command may already have applied the final intent.
                if self.state is not None and bool(self.state.get('auto_sync')) == wanted:
                    self._viewer_page._sync_pending = None
                    self._viewer_page.set_snapshot(self.state)
                else:
                    self._request_auto_sync(wanted)
                return
            if getattr(self, '_queued_overlay_enabled', None) is not None:
                wanted = self._queued_overlay_enabled
                self._queued_overlay_enabled = None
                if self.state is not None and bool(self.state.get('overlay_enabled', False)) == wanted:
                    self._viewer_page._overlay_pending = None
                    self._viewer_page.set_snapshot(self.state)
                else:
                    self.command('set_overlay_enabled', enabled=wanted)
                    if self.pending:
                        self._overlay_request_id = self.pending
                        self._overlay_request_kind = 'enabled'
                return
            if getattr(self, '_queued_overlay_opacity', None) is not None:
                wanted = self._queued_overlay_opacity
                self._queued_overlay_opacity = None
                actual = round(100 * float(self.state.get('overlay_opacity', 0.5))) if self.state else None
                if actual == wanted:
                    self._viewer_page._opacity_pending = None
                    self._viewer_page.set_snapshot(self.state)
                else:
                    self.command('set_overlay_opacity', percent=wanted)
                    if self.pending:
                        self._overlay_request_id = self.pending
                        self._overlay_request_kind = 'opacity'
                return
            if self._queued_viewer_command is not None:
                action, args = self._queued_viewer_command
                self._queued_viewer_command = None
                self.command(action, **args)
                return
            self._poll_live_state()
            if self._pages.currentWidget() is self._viewer_page:
                self._viewer_page.refresh_preview_file()
            self._poll_viewer_snapshot_fallback()
            return
        path = self.session_dir / "responses" / (self.pending + ".json")
        if path.exists():
            try:
                data = read_json(path)
                path.unlink(missing_ok=True)
                if not isinstance(data, dict):
                    raise ValueError("Blenderの応答形式が不正です")
                is_sync_response = self.pending == getattr(self, '_sync_request_id', None)
                is_overlay_response = self.pending == getattr(self, '_overlay_request_id', None)
                overlay_kind = self._overlay_request_kind if is_overlay_response else None
                self.pending = None
                self.last_response = time.monotonic()
                was_probe = self._viewer_probe_pending
                self._viewer_probe_pending = False
                applied = False
                if data.get("ok") and isinstance(data.get("state"), dict):
                    connecting = self.state is None
                    incoming = data["state"]
                    required = {"project", "scene", "frame", "images", "cuts",
                                "active_cut_index", "active_category"}
                    if connecting and not required.issubset(incoming):
                        raise ValueError("初期Snapshotに必要な情報がありません")
                    applied = self._apply_snapshot(
                        incoming, allow_project_change=self._pending_action in {"load_project", "create_project"})
                    if applied:
                        if self._pending_action == "add_references" and data.get("reveal_reference_uid"):
                            self._reveal_reference(data["reveal_reference_uid"])
                        if connecting:
                            self._manager_page.setEnabled(True)
                        if connecting or was_probe:
                            # Give the live channel time to publish after the initial response.
                            self._last_live_state_at = self.last_response
                        if was_probe and self._pages.currentWidget() is self._viewer_page:
                            self._viewer_page.status.setText('同期経路：Snapshot補完（V-3.1）')
                        elif not was_probe:
                            self._set_status(data.get("message", "更新しました"))
                else:
                    message = data.get("message", "処理に失敗しました")
                    self._set_status(message, True)
                    if self._pending_action in {"remove_images", "add_references", "undo", "redo"}:
                        if isinstance(data.get("state"), dict):
                            self._apply_snapshot(data["state"])
                        if data.get("image_usage"):
                            self._warn_images_in_use(message, data["image_usage"])
                    if data.get("code") == "PROJECT_CHANGED":
                        self._clear_project_intents()
                        self._blocked_project_change = True
                        QTimer.singleShot(100, lambda: self.command("snapshot"))
                if is_sync_response:
                    self._sync_request_id = None
                    if not data.get('ok'):
                        self._queued_sync_enabled = None
                        self._viewer_page._sync_pending = None
                        if self.state is not None:
                            self._viewer_page.set_snapshot(self.state)
                    elif self._queued_sync_enabled is None:
                        # Only clear the optimistic state after Blender ACK.
                        self._viewer_page._sync_pending = None
                        self._viewer_page.set_snapshot(self.state)
                if is_overlay_response:
                    self._overlay_request_id = None
                    self._overlay_request_kind = None
                    if not data.get('ok'):
                        self._queued_overlay_enabled = None
                        self._queued_overlay_opacity = None
                    if overlay_kind == 'enabled' and self._queued_overlay_enabled is None:
                        self._viewer_page._overlay_pending = None
                    if overlay_kind == 'opacity' and self._queued_overlay_opacity is None:
                        self._viewer_page._opacity_pending = None
                    if self.state is not None:
                        self._viewer_page.set_snapshot(self.state)
                self._finish_new_project_step(applied)
                self._finish_history_step(applied)
            except (ValueError, OSError) as exc:
                if self.pending == getattr(self, '_overlay_request_id', None):
                    self._overlay_request_id = None
                    self._overlay_request_kind = None
                    self._queued_overlay_enabled = None
                    self._queued_overlay_opacity = None
                    self._viewer_page._overlay_pending = None
                    self._viewer_page._opacity_pending = None
                if self.pending == getattr(self, '_sync_request_id', None):
                    self._sync_request_id = None
                    self._queued_sync_enabled = None
                    self._viewer_page._sync_pending = None
                    if self.state is not None:
                        self._viewer_page.set_snapshot(self.state)
                self.pending = None
                self._viewer_probe_pending = False
                self._set_status(f"応答の読み取り失敗: {exc}", True)
                self._finish_new_project_step(False)
                self._finish_history_step(False)
        elif time.monotonic() - self.pending_since > 30:
            if self.pending == getattr(self, '_overlay_request_id', None):
                self._overlay_request_id = None
                self._overlay_request_kind = None
                self._queued_overlay_enabled = None
                self._queued_overlay_opacity = None
                self._viewer_page._overlay_pending = None
                self._viewer_page._opacity_pending = None
                if self.state is not None:
                    self._viewer_page.set_snapshot(self.state)
            if self.pending == getattr(self, '_sync_request_id', None):
                self._sync_request_id = None
                self._queued_sync_enabled = None
                self._viewer_page._sync_pending = None
                if self.state is not None:
                    self._viewer_page.set_snapshot(self.state)
            self.pending = None
            self._viewer_probe_pending = False
            self._set_status("Blenderから応答がありません。Blenderが起動中か確認してください。", True)
            self._finish_new_project_step(False)
            self._finish_history_step(False)

    # UI_V3_1_VIEWER_POLL_FALLBACK
    def _poll_viewer_snapshot_fallback(self):
        """Request a complete snapshot if the live channel cannot be used.

        Older bridges are probed while Viewer is visible. Schema 2 can
        recover with either page open.
        """
        if (self.demo or self.session_dir is None or self.pending
                or QApplication.activeModalWidget() is not None):
            return
        if (not self._live_needs_snapshot and
                (self._live_schema == LIVE_SCHEMA
                 or self._pages.currentWidget() is not self._viewer_page or self.state is None)):
            return
        now = time.monotonic()
        if now - self._last_live_state_at < 0.9:
            return
        if now - self._last_viewer_probe_at < 0.75:
            return
        self._last_viewer_probe_at = now
        ident = uuid4().hex
        request = {"id": ident, "action": "snapshot", "args": {}}
        try:
            write_json_atomic(self.session_dir / "requests" / (ident + ".json"), request)
        except (OSError, ValueError) as exc:
            self._set_status(f"同期確認の送信に失敗: {exc}", True)
            return
        self.pending = ident
        self.pending_since = now
        self._pending_action = "snapshot"
        self._viewer_probe_pending = True

    def _poll_live_state(self):
        """Apply live state without rebuilding Manager for Timeline or Scene changes."""
        if self.session_dir is None or self.pending:
            return
        if QApplication.activeModalWidget() is not None:
            return
        path = self.session_dir / 'state' / 'latest.json'
        file_version = None
        try:
            stat = path.stat()
            file_version = stat.st_mtime_ns, stat.st_size, stat.st_ino
            if (file_version == self._live_file_version and self.state is not None
                    and not self._blocked_project_change and not self._live_needs_snapshot):
                return
            result = read_json(path)
            if not isinstance(result, dict):
                raise ValueError("Invalid live message")
            schema, live = result.get('schema', 1), result['state']
            if not isinstance(live, dict):
                raise ValueError("Invalid live state")
            if schema == LIVE_SCHEMA:
                catalog = self.state
                if (catalog is None or any(live.get(key) != catalog.get(key)
                                           for key in CATALOG_ID_FIELDS)):
                    message = read_json(path.with_name('catalog.json'))
                    if message['schema'] != LIVE_SCHEMA:
                        raise ValueError("Invalid live catalog schema")
                    catalog = message['state']
                new_state = merge_live_state(live, catalog)
            elif schema == 1:
                if not {"project", "scene", "frame", "images", "cuts",
                        "active_category", "active_cut_index"}.issubset(live):
                    raise ValueError("Incomplete live state")
                new_state = live
            else:
                raise ValueError("Invalid live state schema")
        except FileNotFoundError:
            self._live_needs_snapshot = (self._live_needs_snapshot or self._live_schema is not None
                                         or file_version is not None)
            return
        except (OSError, ValueError, KeyError, TypeError):
            self._live_needs_snapshot = True
            return
        self._live_file_version = file_version
        self._live_schema = schema
        self._live_needs_snapshot = False
        self._last_live_state_at = time.monotonic()
        if (self.state is not None and not self._blocked_project_change
                and new_state.get('state_version') == self.state.get('state_version')
                and new_state.get('state_version') is not None
                and new_state.get('structure_version') == self.state.get('structure_version')
                and new_state.get('project_token') == self.state.get('project_token')):
            return
        if self._apply_snapshot(new_state):
            self._manager_page.setEnabled(True)
        else:
            return
        if self._pages.currentWidget() is self._viewer_page:
            self._viewer_page.status.setText('同期経路：ライブ通知（V-3.1）')

    def _current_cut(self):
        if not self.state:
            return None
        idx = self.state["active_cut_index"]
        cuts = self.state["cuts"]
        return cuts[idx] if 0 <= idx < len(cuts) else None

    def _current_refs(self):
        cut = self._current_cut()
        if cut is None:
            return []
        return cut["categories"].get(self.state["active_category"], [])

    def _render(self):
        s = self.state
        reset = self._manager_data_key is None or s.get("project_token") != self._rendered_project_token
        self.project_label.setText(f"{s['project']}  /  Scene: {s['scene']}  /  {s['frame']}f")
        cut_names = [(cut["uid"], cut["name"]) for cut in s["cuts"]]
        with QSignalBlocker(self.cut_combo):
            if reset or cut_names != self._rendered_cut_names:
                self.cut_combo.clear()
                self.cut_combo.addItems([name for _, name in cut_names])
                self._rendered_cut_names = cut_names
            self.cut_combo.setCurrentIndex(s["active_cut_index"] if cut_names else -1)
        for key, button in self.category_buttons.items():
            button.setChecked(key == s["active_category"])
        cut = self._current_cut()
        self.cut_name.setText(
            f"{cut['name']}  —  {CATEGORY_NAMES[s['active_category']]}  /  登録順" if cut else "カットを作成してください"
        )
        self._render_assets(s["images"], reset)
        self._render_references(cut, reset)
        if hasattr(self, "_viewer_page"):
            self._viewer_page.set_snapshot(s)
        self._rendered_project_token = s.get("project_token")
        self._manager_data_key = manager_data_key(s)
        self._manager_needs_render = False

    def _render_assets(self, images, reset=False):
        if not reset and images == self._rendered_images:
            return
        view = self.assets
        role = Qt.ItemDataRole.UserRole
        position = None if reset else _list_scroll_position(view)
        previous = {} if reset else {asset["uid"]: asset for asset in self._rendered_images}
        selected = set() if reset else {item.data(role) for item in view.selectedItems()}
        current = view.currentItem()
        current_uid = current.data(role) if current is not None and not reset else None
        wanted = {asset["uid"] for asset in images}
        with QSignalBlocker(view):
            if reset:
                view.clear()
            for row in range(view.count() - 1, -1, -1):
                if view.item(row).data(role) not in wanted:
                    view.takeItem(row)
            existing = {view.item(row).data(role): view.item(row) for row in range(view.count())}
            for row, asset in enumerate(images):
                uid = asset["uid"]
                item = existing.get(uid)
                if item is None:
                    item = QListWidgetItem()
                    item.setData(role, uid)
                    view.insertItem(row, item)
                    existing[uid] = item
                elif view.row(item) != row:
                    view.insertItem(row, view.takeItem(view.row(item)))
                before = previous.get(uid, {})
                if (before.get("path"), before.get("categories")) != (asset["path"], asset["categories"]):
                    item.setIcon(QIcon(_thumbnail(asset["path"], categories=asset["categories"])))
                    item.setToolTip(asset["path"] or "画像ファイルなし")
                if before.get("name") != asset["name"]:
                    item.setText(asset["name"])
            view.setCurrentItem(existing.get(current_uid), QItemSelectionModel.SelectionFlag.NoUpdate)
            for uid, item in existing.items():
                item.setSelected(uid in selected)
            _restore_list_scroll(view, position)
        self._rendered_images = images
        self._refresh_asset_selection()

    def _ref_scope(self, cut):
        return (self.state.get("project_token"), cut["uid"] if cut else None,
                self.state["active_category"])

    def _render_references(self, cut, reset):
        refs = self._current_refs()
        assets = {asset["uid"]: asset for asset in self.state["images"]}
        rows = [(ref, {key: assets.get(ref["image_id"], {}).get(key, default)
                       for key, default in (("path", ""), ("name", "画像が見つかりません"))})
                for ref in refs]
        scope = self._ref_scope(cut)
        new_scope = reset or scope != self._rendered_ref_scope
        if not new_scope and rows == self._rendered_refs:
            return

        view = self.ref_list
        previous = {} if new_scope else {
            ref["uid"]: (index, (ref, asset))
            for index, (ref, asset) in enumerate(self._rendered_refs)
        }
        uids = [ref["uid"] for ref in refs]
        wanted = set(uids)
        structure_changed = new_scope or list(previous) != uids
        position = None if new_scope else _list_scroll_position(view)
        selected_uid = self.selected_uid
        role = Qt.ItemDataRole.UserRole
        with QSignalBlocker(view):
            if new_scope:
                view.clear()
            for row in range(view.count() - 1, -1, -1):
                if view.item(row).data(role) not in wanted:
                    view.takeItem(row)
            existing = {view.item(row).data(role): view.item(row) for row in range(view.count())}
            for row, (ref, asset) in enumerate(rows):
                item = existing.get(ref["uid"])
                if item is None:
                    item = QListWidgetItem()
                    item.setData(role, ref["uid"])
                    item.setSizeHint(QSize(220, 112))
                    view.insertItem(row, item)
                elif view.row(item) != row:
                    view.insertItem(row, view.takeItem(view.row(item)))
                widget = view.itemWidget(item)
                if widget is None:
                    view.setItemWidget(item, RefRow(row + 1, ref, asset))
                elif previous.get(ref["uid"]) != (row, (ref, asset)):
                    widget.set_content(row + 1, ref, asset)

            if structure_changed:
                if selected_uid in wanted and not new_scope:
                    view.setCurrentRow(uids.index(selected_uid))
                else:
                    view.setCurrentRow(0 if rows and not previous else -1)
                _restore_list_scroll(view, position)
        self._rendered_ref_scope = scope
        self._rendered_refs = rows
        self._ref_changed(view.currentRow(), preserve_draft=not new_scope)

    def _reveal_reference(self, uid):
        if self._pages.currentWidget() is self._manager_page:
            for row in range(self.ref_list.count()):
                item = self.ref_list.item(row)
                if item.data(Qt.ItemDataRole.UserRole) == uid:
                    self.ref_list.scrollToItem(item)
                    return

    def _cut_changed(self, index):
        if index >= 0:
            self.selected_uid = None
            self.command("select_cut", index=index)

    def _ref_changed(self, row, preserve_draft=False):
        refs = self._current_refs()
        self.ref_index = row if 0 <= row < len(refs) else -1
        if self.ref_index < 0:
            self.selected_uid = None
            self._editor_reference = None
            self.duration.setValue(1)
            self.instruction.clear()
            return
        ref = refs[row]
        self.selected_uid = ref["uid"]
        identity = (self._ref_scope(self._current_cut()), self.selected_uid)
        saved = (ref["duration"], ref["instruction"])
        if preserve_draft and self._editor_reference and self._editor_reference[0] == identity:
            draft = (self.duration.value(), self.instruction.toPlainText())
            if draft != self._editor_reference[1] and draft != saved:
                return
        self._editor_reference = (identity, saved)
        with QSignalBlocker(self.duration):
            self.duration.setValue(ref["duration"])
        if self.instruction.toPlainText() != ref["instruction"]:
            self.instruction.setPlainText(ref["instruction"])

    def _selected_ref_args(self):
        refs = self._current_refs()
        if not 0 <= self.ref_index < len(refs):
            self._set_status("資料を選択してください", True)
            return None
        return {"index": self.ref_index, "uid": refs[self.ref_index]["uid"]}

    def _apply_ref(self):
        args = self._selected_ref_args()
        if args:
            update = self._editor_update_for_save()
            self.command("update_reference", **(update or dict(
                args, duration=self.duration.value(), instruction=self.instruction.toPlainText())))

    def _move_ref(self, direction):
        args = self._selected_ref_args()
        if args:
            self.command("move_reference", **args, direction=direction)

    def _reorder_ref(self, uid, insertion_index):
        """Convert the drop insertion slot into the final Blender collection index.

        The list is not locally modified: Blender is the single source of truth.
        Example: move index 1 into slot 4 -> final index 3.
        """
        refs = self._current_refs()
        src = next((i for i, ref in enumerate(refs) if ref["uid"] == uid), None)
        if src is None:
            self._set_status("移動する資料が見つかりません。更新してください", True)
            return
        if not (0 <= insertion_index <= len(refs)):
            self._set_status("移動先の位置が不正です", True)
            return
        dest = insertion_index - 1 if insertion_index > src else insertion_index
        if dest == src:  # dropped in the original position
            return
        if self.pending:
            self._set_status("前の操作を処理中です。完了後に移動してください", True)
            return
        # Preserve selection by UID when Blender's snapshot is rendered.
        self.selected_uid = uid
        self.command("reorder_reference", index=src, uid=uid, to_index=dest)

    def _delete_ref(self):
        args = self._selected_ref_args()
        if args and QMessageBox.question(self, "資料の削除", "選択資料を削除しますか？") == QMessageBox.StandardButton.Yes:
            self.command("remove_reference", **args)

    def _apply_asset_removals(self, previous, incoming):
        """Apply a pool-only deletion without rebuilding the draft or lists."""
        if manager_data_key(dict(incoming, images=previous["images"])) != self._manager_data_key:
            return False
        keep = {asset["uid"] for asset in incoming["images"]}
        if (len(incoming["images"]) >= len(previous["images"])
                or incoming["images"] != [asset for asset in previous["images"] if asset["uid"] in keep]):
            return False

        self._render_assets(incoming["images"])
        return True

    def _refresh_asset_selection(self):
        selected = len(self.assets.selectedItems())
        self.image_count.setText(f"{self.assets.count()}枚 / 選択 {selected}枚")
        self.remove_images_button.setEnabled(not self.demo and selected > 0)

    def _remove_selected_images(self):
        items = self.assets.selectedItems()
        if not items or self.demo or not self.state:
            return
        if self.pending:
            self._set_status("前の操作を処理中です。完了後に削除してください。", True)
            return
        if self._blocked_project_change:
            self._set_status("Projectが変わりました。画面を更新してください。", True)
            return
        token = self.state["project_token"]
        uids = [item.data(Qt.ItemDataRole.UserRole) for item in items]
        names = [item.text() for item in items]
        question = QMessageBox(self)
        question.setIcon(QMessageBox.Icon.Question)
        question.setWindowTitle("画像プールから削除")
        question.setTextFormat(Qt.TextFormat.PlainText)
        question.setText(f"選択した{len(names)}枚を画像プールから削除しますか？")
        question.setInformativeText("\n".join(names[:8]))
        if len(names) > 8:
            question.setDetailedText("\n".join(names))
        question.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        question.setDefaultButton(QMessageBox.StandardButton.No)
        answer = question.exec()
        question.deleteLater()
        if answer != QMessageBox.StandardButton.Yes:
            return
        if self.state["project_token"] == token:
            self.command("remove_images", uids=uids)
        else:
            self._set_status("Projectが変わりました。画像を選び直してください。", True)

    def _warn_images_in_use(self, message, usage):
        lines = [
            f"{entry['image_name']} / {entry['cut_name']} / "
            f"{CATEGORY_NAMES.get(entry['category'], entry['category'])} / {entry['count']}件"
            for entry in usage
        ]
        warning = QMessageBox(self)
        warning.setIcon(QMessageBox.Icon.Warning)
        warning.setWindowTitle("使用中の画像")
        warning.setTextFormat(Qt.TextFormat.PlainText)
        warning.setText(message)
        warning.setInformativeText("\n".join(lines[:8]))
        if len(lines) > 8:
            warning.setDetailedText("\n".join(lines))
        warning.exec()
        warning.deleteLater()

    def _reference_target(self):
        cut = self._current_cut()
        if not cut:
            return None
        return {"project_token": self.state.get("project_token"), "cut_uid": cut["uid"],
                "category": self.state["active_category"],
                "expected_refs": [ref["uid"] for ref in self._current_refs()]}

    def _add_selected_image(self):
        uids = [item.data(Qt.ItemDataRole.UserRole) for item in self.assets.ordered_selection()]
        if not uids:
            self._set_status("登録する画像を選択してください", True)
            return
        self._request_reference_batch(uids, self._reference_target())

    def _add_double_clicked_image(self, item):
        self._request_reference_batch([item.data(Qt.ItemDataRole.UserRole)], self._reference_target())

    def _add_dropped_images(self, payload, insertion_index):
        self._request_reference_batch(payload["uids"], payload.get("target"), insertion_index)

    def _request_reference_batch(self, uids, target, insertion_index=None):
        current = self._reference_target()
        if current is None:
            self._set_status("先にカットを作成してください", True)
            return
        if target != current:
            self._set_status("登録先のカット・資料順が変わりました。選び直してください。", True)
            return
        if self.pending:
            self._set_status("前の操作を処理中です。完了後に登録してください。", True)
            return
        self.command("add_references", uids=uids, cut_uid=target["cut_uid"],
                     category=target["category"], expected_refs=target["expected_refs"],
                     insertion_index=insertion_index)

    def _delete_cut(self):
        if self._current_cut() and QMessageBox.question(
            self, "カットの削除", "選択したカットと登録資料を削除しますか？"
        ) == QMessageBox.StandardButton.Yes:
            self.selected_uid = None
            self.command("remove_cut")

    def _import_dropped_files(self, paths):
        """Explorer file drop and file dialog share one Blender import route."""
        self._submit_import_paths(paths)

    def _submit_import_paths(self, paths):
        if not paths:
            return
        if len(paths) > 100:
            self._set_status("一度に追加できる画像は100枚までです。分けてドロップしてください。", True)
            return
        self.command("import_images", paths=list(paths))

    def _import_images(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "画像を追加", "", "Images (*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp *.exr)"
        )
        self._submit_import_paths(paths)

    def _editor_update_for_save(self):
        """Include edits still in the duration/instruction widgets with Save.

        Existing explicit '表示尺・指示文を保存' remains available.
        """
        refs = self._current_refs()
        if not 0 <= self.ref_index < len(refs):
            return None
        ref = refs[self.ref_index]
        duration = self.duration.value()
        instruction = self.instruction.toPlainText()
        editor = getattr(self, "_editor_reference", None)
        expected = editor[1] if editor else (ref["duration"], ref["instruction"])
        if (duration, instruction) == expected:
            return None
        return {
            "index": self.ref_index,
            "uid": ref["uid"],
            "expected_duration": expected[0],
            "expected_instruction": expected[1],
            "duration": duration,
            "instruction": instruction,
        }

    def _submit_project_save(self, path, **options):
        args = {"path": path, **options}
        update = self._editor_update_for_save()
        if update is not None:
            args["ref_update"] = update
        self.command("save_project", **args)

    def _save_project(self):
        """Save to current JSON, including the active reference editor's edits."""
        if not self.state:
            self._set_status("Blenderとの接続が完了していません", True)
            return
        path = self.state.get("project_filepath", "")
        if not path:
            self._save_project_as()
            return
        self._submit_project_save(path)

    def _save_project_as(self):
        """Save to a chosen filename, including pending reference editor edits."""
        if not self.state:
            self._set_status("Blenderとの接続が完了していません", True)
            return
        path = self._choose_project_save_path()
        if path:
            self._submit_project_save(path)

    def _choose_project_save_path(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "プロジェクトを名前を付けて保存", self.state.get("project_filepath", ""),
            "AnimRef JSON (*.json)", options=QFileDialog.Option.DontConfirmOverwrite,
        )
        if not path:
            return ""
        if not path.lower().endswith(".json"):
            path += ".json"
        if Path(path).exists() and QMessageBox.question(
            self, "上書き保存の確認", f"既存のJSONを上書きしますか？\n{path}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return ""
        return path

    def _confirm_new_project(self):
        dialog = QMessageBox(self)
        dialog.setWindowTitle("未保存の変更")
        dialog.setIcon(QMessageBox.Icon.Warning)
        dialog.setText("現在のプロジェクトに未保存の変更があります。")
        save = dialog.addButton("保存して新規作成", QMessageBox.ButtonRole.AcceptRole)
        discard = dialog.addButton("保存せず新規作成", QMessageBox.ButtonRole.DestructiveRole)
        dialog.addButton(QMessageBox.StandardButton.Cancel)
        dialog.setDefaultButton(QMessageBox.StandardButton.Cancel)
        dialog.exec()
        clicked = dialog.clickedButton()
        dialog.deleteLater()
        if clicked == save:
            return "save"
        if clicked == discard:
            return "discard"
        return "cancel"

    def _new_project(self):
        if self.demo or not self.state or self._blocked_project_change:
            self._set_status("Blenderとの接続と現在のProjectを確認してください。", True)
            return
        if self.pending or self._new_after_save is not None:
            self._set_status("前の操作を処理中です", True)
            return

        source = self.state
        name, accepted = QInputDialog.getText(
            self, "新規プロジェクト", f"プロジェクト名（{DEFAULT_PROJECT_FPS} fps）",
            QLineEdit.EchoMode.Normal, DEFAULT_PROJECT_NAME,
        )
        if not accepted:
            return
        try:
            name = validate_project_name(name)
        except ValueError as exc:
            self._set_status(str(exc), True)
            return

        path = ""
        if source.get("project_dirty") or self._editor_update_for_save() is not None:
            choice = self._confirm_new_project()
            if choice == "cancel":
                return
            if choice == "save":
                path = source.get("project_filepath") or self._choose_project_save_path()
                if not path:
                    return

        token = source.get("project_token")
        revision = source.get("project_revision")
        if (self.state.get("project_token") != token
                or self.state.get("project_revision") != revision or self.pending):
            self._set_status("Projectの状態が変わりました。画面を更新してやり直してください。", True)
            return

        self._set_project_edit_busy(True)
        if path:
            self._submit_project_save(path, expected_revision=revision)
            if self.pending:
                self._new_after_save = (token, name)
        else:
            self.command("create_project", name=name, expected_revision=revision)
        if not self.pending:
            self._set_project_edit_busy(False)

    def _set_project_edit_busy(self, busy):
        self._manager_page.setEnabled(not busy)
        self.viewer_nav.setEnabled(not busy)
        self.manager_nav.setEnabled(not busy)

    def _finish_new_project_step(self, applied):
        if self._pending_action == "save_project" and self._new_after_save is not None:
            token, name = self._new_after_save
            self._new_after_save = None
            if (applied and self.state.get("project_token") == token
                    and self.state.get("project_revision") and not self.state.get("project_dirty", True)):
                # Continue only from the validated Save acknowledgment.
                self.command("create_project", name=name,
                             expected_revision=self.state["project_revision"])
                if self.pending:
                    return
            self._set_project_edit_busy(False)
        elif self._pending_action == "create_project":
            self._set_project_edit_busy(False)

    def _load_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "プロジェクト読込", "", "AnimRef JSON (*.json)")
        if path and QMessageBox.question(
            self, "プロジェクト読込", "現在の .blend の共通Projectと未適用の編集を置き換えます。続けますか？"
        ) == QMessageBox.StandardButton.Yes:
            self.selected_uid = None
            self.command("load_project", path=path)


def demo_data():
    image_list = [
        {"uid": f"img{i}", "name": f"Frame{i:02d}.png", "path": "",
         "categories": (["STORYBOARD"] if i % 3 == 0 else ["LAYOUT"] if i % 3 == 1 else ["KEYFRAME"])}
        for i in range(1, 11)
    ]
    refs = [
        {"uid": f"ref{i}", "image_id": f"img{i}", "duration": 8,
         "instruction": f"作画指示 — {i}番目の資料", "start": 1+(i-1)*8, "end": i*8}
        for i in range(1, 5)
    ]
    return {
        "scene": "Scene", "frame": 1, "project": "Animation Reference",
        "project_filepath": "", "auto_sync": True,
        "active_category": "STORYBOARD", "active_cut_index": 0,
        "images": image_list, "cuts": [{"uid": "cut1", "name": "C001", "timeline_start": 1,
            "categories": {"STORYBOARD": refs, "LAYOUT": [], "KEYFRAME": []}}],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bridge-dir", help="Temporary file mailbox directory")
    parser.add_argument("--demo", action="store_true", help="Layout preview without Blender")
    args = parser.parse_args()
    if not args.demo and not args.bridge_dir:
        parser.error("Use --bridge-dir or --demo")
    app = QApplication(sys.argv[:1])
    app.setFont(QFont("Yu Gothic UI", 10))
    window = ManagerWindow(args.bridge_dir, demo=args.demo)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
