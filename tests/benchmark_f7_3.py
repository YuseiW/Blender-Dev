"""Measure the same fixture with Blender background or external PySide6 Python.

Run Blender with --factory-startup --python-exit-code 1 --python this script.
Run Qt with python -B this script (QT_QPA_PLATFORM defaults to offscreen).
Append -- --paired in Blender for an external Qt round-trip on the large fixture.
Results are observations, with no assertions on elapsed time.
"""
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
from time import perf_counter, process_time, sleep
import tracemalloc
from unittest.mock import patch

sys.dont_write_bytecode = True
ADDONS = Path(__file__).resolve().parents[1] / "scripts/addons"
SIZES = ((10, 10, 1), (100, 200, 10), (500, 1000, 50))
SAMPLES = 44


def timing_stats(elapsed):
    return {
        "median_ms": round(statistics.median(elapsed), 3),
        "p95_ms": round(sorted(elapsed)[int(.95 * (len(elapsed) - 1))], 3),
        "max_ms": round(max(elapsed), 3),
    }


def measure(work, samples=SAMPLES):
    elapsed = []
    cpu = process_time()
    for i in range(samples):
        start = perf_counter()
        work(i)
        elapsed.append((perf_counter() - start) * 1000)
    return dict(timing_stats(elapsed), cpu_ms=round((process_time() - cpu) * 1000 / samples, 3))


