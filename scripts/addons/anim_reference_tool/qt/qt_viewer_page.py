"""AnimRef Viewer, Phase V-2: read-only reference browser with zoom/pan.

Only uses snapshot data supplied by ManagerWindow. It does not call bpy, edit
references, or communicate with Blender directly. Continuous Timeline updates
and camera overlay controls belong to later phases.
"""
from collections import OrderedDict
from pathlib import Path
from stat import S_ISREG
from time import monotonic

from PySide6.QtCore import Qt, QSize, Signal, QRectF, QSignalBlocker, QTimer
from PySide6.QtGui import QPixmap, QImageReader, QIcon, QColor, QBrush
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QFrame, QLabel,
    QPushButton, QListWidget, QListWidgetItem, QPlainTextEdit,
    QCheckBox, QSlider, QComboBox, QGraphicsView, QGraphicsScene, QGraphicsPixmapItem,
)

# UI_QT_VIEWER_DISPLAY_V2
CATEGORIES = (
    ("KEYFRAME", "原画", "keyframe"),
    ("LAYOUT", "レイアウト", "layout"),
    ("STORYBOARD", "絵コンテ", "storyboard"),
)
CATEGORY_COLORS = {
    "KEYFRAME": "#ff686c",
    "LAYOUT": "#4c95fa",
    "STORYBOARD": "#54a640",
}
PREVIEW_CACHE_BYTES = 16 * 1024 * 1024
PREVIEW_CACHE_ENTRIES = 8
PREVIEW_FILE_CHECK_INTERVAL = 0.5


def image_file_version(filename):
    try:
        stat = Path(filename).stat() if filename else None
    except OSError:
        return None
    if stat is None or not S_ISREG(stat.st_mode):
        return None
    return stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_ino


# UI_V3_TIMELINE_VIEWER_HOLD

def select_display_frame(state, previous_frame=None, previous_scope=None, force=False):
    """Return (display frame, context scope) without disturbing Blender's timeline.

    When auto sync is OFF, retain the last display context as long as Scene,
    Cut, and Category stay the same. The Viewer also pins ReferenceItem UID. Explicit refresh or switching those
    contexts selects the new Blender frame immediately.
    """
    if not state:
        return None, None
    cuts = state.get('cuts', [])
    index = state.get('active_cut_index', -1)
    cut = cuts[index] if isinstance(index, int) and 0 <= index < len(cuts) else None
    cut_id = cut.get('uid', cut.get('name')) if cut else None
    if "display_frame" in state:
        return state["display_frame"], (state.get("project_token"), cut_id, state.get("active_category"))
    scope = (state.get('scene_token', state.get('scene')), cut_id,
             state.get('active_category'))
    frame = state.get('frame', 0)
    if force or state.get('auto_sync', True) or previous_frame is None or scope != previous_scope:
        return frame, scope
    return previous_frame, scope


def next_zoom_scale(current, wheel_delta, minimum=0.01, maximum=32.0):
    """Calculate clamped image scale. Zero delta leaves the value untouched."""
    if wheel_delta == 0:
        return current
    candidate = current * (1.15 ** (wheel_delta / 120.0))
    return max(minimum, min(maximum, candidate))


def reference_list_signature(cut, category, refs, image_lookup):
    """Identify list changes so a refresh doesn't reset the user's scroll."""
    return (
        cut.get("uid", cut.get("name", "")) if cut else None,
        category,
        tuple(
            (
                ref.get("uid"), ref.get("image_id"), ref.get("start"),
                ref.get("end"), ref.get("duration"),
                image_lookup.get(ref.get("image_id"), {}).get("name", ""),
                image_lookup.get(ref.get("image_id"), {}).get("path", ""),
            )
            for ref in refs
        ),
    )


