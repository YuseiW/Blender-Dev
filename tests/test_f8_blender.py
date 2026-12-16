"""F-8 production, Scene, batch, overlay and file tests in Blender background."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
from shutil import copyfile
import statistics
from stat import S_IREAD, S_IWRITE
import sys
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
from unittest.mock import patch

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/addons"))
import anim_reference_tool as addon
from anim_reference_tool.core import project_context as context
from anim_reference_tool.ipc.manager_ipc import read_json, write_json_atomic
from anim_reference_tool.managers import camera_overlay_manager as overlay
from anim_reference_tool.managers.history_manager import HISTORY_LIMIT, history
from anim_reference_tool.operators import manager_external as bridge
from anim_reference_tool.storage import project_io

from benchmark_f7_3 import fixture

CATEGORIES = ("STORYBOARD", "LAYOUT", "KEYFRAME")


def send(action, **args):
    return bridge._process_request(dict(action=action, args=args, expect_project_token=context.project_token()))


def act(action, **args):
    response = send(action, **args)
    assert response["ok"], response
    return response["state"]


def new_project(name):
    return act("create_project", name=name, expected_revision=act("snapshot")["project_revision"])


def step(direction):
    return act(direction, history_version=history.version)


def add_batch(image_ids, index=0, category="STORYBOARD", slot=None):
    act("select_cut", index=index)
    cut = act("select_category", category=category)["cuts"][index]
    old = [row["uid"] for row in cut["categories"][category]]
    return act("add_references", uids=image_ids, cut_uid=cut["uid"], category=category,
               expected_refs=old, insertion_index=slot)


def add_camera(scene, name, user_image):
    data = bpy.data.cameras.new(name)
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    data.background_images.new().image = user_image
    data.background_images[0].alpha = .81
    scene.camera = obj
    return obj


def owned_images():
    return [image for image in bpy.data.images if image.get(overlay.OWNER_KEY)]


def materials():
    return project_io.capture_materials(context.get_active_project())


def png(path):
    image = bpy.data.images.new(path.stem, 8, 8)
    image.filepath_raw = str(path)
    image.file_format = "PNG"
    image.save()
    bpy.data.images.remove(image)


def workflows(root):
    window = bpy.context.window
    first = window.scene
    first.name = "F8 First Scene"
    user_image = bpy.data.images.new("F8 User Background", 4, 4)
    old_camera = add_camera(first, "F8 First Camera", user_image)
    sources = root / "元画像 100 枚"
    sources.mkdir()
    paths = [sources / f"資料 {n:03d}.png" for n in range(100)]
    png(paths[0])
    for path in paths[1:]:
        copyfile(paths[0], path)

    initial = new_project("制作 Project A")
    imported = act("import_images", paths=[str(path) for path in paths])
    ids = [asset["uid"] for asset in imported["images"]]
    assert len(set(ids)) == 100 and not initial["images"]
    for _ in range(3):
        act("add_cut")
    for index in range(3):
        for cat_index, category in enumerate(CATEGORIES):
            start = index * 12 + cat_index * 4
            batch = add_batch(ids[start:start + 4], index, category, slot=0)
            assert len(batch["cuts"][index]["categories"][category]) == 4
    row = act("select_cut", index=0)["cuts"][0]["categories"]["STORYBOARD"][0]
    act("select_category", category="STORYBOARD")
    act("update_reference", index=0, uid=row["uid"], duration=6, instruction="制作メモ あ")
    act("reorder_reference", index=0, uid=row["uid"], to_index=1)
    original_path = root / "制作 A.json"
    saved = act("save_project", path=str(original_path))
    assert not saved["project_dirty"] and saved["project_filepath"] == str(original_path)
    act("set_auto_sync", enabled=True)
    for frame in (3, 2, 4, 2):
        first.frame_set(frame)
    assert act("snapshot")["display_reference_uid"] == row["uid"]
    act("set_overlay_enabled", enabled=True)
    act("set_overlay_opacity", percent=39)
    assert Path(owned_images()[0].filepath) == paths[0]
    act("set_auto_sync", enabled=False)
    first.frame_set(9)
    assert act("snapshot")["display_reference_uid"] == row["uid"]
    assert len(old_camera.data.background_images) == 2

    version = history.version
    second = bpy.data.scenes.new("F8 Second Scene")
    camera = add_camera(second, "F8 Second Camera", user_image)
    alternate = add_camera(second, "F8 Alternate Camera", user_image)
    second.camera = camera
    window.scene = second
    assert act("snapshot")["display_reference_uid"] == row["uid"] and history.version == version
    overlay.sync_overlay(context.get_active_project(), second)
    assert len(old_camera.data.background_images) == 1 and len(camera.data.background_images) == 2
    second.camera = alternate
    overlay.sync_overlay(context.get_active_project(), second)
    assert len(camera.data.background_images) == 1 and len(alternate.data.background_images) == 2
    assert abs(alternate.data.background_images[1].alpha - .39) < 1e-6
    assert all(obj.data.background_images[0].image == user_image for obj in (old_camera, camera, alternate))

    before = materials()
    act("update_reference", index=1, uid=row["uid"], duration=7, instruction="Scene 2 から編集")
    add_batch(ids[36:39], index=1, category="LAYOUT", slot=2)
    edited = materials()
    window.scene = first
    step("undo")
    assert materials() != edited
    step("undo")
    assert materials() == before
    step("redo")
    step("redo")
    assert materials() == edited
    act("select_cut", index=0)
    act("select_category", category="STORYBOARD")
    re_saved = act("save_project", path=str(original_path))
    assert not re_saved["project_dirty"] and act("load_project", path=str(original_path))["cuts"] == re_saved["cuts"]
    assert materials() == edited
    assert act("snapshot")["images"] == re_saved["images"]
    print("PASS F8 A: 100 images, 3 cuts, all categories, edits, order, Timeline/overlay and JSON")

    window.scene = second
    bpy.data.scenes.remove(first)
    blend_path = root / "制作 B.blend"
    assert bpy.ops.wm.save_as_mainfile(filepath=str(blend_path)) == {"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=str(blend_path)) == {"FINISHED"}
    assert bpy.data.scenes.get("F8 First Scene") is None and materials() == edited
    assert not act("snapshot")["history"]["undo"]
    print("PASS F8 B/E: Scene history, deleted first Scene, blend reload, fixed display, camera ownership")

    # Verify undo granularity across import, registration, reorder and deletion.
    base = new_project("一括操作")
    ids = [asset["uid"] for asset in act("import_images", paths=[str(path) for path in paths[:9]])["images"]]
    act("add_cut")
    registered = add_batch(ids[:4])
    refs = registered["cuts"][0]["categories"]["STORYBOARD"]
    act("reorder_reference", index=3, uid=refs[3]["uid"], to_index=0)
    before = materials()
    blocked = send("remove_images", uids=[ids[0], ids[-1]])
    assert not blocked["ok"] and blocked["image_usage"] and materials() == before
    act("remove_images", uids=ids[-2:])
    assert step("undo")["images"] == registered["images"]  # two deletions in one edit
    assert step("undo")["cuts"] == registered["cuts"]
    assert not step("undo")["cuts"][0]["categories"]["STORYBOARD"]
    assert not step("undo")["cuts"]
    assert step("undo")["images"] == base["images"]  # all nine imported in one edit
    for _ in range(5):
        step("redo")
    assert len(act("snapshot")["images"]) == 7
    step("undo")
    act("update_reference", index=0, uid=refs[3]["uid"], duration=8, instruction="Redo 破棄")
    assert act("snapshot")["history"]["redo"] is None
    act("save_project", path=str(root / "一括保存.json"))
    original_pixels = paths[0].read_bytes()
    assert all(path.read_bytes() == original_pixels for path in paths)
    print("PASS F8 D: batch history, protected mixed deletion, Undo/Redo branches and source files")
    return paths


def file_faults(root, good):
    new_project("ファイル異常系")
    shifted = root / "移動前.png"
    copyfile(good, shifted)
    corrupt = root / "破損.png"
    corrupt.write_bytes(b"broken png")
    unsupported = root / "非対応.txt"
    copyfile(good, unsupported)
    rejected = send("import_images", paths=[str(corrupt), str(unsupported), str(root / "absent.png")])
    assert not rejected["ok"] and not rejected["state"]["images"]
    assert not any(image.filepath == str(corrupt) for image in bpy.data.images)
    assert bpy.ops.animref.import_images(directory=str(root), files=[{"name": corrupt.name}]) == {"CANCELLED"}
    user_copy = bpy.data.images.load(str(corrupt))
    user_copy.use_fake_user = True
    user_uid = user_copy.session_uid
    assert not send("import_images", paths=[str(corrupt)])["ok"]
    assert any(image.session_uid == user_uid and image.use_fake_user for image in bpy.data.images)
    imported = act("import_images", paths=[str(shifted), str(shifted), str(unsupported)])
    assert len(imported["images"]) == 1
    act("add_cut")
    add_batch([imported["images"][0]["uid"]])
    saved_path = root / "既存 保存.json"
    old = act("save_project", path=str(saved_path))
    old_data = saved_path.read_bytes()
    old_materials = materials()

    request_dir = root / "save-ipc"
    bridge._session_dir = str(request_dir)
    bridge._process = type("Running", (), {"poll": lambda self: None})()
    row = old["cuts"][0]["categories"]["STORYBOARD"][0]
    req = dict(id="save", action="save_project", expect_project_token=old["project_token"],
               args=dict(path=str(saved_path), ref_update=dict(
                   index=0, uid=row["uid"], duration=4, instruction="draft",
                   expected_duration=1, expected_instruction="")))
    write_json_atomic(request_dir / "requests/save.json", req)
    original_replace = os.replace

    def denied(source, destination):
        if Path(destination) == saved_path:
            raise PermissionError("simulated no write permission")
        return original_replace(source, destination)

    if os.name == "nt":
        saved_path.chmod(S_IREAD)
        try:
            bridge._pump()
        finally:
            saved_path.chmod(S_IREAD | S_IWRITE)
    else:
        with patch.object(project_io.os, "replace", side_effect=denied):
            bridge._pump()
    assert not read_json(request_dir / "responses/save.json")["ok"]
    assert materials() == old_materials and saved_path.read_bytes() == old_data
    assert not list(root.glob("*.tmp"))
    bridge._cleanup()

    malformed = root / "悪い.json"
    malformed.write_text('{"format":', encoding="utf-8")
    try:
        act("load_project", path=str(malformed))
    except json.JSONDecodeError:
        pass
    else:
        raise AssertionError("invalid JSON was accepted")
    assert materials() == old_materials

    moved = shifted.with_name("移動後.png")
    shifted.rename(moved)
    loaded = act("load_project", path=str(saved_path))
    assert loaded["images"][0]["uid"] == imported["images"][0]["uid"]
    scene = bpy.context.window.scene
    scene.frame_set(1)
    act("refresh_viewer")
    act("set_overlay_enabled", enabled=True)
    assert not owned_images()
    corrupt.replace(shifted)
    assert overlay.sync_overlay(context.get_active_project(), scene) == "LOAD_ERROR"
    assert overlay.sync_overlay(context.get_active_project(), scene) == "LOAD_ERROR" and not owned_images()
    shifted.unlink()
    moved.replace(shifted)
    assert overlay.sync_overlay(context.get_active_project(), scene) == "OK" and len(owned_images()) == 1
    assert act("snapshot")["images"] == loaded["images"]
    new_project("空の Project")
    empty_path = root / "空 Project.json"
    act("save_project", path=str(empty_path))
    empty = act("load_project", path=str(empty_path))
    assert not empty["images"] and not empty["cuts"] and not empty["project_dirty"]
    print("PASS F8 FILE: corrupt, duplicate, unsupported, missing/moved/restored, invalid JSON, save rollback, Japanese paths and empty JSON")


def cross_volume(root, good):
    # Two real volumes when available. The path fallback is also covered via
    # Windows' path library on machines with one volume.
    volumes = [Path(f"{letter}:/") for letter in "DEFG" if Path(f"{letter}:/").is_dir()
               and f"{letter}:" != root.drive.upper()]
    with ExitStack() as stack:
        for volume in volumes:
            try:
                other = Path(stack.enter_context(TemporaryDirectory(prefix="animref_f8_", dir=volume)))
            except OSError:
                continue
            source = other / "別ドライブ 資料.png"
            copyfile(good, source)
            new_project("別ドライブ")
            imported = act("import_images", paths=[str(source)])
            path = root / "別ドライブ.json"
            act("save_project", path=str(path))
            assert Path(json.loads(path.read_text(encoding="utf-8"))["images"][0]["filepath"]) == source
            assert act("load_project", path=str(path))["images"] == imported["images"]
            print(f"PASS F8 DRIVE: {root.drive} JSON and {other.drive} image")
            return
    from ntpath import relpath
    with patch.object(project_io.os.path, "relpath", side_effect=relpath):
        data = project_io.image_to_dict(type("Asset", (), dict(uid="1", name="Image", filepath=r"D:\image.png"))(),
                                        r"C:\Project")
    assert data["filepath"].startswith("D:")
    print("BLOCKED F8 DRIVE real-volume round trip: no second writable test volume; path fallback checked")


def endurance(root, paths, paced=False):
    new_project("大規模 Project")
    project = context.get_active_project()
    assets, cuts = fixture((500, 1000, 50), [paths[0], paths[1]])
    for info in assets:
        asset = project.images.add()
        asset.uid, asset.name, asset.filepath = info["uid"], info["name"], info["path"]
    for info in cuts:
        cut = project.cuts.add()
        cut.uid, cut.name = info["uid"], info["name"]
        for row in info["categories"]["STORYBOARD"]:
            project_io.load_reference(cut.storyboard_items, row)
    for i in range(HISTORY_LIMIT + 3):
        with history.record(project, "大規模のカット編集"):
            project.cuts[-1].name = f"Cut {i}"
    assert len(history._undo) == HISTORY_LIMIT
    window = bpy.context.window
    scenes = [window.scene, bpy.data.scenes.new("F8 Endurance")]
    scenes[1].camera = scenes[0].camera
    act("set_auto_sync", enabled=True)
    metrics = []
    undo_redo = []
    start = perf_counter()
    for cycle in range(5):
        cycle_start = perf_counter()
        act("set_overlay_enabled", enabled=True)
        for index in range(240):
            frame_start = perf_counter()
            if index % 30 == 0:
                window.scene = scenes[(index // 30) % 2]
            window.scene.frame_set(index % 36 + 1)
            bridge._publish_viewer_state(root / "endurance-ipc")
            assert len(owned_images()) <= 1
            if paced:
                sleep(max(0, .04 - (perf_counter() - frame_start)))
        act("set_overlay_enabled", enabled=False)
        assert not owned_images()
        for direction in ("undo", "redo") * 4:
            step_start = perf_counter()
            step(direction)
            undo_redo.append((perf_counter() - step_start) * 1000)
        assert len(history._undo) == HISTORY_LIMIT
        metrics.append(round(perf_counter() - cycle_start, 3))
    print("F8 ENDURANCE " + json.dumps(dict(frames=1200, scene_switch_opportunities=40,
          undo_redo_operations=len(undo_redo), undo_redo_median_ms=round(statistics.median(undo_redo), 3),
          undo_redo_max_ms=round(max(undo_redo), 3), cycle_seconds=metrics,
          total_seconds=round(perf_counter() - start, 3), paced=paced)))
    path = root / "大規模 保存.json"
    for _ in range(5):
        saved = act("save_project", path=str(path))
        loaded = act("load_project", path=str(path))
        assert saved["cuts"] == loaded["cuts"] and saved["images"] == loaded["images"]
    assert len(loaded["images"]) == 500 and len(loaded["cuts"]) == 50
    print("PASS F8 ENDURANCE: large Snapshot, 50 edits, frame/Scene/overlay/Undo cycles and repeated JSON")


if __name__ == "__main__":
    addon.register()
    try:
        with TemporaryDirectory(prefix="animref_f8_blender_") as directory:
            directory = Path(directory)
            paths = workflows(directory)
            file_faults(directory, paths[0])
            cross_volume(directory, paths[0])
            endurance(directory, paths, paced="--paced" in sys.argv)
    finally:
        addon.unregister()