def fixture(size, paths):
    images, references, cuts = size
    pool = [{"uid": f"i{i}", "name": f"Image {i:03}", "path": str(paths[(i // 2) % 2]),
             "categories": ["STORYBOARD"]} for i in range(images)]
    result = []
    for cut in range(cuts):
        rows = []
        for i in range(references // cuts):
            rows.append(dict(uid=f"r{cut}-{i}", image_id=pool[i % images]["uid"], duration=4,
                             start=i * 4 + 1, end=i * 4 + 4, instruction="Reference instruction " * 4))
        result.append(dict(uid=f"c{cut}", name=f"Cut {cut}", timeline_start=1,
                           categories=dict(STORYBOARD=rows, LAYOUT=[], KEYFRAME=[])))
    return pool, result


def frame(i):
    # Adjacent references share an image. Wrap inside every fixture's first cut.
    return i % 36 + 1


def blender_bench(bpy, root, paired=False):
    sys.path.insert(0, str(ADDONS))
    import anim_reference_tool as addon
    from anim_reference_tool.core.project_context import get_active_project
    from anim_reference_tool.ipc.manager_ipc import read_json
    from anim_reference_tool.managers import timeline_manager, camera_overlay_manager
    from anim_reference_tool.managers.history_manager import history
    from anim_reference_tool.operators import manager_external as bridge
    from anim_reference_tool.storage import project_io

    addon.register()
    scene = bpy.context.window.scene
    paths = [root / f"image{i}.png" for i in range(2)]
    for path in paths:
        image = bpy.data.images.new(path.stem, width=320, height=180)
        image.filepath_raw = str(path)
        image.file_format = "PNG"
        image.save()
    project = get_active_project()
    project.auto_sync = True
    latest = root / "state/latest.json"
    output = []
    for size in SIZES:
        project.images.clear()
        project.cuts.clear()
        pool, cuts = fixture(size, paths)
        for data in pool:
            image = project.images.add()
            image.uid, image.name, image.filepath = data["uid"], data["name"], data["path"]
        for data in cuts:
            cut = project.cuts.add()
            cut.uid, cut.name = data["uid"], data["name"]
            for row in data["categories"]["STORYBOARD"]:
                project_io.load_reference(cut.storyboard_items, row)
        history.clear()
        with history.record(project, "benchmark edit"):
            project.cuts[0].storyboard_items[0].instruction += "edited"
        scene.frame_set(1)
        initial = bridge._snapshot()
        result = {"fixture": size}
        result["snapshot"] = measure(lambda _: bridge._snapshot())
        result["project_revision"] = measure(lambda _: project_io.project_revision(project))
        result["history_state"] = measure(lambda _: history.state(project))
        result["linear_reference_lookup"] = measure(lambda i: timeline_manager.resolve_reference_at_frame(
            project, project.cuts[0], "STORYBOARD", frame(i)))
        result["full_json_bytes"] = len(json.dumps(initial, ensure_ascii=False, separators=(",", ":")).encode())

        with patch.object(bridge, "write_json_atomic", wraps=bridge.write_json_atomic) as write:
            bridge._publish_viewer_state(root)
            write.reset_mock()
            result["idle_publish"] = measure(lambda _: bridge._publish_viewer_state(root))
            result["idle_writes"] = write.call_count
            byte_count = 0

            def move_and_publish(i):
                nonlocal byte_count
                scene.frame_set(frame(i + 1))
                bridge._publish_viewer_state(root)
                byte_count += latest.stat().st_size

            result["frame_set_and_publish"] = measure(move_and_publish)
            result["live_writes"] = write.call_count
            result["mean_live_bytes"] = round(byte_count / SAMPLES)
            result["read_live_json"] = measure(lambda _: read_json(latest))
        project.overlay_enabled = True
        result["frame_set_with_overlay"] = measure(lambda i: scene.frame_set(frame(i)))
        result["owned_images_after_frames"] = sum(bool(img.get(camera_overlay_manager.OWNER_KEY))
                                                  for img in bpy.data.images)
        camera_overlay_manager.end_session()
        tracemalloc.start()
        for i in range(10):
            scene.frame_set(frame(i))
            bridge._publish_viewer_state(root)
        result["publish_python_peak_bytes"] = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        output.append(result)
    if paired:
        output[-1]["paired_ipc"] = paired_blender(bridge, scene, root / "paired")
    addon.unregister()
    return output


def paired_blender(bridge, scene, root):
    root.mkdir()
    scene.frame_set(1)
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    command = bridge._find_external_python() + ["-B", __file__, "--ipc-client", str(root)]
    with subprocess.Popen(command, env=env) as client:
        bridge._session_dir, bridge._process = str(root), client
        next_pump = perf_counter()

        def tick():
            nonlocal next_pump
            if perf_counter() >= next_pump:
                if client.poll() is not None:
                    raise RuntimeError("Qt benchmark client exited")
                next_pump = perf_counter() + bridge._pump()

        def received(frame):
            deadline = perf_counter() + 4
            marker = root / "observed" / f"{frame}.json"
            while perf_counter() < deadline:
                tick()
                if marker.exists():
                    return json.loads(marker.read_text(encoding="utf-8"))["at"]
                sleep(.002)
            raise RuntimeError(f"Qt did not display benchmark frame {frame}")

        def move(frame):
            start = perf_counter()
            scene.frame_set(frame)
            return start

        try:
            received(1)
            move(9)
            received(9)
            normal = []
            final = []
            for frame in (2, 10, 3, 11, 4, 12, 5, 13):
                start = move(frame)
                normal.append((received(frame) - start) * 1000)
            for stop in range(26, 31):
                for frame in (22, 24, 23, 25):
                    move(frame)
                    tick()
                    sleep(.005)
                start = move(stop)
                final.append((received(stop) - start) * 1000)
            return {"cached_sync": timing_stats(normal), "scrub_final": timing_stats(final),
                    "cached_samples": len(normal), "scrub_samples": len(final)}
        finally:
            client.terminate()
            client.wait(timeout=4)
            bridge._cleanup()


def paired_qt(root):
    sys.path.insert(0, str(ADDONS / "anim_reference_tool/qt"))
    from PySide6.QtCore import QTimer
    from qt_manager_app import QApplication, ManagerWindow, write_json_atomic

    app = QApplication([])
    window = ManagerWindow(root)
    window.show()
    last_frame = None

    def observe():
        nonlocal last_frame
        if window.state is None:
            return
        frame = window.state["frame"]
        if frame != last_frame and window._viewer_page._snapshot is window.state:
            last_frame = frame
            write_json_atomic(root / "observed" / f"{frame}.json", {"at": perf_counter()})

    observer = QTimer(window)
    observer.timeout.connect(observe)
    observer.start(5)
    return app.exec()


def qt_bench(root):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, str(ADDONS / "anim_reference_tool/qt"))
    from PySide6.QtGui import QColor, QPixmap
    from qt_manager_app import QApplication, ManagerWindow, demo_data

    app = QApplication([])
    paths = [root / f"image{i}.png" for i in range(2)]
    for i, path in enumerate(paths):
        image = QPixmap(320, 180)
        image.fill(QColor(("steelblue", "coral")[i]))
        image.save(str(path))
    output = []
    for size in SIZES:
        window = ManagerWindow(demo=True)
        window.poller.stop()
        viewer = window._viewer_page
        viewer.show()
        pool, cuts = fixture(size, paths)
        initial = dict(demo_data(), project_token="benchmark", images=pool, cuts=cuts, auto_sync=True)
        window._apply_snapshot(initial)

        def apply_frame(i):
            current = frame(i)
            reference = cuts[0]["categories"]["STORYBOARD"][(current - 1) // 4]
            window._apply_snapshot(dict(initial, frame=current, display_frame=current,
                                        display_reference_uid=reference["uid"], state_version=i + 1))
            app.processEvents()

        with patch.object(viewer.preview, "show_file", wraps=viewer.preview.show_file) as load, \
                patch.object(viewer, "_rebuild_list", wraps=viewer._rebuild_list) as rebuild, \
                patch.object(viewer.cut_combo, "clear", wraps=viewer.cut_combo.clear) as combo:
            result = {"fixture": size, "apply_frame_and_events": measure(apply_frame)}
            result.update(image_loads=load.call_count, list_rebuilds=rebuild.call_count,
                          combo_rebuilds=combo.call_count)
        output.append(result)
        window.close()
    return output


if __name__ == "__main__":
    if sys.argv[1:2] == ["--ipc-client"]:
        raise SystemExit(paired_qt(Path(sys.argv[2])))
    with tempfile.TemporaryDirectory(prefix="animref_perf_") as directory:
        try:
            import bpy
        except ImportError:
            print(json.dumps({"qt_offscreen": qt_bench(Path(directory))}, indent=2))
        else:
            paired = "--paired" in sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else False
            print(json.dumps({"blender_background": blender_bench(bpy, Path(directory), paired)}, indent=2))
