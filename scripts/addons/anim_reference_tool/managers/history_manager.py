"""AnimRef's metadata-only edit history. Called on Blender's main thread."""
from contextlib import contextmanager
from dataclasses import dataclass

from ..core.project_context import project_token
from ..storage.project_io import capture_materials, restore_materials

HISTORY_LIMIT = 50


@dataclass(frozen=True)
class Edit:
    name: str
    before: dict
    after: dict


def _project_owner(project):
    owner = getattr(project, "id_data", None)
    return owner.session_uid if owner is not None else id(project)


class ProjectHistory:
    def __init__(self):
        self._token = None
        self._owner = None
        self._undo = []
        self._redo = []
        self._current = None
        self._version = 0
        self._notice = ""

    def clear(self, notice=""):
        self._undo.clear()
        self._redo.clear()
        self._current = None
        self._version += 1
        self._notice = notice

    def invalidate_external(self, notice):
        if self._current is not None:
            self.clear(notice)

    def _reconcile(self, project, materials=None):
        token, owner = project_token(), _project_owner(project)
        if token != self._token:
            self.clear()
        elif self._current is not None:
            if (owner != self._owner
                    or self._current != (materials if materials is not None else capture_materials(project))):
                self.clear("AnimRefの外でProjectが変更されたため、編集履歴を初期化しました。")
        self._token, self._owner = token, owner

    @property
    def version(self):
        return self._version

    def state(self, project, materials=None):
        self._reconcile(project, materials)
        return {
            "version": self._version,
            "undo": self._undo[-1].name if self._undo else None,
            "redo": self._redo[-1].name if self._redo else None,
            "notice": self._notice,
        }

    def begin(self, project):
        before = capture_materials(project)
        self._reconcile(project, before)
        return self._current if self._current is not None else before

    def commit(self, project, name, before):
        after = capture_materials(project)
        if after == before:
            return
        self._undo.append(Edit(name, before, after))
        if len(self._undo) > HISTORY_LIMIT:
            del self._undo[0]
        self._redo.clear()
        self._current = after
        self._version += 1
        self._notice = ""

    @contextmanager
    def record(self, project, name):
        """Capture one successful edit from a direct Blender Operator."""
        before = self.begin(project)
        yield
        self.commit(project, name, before)

    def step(self, project, direction, expected_version):
        self._reconcile(project)
        if type(expected_version) is not int or self._version != expected_version:
            raise ValueError(self._notice or "編集履歴が変わりました。画面を更新してやり直してください。")
        source, destination = (self._undo, self._redo) if direction == "undo" else (self._redo, self._undo)
        if not source:
            raise ValueError("対象の編集履歴がありません。")
        edit = source[-1]
        target = edit.before if direction == "undo" else edit.after
        restored = restore_materials(project, target)
        self._owner = _project_owner(restored)
        self._current = target
        destination.append(source.pop())
        self._version += 1
        return restored, edit.name


history = ProjectHistory()
