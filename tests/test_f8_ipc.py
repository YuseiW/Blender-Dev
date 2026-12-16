"""Fault injection against Blender's real IPC pump with fake RNA."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import patch

from test_f2_image_pool import Collection, load_bridge, make_cut


def exercise(root):
    bpy, _, bridge = load_bridge()
    from anim_reference_tool.ipc.manager_ipc import read_json, write_json_atomic

    scene = NS(name="A", frame_current=1, as_pointer=lambda: 1)
    bpy.context = NS(window=NS(scene=scene))
    project = NS(project_name="F8", project_filepath="", active_image_index=0, fps=24,
                 active_cut_index=0, active_category="STORYBOARD", auto_sync=True,
                 overlay_enabled=False, overlay_opacity=.5,
                 cuts=Collection(make_cut), images=Collection(NS))
    bpy.data.texts = [NS(library=None, get=lambda _: True, animref_project=project)]
    bridge._process, bridge._session_dir = NS(poll=lambda: None), str(root)

    def enqueue(ident, action, token=None, **args):
        path = root / "requests" / f"{ident}.json"
        write_json_atomic(path, dict(id=ident, action=action, args=args,
                                    expect_project_token=token or bridge.project_token()))
        return path

    first = enqueue("01", "add_cut")
    second = enqueue("02", "add_cut")
    failed_writes = 0

    def unreliable_write(path, payload):
        nonlocal failed_writes
        if path.name == first.name and failed_writes < 2:
            failed_writes += 1
            raise PermissionError("temporarily locked response path")
        write_json_atomic(path, payload)

    with patch.object(bridge, "write_json_atomic", side_effect=unreliable_write):
        for _ in range(2):
            assert bridge._pump() > 0
            assert first.exists() and second.exists()
            assert len(project.cuts) == 1
        assert bridge._pump() > 0
    assert len(project.cuts) == 2 and not first.exists() and not second.exists()
    assert len(read_json(root / "responses/01.json")["state"]["cuts"]) == 1
    assert len(read_json(root / "responses/02.json")["state"]["cuts"]) == 2

    def blocked_unlink(path, *args, **kwargs):
        if path == third:
            raise PermissionError("temporarily locked request path")
        return original_unlink(path, *args, **kwargs)

    third = enqueue("03", "add_cut")
    original_unlink = Path.unlink
    with patch.object(Path, "unlink", blocked_unlink):
        assert bridge._pump() > 0 and third.exists()
    (root / "responses/03.json").unlink()  # Qt consumed the ACK before cleanup was retried.
    assert bridge._pump() > 0
    assert not third.exists() and len(project.cuts) == 3
    assert not (root / "responses/03.json").exists()

    enqueue("stale", "remove_cut", token="old token")
    enqueue("oversize", "snapshot")
    (root / "requests/malformed.json").write_text("{", encoding="utf-8")
    write_json_atomic(root / "requests/wrong-id.json", {"id": "other"})

    def oversized_write(path, payload):
        if path.name == "oversize.json" and payload.get("ok"):
            raise ValueError("JSON message exceeds size limit")
        write_json_atomic(path, payload)

    with patch.object(bridge, "write_json_atomic", side_effect=oversized_write):
        assert bridge._pump() > 0
    assert not list((root / "requests").glob("*.json"))
    assert len(project.cuts) == 3
    for ident in ("stale", "oversize", "malformed", "wrong-id"):
        assert not read_json(root / "responses" / f"{ident}.json")["ok"]

    enqueue("recovered", "snapshot")
    assert bridge._pump() > 0 and read_json(root / "responses/recovered.json")["ok"]

    locked = enqueue("read-lock", "add_cut")
    with patch.object(bridge, "read_json", side_effect=PermissionError("temporarily unreadable request")):
        assert bridge._pump() > 0 and locked.exists() and len(project.cuts) == 3
    assert bridge._pump() > 0 and not locked.exists() and len(project.cuts) == 4


if __name__ == "__main__":
    with TemporaryDirectory(prefix="animref_f8_ipc_") as directory:
        exercise(Path(directory))
    print("PASS F8 IPC: reply retry, exact-once edits, malformed requests, oversize and recovery")
