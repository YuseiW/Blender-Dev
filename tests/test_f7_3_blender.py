"""F-7.3 Blender background checks for real camera background and Image users."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/addons"))
import anim_reference_tool as addon
from anim_reference_tool.core.project_context import get_active_project, project_token
from anim_reference_tool.managers import camera_overlay_manager as overlay
from anim_reference_tool.operators import manager_external as bridge


def exercise(root):
    scene = bpy.context.scene
    object_camera = scene.camera
    camera = object_camera.data
    user = bpy.data.images.new("User background", width=4, height=4)
    user_slot = camera.background_images.new()
    user_slot.image, user_slot.alpha = user, .8
    camera.show_background_images = False
    paths = []
    for index in range(3):
        image = bpy.data.images.new(f"F7.3 fixture {index}", width=4 + index, height=4)
        path = root / f"{index}.png"
        image.filepath_raw = str(path)
        image.file_format = "PNG"
        image.save()
        paths.append(path)

    project = get_active_project()
    project.auto_sync = True
    for index, path in enumerate(paths[:2]):
        asset = project.images.add()
        asset.name, asset.uid, asset.filepath = path.name, str(index), str(path)
    cut = project.cuts.add()
    cut.name = cut.uid = "Cut"
    for index, asset in enumerate(("0", "0", "1")):
        ref = cut.storyboard_items.add()
        ref.uid, ref.image_id, ref.duration = f"ref-{index}", asset, 4

    def send(action, **args):
        response = bridge._process_request(dict(action=action, args=args, expect_project_token=project_token()))
        assert response["ok"], response
        return response["state"]

    def owned():
        return [image for image in bpy.data.images if image.get(overlay.OWNER_KEY)]

    scene.frame_set(1)
    send("set_overlay_enabled", enabled=True)
    first = owned()[0].session_uid
    slot = camera.background_images[1].as_pointer()
    for frame in (2, 4, 5, 8):
        scene.frame_set(frame)
        snapshot = send("snapshot")
        assert snapshot["display_reference_uid"] == ("ref-0" if frame <= 4 else "ref-1")
        assert [image.session_uid for image in owned()] == [first]
        assert camera.background_images[1].as_pointer() == slot
    send("set_overlay_opacity", percent=35)
    assert [image.session_uid for image in owned()] == [first]
    assert abs(camera.background_images[1].alpha - .35) < .0001

    edited = send("update_reference", index=0, uid="ref-0", duration=5, instruction="edit")
    undone = send("undo", history_version=edited["history"]["version"])
    redone = send("redo", history_version=undone["history"]["version"])
    assert edited["structure_version"] < undone["structure_version"] < redone["structure_version"]
    assert edited["project_revision"] == redone["project_revision"] != undone["project_revision"]
    send("undo", history_version=redone["history"]["version"])
    project = get_active_project()  # Undo / Redo can replace the RNA owner.

    paths[2].replace(paths[0])
    overlay.sync_overlay(project, scene)
    assert len(owned()) == 1 and owned()[0].session_uid != first
    assert Path(owned()[0].filepath) == paths[0]
    for _ in range(100):
        for frame, expected in ((9, paths[1]), (1, paths[0]), (13, None)):
            scene.frame_set(frame)
            assert len(owned()) == bool(expected)
            assert len(camera.background_images) == 1 + bool(expected)
            if expected:
                assert Path(owned()[0].filepath) == expected
    scene.frame_set(1)
    scene.camera = None
    assert overlay.sync_overlay(project, scene) == "NO_CAMERA" and not owned()
    scene.camera = object_camera
    assert overlay.sync_overlay(project, scene) == "OK"
    bridge._session_dir = str(root / "session")
    bridge._publish_viewer_state(bridge._session_dir)
    assert (root / "session/state/latest.json").exists()
    bridge._cleanup()
    assert not project.overlay_enabled and not owned() and not (root / "session").exists()
    assert not camera.show_background_images and len(camera.background_images) == 1
    assert user_slot.image == user and user.users == 1 and abs(user_slot.alpha - .8) < .0001
    assert all(path.is_file() for path in paths[:2])


addon.register()
try:
    with TemporaryDirectory(prefix="animref_f7_3_blender_") as directory:
        exercise(Path(directory))
finally:
    addon.unregister()
print("PASS F-7.3 Blender: reuse, alpha, file replacement, 300 frame changes, no camera and cleanup")
