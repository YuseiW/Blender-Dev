"""F-7.3 catalog validity, playback and request delivery with fake Blender RNA."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import patch

from test_f2_image_pool import Collection, load_bridge, make_cut


def exercise(root):
    bpy, _, bridge = load_bridge()
    from anim_reference_tool.ipc.manager_ipc import merge_live_state, read_json, write_json_atomic

    scene = NS(name="A", frame_current=1, as_pointer=lambda: 1)
    bpy.context = NS(window=NS(scene=scene))
    project = NS(project_name="F7.3", project_filepath="", active_image_index=0, fps=24,
                 active_cut_index=0, active_category="STORYBOARD", auto_sync=True,
                 overlay_enabled=False, overlay_opacity=.5,
                 cuts=Collection(make_cut), images=Collection(NS))
    bpy.data.texts = [NS(library=None, get=lambda _: True, animref_project=project)]
    asset = project.images.add()
    (root / "file.png").write_bytes(b"fixture")
    asset.uid, asset.name, asset.filepath = "image", "Image", str(root / "file.png")
    cut = project.cuts.add()
    cut.uid, cut.name = "cut", "Cut"
    for uid in ("first", "second"):
        row = cut.storyboard_items.add()
        row.uid, row.image_id, row.duration, row.instruction = uid, asset.uid, 3, uid

    def command(action, **args):
        response = bridge._process_request(dict(action=action, args=args,
                                                expect_project_token=bridge.project_token()))
        assert response["ok"], response
        return response["state"]

    latest = root / "state/latest.json"
    catalog = root / "state/catalog.json"

    def publish():
        bridge._publish_viewer_state(root)
        return merge_live_state(read_json(latest)["state"], read_json(catalog)["state"])

    bridge._session_dir, bridge._process = str(root), NS(poll=lambda: None)
    with (patch.object(bridge, "monotonic", return_value=100.0) as clock,
          patch.object(bridge, "project_revision", wraps=bridge.project_revision) as revision,
          patch.object(bridge, "write_json_atomic", wraps=write_json_atomic) as writes):
        first = publish()
        assert first == command("snapshot") and first["display_reference_uid"] == "first"
        assert writes.call_count == 2 and revision.call_count == 1
        assert "cuts" not in read_json(latest)["state"]
        writes.reset_mock()
        assert publish() == first and not writes.called

        for frame, expected in [(2, "first"), (3, "first"), (4, "second"), (6, "second"), (7, None)]:
            scene.frame_current = frame
            value = publish()
            assert value["frame"] == frame and value["display_reference_uid"] == expected
            assert value["structure_version"] == first["structure_version"]
        assert writes.call_count == 5 and revision.call_count == 1
        writes.reset_mock()
        for frame in (2, 3, 4, 5, 1, 4):
            scene.frame_current = frame
        bridge._pump()
        assert writes.call_count == 1
        assert read_json(latest)["state"]["display_reference_uid"] == "second"

        command("set_auto_sync", enabled=False)
        scene.frame_current = 1
        assert publish()["display_reference_uid"] == "second"
        second = NS(name="B", frame_current=2, as_pointer=lambda: 2)
        bpy.context.window.scene = second
        held = publish()
        assert held["display_reference_uid"] == "second"
        assert held["scene"] == "B" and held["project_token"] == first["project_token"]
        assert command("set_auto_sync", enabled=True)["display_reference_uid"] == "first"

        path = str(root / "test.json")
        saved = command("save_project", path=path)
        assert not saved["project_dirty"]
        assert publish() == saved
        old_catalog = read_json(catalog)["state"]
        # A direct RNA edit does not pass through the manager or change the frame.
        cut.storyboard_items[0].duration = 1
        clock.return_value += bridge.CATALOG_AUDIT_INTERVAL
        edited = publish()
        assert edited["project_dirty"] and edited["project_revision"] != saved["project_revision"]
        assert edited["display_reference_uid"] == "second"
        assert edited["cuts"][0]["categories"]["STORYBOARD"][1]["start"] == 2
        live = read_json(latest)["state"]
        for wrong in (old_catalog, dict(read_json(catalog)["state"], project_token="old")):
            try:
                merge_live_state(live, wrong)
            except ValueError:
                pass
            else:
                raise AssertionError("unmatched catalog accepted")

        # Multiple edits queued before the same pump are all acknowledged.
        requests = (
            dict(action="reorder_reference", args=dict(index=1, uid="second", to_index=0)),
            dict(action="update_reference", args=dict(index=0, uid="second", duration=4, instruction="edited")),
        )
        for index, request in enumerate(requests):
            ident = str(index)
            write_json_atomic(root / "requests" / f"{ident}.json",
                              dict(request, id=ident, expect_project_token=first["project_token"]))
        bridge._pump()
        assert not list((root / "requests").glob("*.json"))
        assert all(read_json(root / "responses" / f"{n}.json")["ok"] for n in (0, 1))
        assert publish()["cuts"][0]["categories"]["STORYBOARD"][0]["instruction"] == "edited"
        history_version = command("snapshot")["history"]["version"]
        bridge._after_native_history(None)
        native = publish()
        assert native["history"]["version"] > history_version and native["history"]["undo"] is None
        assert native["structure_version"] > edited["structure_version"]

        loaded = command("load_project", path=path)
        assert loaded["project_token"] != first["project_token"] and not loaded["project_dirty"]
        assert publish() == loaded and loaded["cuts"] == saved["cuts"]
        stale = bridge._process_request(dict(action="select_cut", args=dict(index=0),
                                             expect_project_token=first["project_token"]))
        assert not stale["ok"] and stale["code"] == "PROJECT_CHANGED"


with TemporaryDirectory(prefix="animref_f7_3_ipc_") as directory:
    exercise(Path(directory))
print("PASS F-7.3 IPC: compact playback, idle, Scene hold, revision audit, request delivery and token guards")