class ImageCanvas(QGraphicsView):
    """Non-destructive image viewer. Wheel to zoom, left-drag to pan."""
    zoomChanged = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._original = QPixmap()
        self._cache = OrderedDict()
        self._cache_bytes = 0
        self._fitted = True
        self._scene = QGraphicsScene(self)
        self._pixmap_item = QGraphicsPixmapItem()
        self._scene.addItem(self._pixmap_item)
        self._message = self._scene.addText("Blenderの現在フレームに対応する資料を表示")
        self._message.setDefaultTextColor(QColor("#aab5c8"))
        self.setScene(self._scene)
        self.setSceneRect(QRectF(-320, -200, 640, 400))
        self._center_message()
        self.setRenderHints(self.renderHints())
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setMinimumSize(300, 220)
        self.setBackgroundBrush(QBrush(QColor("#090a14")))
        self.setStyleSheet("border:1px solid #39364b; border-radius:6px;")

    def _center_message(self):
        rect = self._message.boundingRect()
        self._message.setPos(-rect.width() / 2, -rect.height() / 2)

    def _show_placeholder(self, text):
        self._message.setPlainText(text)
        self._message.setVisible(True)
        self._center_message()
        self.setSceneRect(QRectF(-320, -200, 640, 400))
        self.resetTransform()
        self.centerOn(0, 0)
        self.zoomChanged.emit(1.0)

    def clear_image_cache(self):
        self._cache.clear()
        self._cache_bytes = 0

    def _load_image(self, filename, version):
        previous = self._cache.pop(filename, None)
        if previous is not None:
            self._cache_bytes -= previous[2]
            if previous[0] == version:
                self._cache[filename] = previous
                self._cache_bytes += previous[2]
                return previous[1]
        if version is None:
            return QPixmap()
        image = QPixmap.fromImage(QImageReader(filename).read())
        size = image.width() * image.height() * ((image.depth() + 7) // 8)
        if not image.isNull() and size <= PREVIEW_CACHE_BYTES:
            while (self._cache_bytes + size > PREVIEW_CACHE_BYTES
                   or len(self._cache) >= PREVIEW_CACHE_ENTRIES):
                _, (_, _, evicted_size) = self._cache.popitem(last=False)
                self._cache_bytes -= evicted_size
            self._cache[filename] = (version, image, size)
            self._cache_bytes += size
        return image

    def show_file(self, filename, version):
        image = self._load_image(filename, version)
        self._original = image
        self._pixmap_item.setPixmap(image)
        if image.isNull():
            self._fitted = True
            self._show_placeholder("表示する画像がありません" if not filename else "画像を読み込めません")
            return
        self._message.setVisible(False)
        self.setSceneRect(self._pixmap_item.boundingRect())
        self.fit_image()

    def fit_image(self):
        """Show the entire image while keeping its original aspect ratio."""
        if self._original.isNull():
            return
        self.resetTransform()
        self.fitInView(self._pixmap_item, Qt.AspectRatioMode.KeepAspectRatio)
        self._fitted = True
        self.zoomChanged.emit(self.transform().m11())

    def actual_size(self):
        """One source pixel per scene unit (100% at normal display scaling)."""
        if self._original.isNull():
            return
        self.resetTransform()
        self.centerOn(self._pixmap_item)
        self._fitted = False
        self.zoomChanged.emit(1.0)

    def wheelEvent(self, event):
        if self._original.isNull():
            event.ignore()
            return
        delta = event.angleDelta().y()
        if not delta:
            delta = event.pixelDelta().y()
        if not delta:
            event.ignore()
            return
        current = self.transform().m11()
        target = next_zoom_scale(current, delta)
        if abs(target - current) > 1e-8:
            factor = target / current
            self.scale(factor, factor)
            self._fitted = False
            self.zoomChanged.emit(target)
        event.accept()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._fitted and not self._original.isNull():
            self.fit_image()


class ViewerPage(QWidget):
    """Viewer only; editing remains in the original Manager page."""
    categoryRequested = Signal(str)
    refreshRequested = Signal()
    syncRequested = Signal(bool)
    cutRequested = Signal(int)
    overlayRequested = Signal(bool)  # UI_V4_CAMERA_OVERLAY
    opacityRequested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._snapshot = None
        self._preview_path = None
        self._preview_version = None
        self._next_preview_check = 0.0
        self._catalog_images = None
        self._catalog_cuts = None
        self._list_context = None
        self._image_lookup = {}
        self._cut_names = []
        self._reference_rows = {}
        self._list_signature = None
        self._highlight_uid = None
        self._held_frame = None
        self._held_scope = None
        self._held_uid = None
        self._force_refresh = False
        self._sync_pending = None  # UI_V3_2_PENDING_SYNC_DISPLAY
        self._overlay_pending = None
        self._opacity_pending = None
        self._build()
        self.set_snapshot(None)

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 10)
        header = QHBoxLayout()
        name = QLabel("Reference Viewer")
        name.setObjectName("heading")
        header.addWidget(name)
        self.frame_label = QLabel("Blenderからの状態を取得中…")
        self.frame_label.setObjectName("muted")
        header.addWidget(self.frame_label, 1)
        refresh = QPushButton("現在フレームを更新")
        refresh.clicked.connect(self._manual_refresh)
        header.addWidget(refresh)
        layout.addLayout(header)

        split = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(split, 1)
        left = QFrame()
        right = QFrame()
        left.setObjectName("pane")
        right.setObjectName("pane")
        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([810, 440])
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 1)
        left_lay = QVBoxLayout(left)
        right_lay = QVBoxLayout(right)
        left_lay.setContentsMargins(12, 12, 12, 12)
        right_lay.setContentsMargins(10, 12, 10, 12)

        tools = QHBoxLayout()
        tools.addWidget(QLabel("メインリファレンス"))
        tools.addStretch(1)
        fit_button = QPushButton("全体表示")
        fit_button.setToolTip("画像全体を表示領域に収める")
        tools.addWidget(fit_button)
        actual_button = QPushButton("100%")
        actual_button.setToolTip("画像を元のピクセルサイズで表示する")
        tools.addWidget(actual_button)
        self.zoom_label = QLabel("—")
        self.zoom_label.setObjectName("muted")
        tools.addWidget(self.zoom_label)
        left_lay.addLayout(tools)

        self.preview = ImageCanvas()
        self.preview.zoomChanged.connect(self._zoom_changed)
        fit_button.clicked.connect(self.preview.fit_image)
        actual_button.clicked.connect(self.preview.actual_size)
        left_lay.addWidget(self.preview, 3)
        self.preview_info = QLabel("資料未選択")
        self.preview_info.setObjectName("muted")
        left_lay.addWidget(self.preview_info)
        help_label = QLabel("ホイール：拡大・縮小    画像上をドラッグ：移動")
        help_label.setObjectName("muted")
        left_lay.addWidget(help_label)

        lower = QHBoxLayout()
        settings = QFrame()
        settings.setObjectName("pane")
        setting_lay = QVBoxLayout(settings)
        setting_lay.addWidget(QLabel("表示・同期設定"))
        self.overlay_toggle = QCheckBox("カメラ重畳")
        self.overlay_toggle.setToolTip("Blenderのカメラビューに現在の資料を半透明表示")
        self.overlay_toggle.toggled.connect(self.overlayRequested.emit)
        setting_lay.addWidget(self.overlay_toggle)
        self.sync_toggle = QCheckBox("自動同期")
        self.sync_toggle.setToolTip("OFF: 現在の資料を固定。カテゴリ切替と手動更新は可能")
        self.sync_toggle.toggled.connect(self.syncRequested.emit)
        setting_lay.addWidget(self.sync_toggle)
        opacity_row = QHBoxLayout()
        opacity_row.addWidget(QLabel("重畳の不透明度"))
        self.opacity_value = QLabel("50%")
        opacity_row.addWidget(self.opacity_value)
        setting_lay.addLayout(opacity_row)
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(0, 100)
        self.opacity_slider.setValue(50)
        self._opacity_timer = QTimer(self)
        self._opacity_timer.setSingleShot(True)
        self._opacity_timer.setInterval(120)
        self._opacity_timer.timeout.connect(self._submit_opacity)
        self.opacity_slider.valueChanged.connect(self._opacity_changed)
        setting_lay.addWidget(self.opacity_slider)
        setting_lay.addStretch(1)
        lower.addWidget(settings, 1)

        note_card = QFrame()
        note_card.setObjectName("pane")
        note_lay = QVBoxLayout(note_card)
        note_lay.addWidget(QLabel("作画・演出指示"))
        self.instruction = QPlainTextEdit()
        self.instruction.setReadOnly(True)
        self.instruction.setPlaceholderText("表示中の資料に指示はありません")
        note_lay.addWidget(self.instruction)
        lower.addWidget(note_card, 1)
        left_lay.addLayout(lower, 2)

        # UI_V3_1_VIEWER_CUT_SELECTOR
        cut_bar = QHBoxLayout()
        cut_bar.addWidget(QLabel("カット"))
        self.cut_combo = QComboBox()
        self.cut_combo.setToolTip("Viewerから表示カットを選択（Managerと共通）")
        self.cut_combo.setMinimumWidth(125)
        self.cut_combo.currentIndexChanged.connect(self._cut_selected)
        cut_bar.addWidget(self.cut_combo, 1)
        right_lay.addLayout(cut_bar)
        right_lay.addWidget(QLabel("登録資料一覧"))
        catbar = QHBoxLayout()
        self.category_buttons = {}
        for key, title, object_name in CATEGORIES:
            button = QPushButton(title)
            button.setCheckable(True)
            button.setObjectName(object_name)
            button.clicked.connect(lambda checked=False, c=key: self.categoryRequested.emit(c))
            catbar.addWidget(button)
            self.category_buttons[key] = button
        right_lay.addLayout(catbar)
        self.references = QListWidget()
        self.references.setIconSize(QSize(94, 70))
        self.references.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.references.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        right_lay.addWidget(self.references, 1)
        notice = QLabel("閲覧専用。登録・編集は上部の画面切替から行います。")
        notice.setObjectName("muted")
        notice.setWordWrap(True)
        right_lay.addWidget(notice)
        self.status = QLabel("V-3：Blenderのフレーム変更に追従。自動同期OFFで表示を固定します。")
        self.status.setObjectName("status")
        layout.addWidget(self.status)

    def _opacity_changed(self, value):
        self.opacity_value.setText(f"{value}%")
        # Coalesce rapid slider movement into the latest requested value.
        self._opacity_timer.start()

    def _submit_opacity(self):
        self.opacityRequested.emit(self.opacity_slider.value())

    def _cut_selected(self, index):
        # Snapshot-driven model: Qt never edits Project state locally.
        if index >= 0:
            self.cutRequested.emit(index)

    def _manual_refresh(self):
        """Even if auto-sync is OFF, a user refresh adopts the current frame."""
        self._force_refresh = True
        self.refreshRequested.emit()

    def _zoom_changed(self, scale):
        self.zoom_label.setText(f"{scale*100:.0f}%")

    def _rebuild_list(self, refs, image_lookup):
        self.references.clear()
        for i, ref in enumerate(refs):
            info = image_lookup.get(ref["image_id"], {})
            entry = QListWidgetItem(
                f"{i+1:02d}  {info.get('name', '画像未取得')}\n"
                f"{ref['start']}–{ref['end']}f  ({ref['duration']}f)"
            )
            thumb_path = info.get("path", "")
            if thumb_path and Path(thumb_path).is_file():
                entry.setIcon(QIcon(thumb_path))
            entry.setSizeHint(QSize(170, 82))
            entry.setBackground(QBrush(QColor("#222432")))
            entry.setForeground(QBrush(QColor("#ccd1db")))
            self.references.addItem(entry)

    def _highlight_current(self, current_uid, category):
        if current_uid == self._highlight_uid:
            return
        active_color = CATEGORY_COLORS.get(category, "#4c95fa")
        for uid in (self._highlight_uid, current_uid):
            row = self._reference_rows.get(uid)
            if row is None:
                continue
            item = self.references.item(row)
            active = uid == current_uid
            item.setBackground(QBrush(QColor(active_color if active else "#222432")))
            item.setForeground(QBrush(QColor("#11131a" if active else "#ccd1db")))
            if active:
                self.references.scrollToItem(item)
        self._highlight_uid = current_uid

    def refresh_preview_file(self, *, path_changed=False, check_now=False):
        now = monotonic()
        if now < self._next_preview_check and not (path_changed or check_now):
            return
        self._next_preview_check = now + PREVIEW_FILE_CHECK_INTERVAL
        version = image_file_version(self._preview_path)
        retry = check_now and version is not None and self.preview._original.isNull()
        if path_changed or version != self._preview_version or retry:
            self._preview_version = version
            self.preview.show_file(self._preview_path, version)

    def set_snapshot(self, state):
        previous = self._snapshot or {}
        self._snapshot = state
        state_data = state or {}
        if state_data.get("project_token") != previous.get("project_token"):
            self.preview.clear_image_cache()
            self._preview_path = None
        images = state_data.get("images", ())
        cuts = state_data.get("cuts", ())
        catalog_changed = images is not self._catalog_images or cuts is not self._catalog_cuts
        if images is not self._catalog_images:
            self._catalog_images = images
            self._image_lookup = {asset["uid"]: asset for asset in images}
        selected_cut = state_data.get("active_cut_index", -1)
        if not isinstance(selected_cut, int) or not 0 <= selected_cut < len(cuts):
            selected_cut = -1
        if cuts is not self._catalog_cuts:
            self._catalog_cuts = cuts
            cut_names = [(cut.get("name", "Cut"), cut.get("uid")) for cut in cuts]
            if cut_names != self._cut_names:
                self._cut_names = cut_names
                with QSignalBlocker(self.cut_combo):
                    self.cut_combo.clear()
                    for name, uid in cut_names:
                        self.cut_combo.addItem(name, uid)
        if self.cut_combo.currentIndex() != selected_cut:
            with QSignalBlocker(self.cut_combo):
                self.cut_combo.setCurrentIndex(selected_cut)

        previous_scope = self._held_scope
        forced = self._force_refresh
        self._held_frame, self._held_scope = select_display_frame(
            state, self._held_frame, self._held_scope, forced
        )
        self._force_refresh = False
        cut = cuts[selected_cut] if selected_cut >= 0 else None
        cat = state_data.get("active_category")
        refs = cut.get("categories", {}).get(cat, ()) if cut else ()
        context = selected_cut, cat
        if catalog_changed or self._list_context != context:
            self._list_context = context
            signature = reference_list_signature(cut, cat, refs, self._image_lookup)
            if signature != self._list_signature:
                self._rebuild_list(refs, self._image_lookup)
                self._reference_rows = {ref["uid"]: row for row, ref in enumerate(refs)}
                self._list_signature = signature
                self._highlight_uid = None
        # Hold the reference UID, not just the old frame. Reordering or
        # duration edits must not silently switch the pinned image.
        locked = bool(state and not state.get('auto_sync', True)
                      and previous_scope == self._held_scope and not forced)
        if 'display_reference_uid' in state_data or locked:
            uid = state_data.get('display_reference_uid', self._held_uid)
            row = self._reference_rows.get(uid)
            current = refs[row] if row is not None else None
        else:
            current = next((ref for ref in refs if ref["start"] <= self._held_frame <= ref["end"]), None)
        current_uid = current.get("uid") if current else None
        self._held_uid = current_uid
        asset = self._image_lookup.get(current["image_id"]) if current else None
        if not state:
            self.frame_label.setText("Blenderへの接続待ち…")
        else:
            self.frame_label.setText(
                f"{state.get('project', '')} / {state.get('scene', '')}"
                f" / {cut['name'] if cut else 'カットなし'}"
                f" / Frame {state.get('frame', 0)}"
                + (f" / 固定表示 {self._held_frame}f" if not state.get('auto_sync', True) else "")
            )
        connected = state is not None
        for control in (self.cut_combo, self.sync_toggle, self.overlay_toggle, self.opacity_slider):
            control.setEnabled(connected)
        for key, button in self.category_buttons.items():
            button.setChecked(key == cat)
            button.setEnabled(connected)
        # A pending Qt command must not be undone by an older live snapshot.
        sync_value = (self._sync_pending if self._sync_pending is not None
                      else bool(state and state.get("auto_sync")))
        with QSignalBlocker(self.sync_toggle):
            self.sync_toggle.setChecked(sync_value)
        overlay_enabled = (self._overlay_pending if self._overlay_pending is not None
                           else bool(state and state.get("overlay_enabled", False)))
        with QSignalBlocker(self.overlay_toggle):
            self.overlay_toggle.setChecked(overlay_enabled)
        opacity_percent = (self._opacity_pending if self._opacity_pending is not None
                           else round(100 * float(state.get("overlay_opacity", 0.5) if state else 0.5)))
        # Don't overwrite a slider while the user is dragging it.
        if not self.opacity_slider.isSliderDown() and not self._opacity_timer.isActive():
            with QSignalBlocker(self.opacity_slider):
                self.opacity_slider.setValue(opacity_percent)
            self.opacity_value.setText(f"{opacity_percent}%")
        self._highlight_current(current_uid, cat)

        if current:
            note = current.get("instruction", "")
            if self.instruction.toPlainText() != note:
                self.instruction.setPlainText(note)
            self.preview_info.setText(
                f"{asset['name'] if asset else '画像データ未取得'}"
                f"  /  {current['start']}–{current['end']}f"
            )
        else:
            if self.instruction.toPlainText():
                self.instruction.clear()
            self.preview_info.setText("現在フレームに登録資料はありません" if connected else "")
        filename = asset.get("path", "") if asset else ""
        path_changed = filename != self._preview_path
        self._preview_path = filename
        self.refresh_preview_file(path_changed=path_changed, check_now=forced)
