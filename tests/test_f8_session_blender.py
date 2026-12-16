"""Real offscreen Qt child lifecycle under Blender background."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import patch

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/addons"))
import anim_reference_tool as addon
from anim_reference_tool.core import project_context
from anim_reference_tool.operators import manager_external as bridge

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"


def open_qt():
    messages = []
    operator = SimpleNamespace(report=lambda level, text: messages.append((level, text)))
    result = bridge.ANIMREF_OT_OpenExternalManager.execute(operator, bpy.context)
    assert result == {"FINISHED"}, messages
    return bridge._process, Path(bridge._session_dir)


def connect(process, root):
    deadline = monotonic() + 8
    log = root / "manager.log"
    # The asynchronous writer can publish its request between a directory
    # scan and the pump. Observe dispatch itself to record exactly what ran.
    with patch.object(bridge, "_process_request", wraps=bridge._process_request) as dispatch:
        while monotonic() < deadline:
            assert process.poll() is None, log.read_text(encoding="utf-8", errors="replace")
            bridge._pump()
            if dispatch.called:
                request = dispatch.call_args.args[0]
                assert request["action"] == "snapshot"
                response = root / "responses" / f'{request["id"]}.json'
                while response.exists() and monotonic() < deadline:
                    sleep(.01)
                assert not response.exists() and (root / "state/latest.json").is_file()
                return
            sleep(.015)
    raise AssertionError("The launched Qt process did not connect. " + log.read_text(encoding="utf-8", errors="replace"))


def probe_quit(root):
    addon.register()
    process, ipc = open_qt()
    connect(process, ipc)

    def observe_exit(*_):
        closed = process.poll() is not None
        removed = not ipc.exists()
        if not closed:  # Keep the regression failure from leaving a test Qt process behind.
            process.terminate()
            process.wait(timeout=5)
        (root / "exit.json").write_text(json.dumps({"qt_closed": closed, "ipc_removed": removed}),
                                        encoding="utf-8")

    bpy.app.handlers.exit_pre.append(observe_exit)
    # Return to Blender's own normal background exit, without unregistering the addon.


def exercise(root):
    addon.register()
    try:
        project = project_context.get_active_project()
        project.project_name = "Lifecycle project"
        token = project_context.project_token()
        process, ipc = open_qt()
        connect(process, ipc)
        duplicate, duplicate_dir = open_qt()
        assert duplicate is process and duplicate_dir == ipc
        project.overlay_enabled = True
        process.kill()
        process.wait(timeout=5)
        assert bridge._pump() is None and not ipc.exists()
        assert not project.overlay_enabled and project.project_name == "Lifecycle project"
        opened, new_ipc = open_qt()
        connect(opened, new_ipc)
        assert opened is not process and new_ipc != ipc and project_context.project_token() == token
        bridge._stop()
        assert opened.poll() is not None and not new_ipc.exists()
    finally:
        addon.unregister()
    print("PASS F8 SESSION: real Qt handshake, duplicate launch, forced child exit and reopen")

    command = [bpy.app.binary_path, "-b", "-t", "1", "--factory-startup",
               "--python-exit-code", "1", "--python", __file__, "--", "--exit-probe", str(root)]
    subprocess.run(command, check=True, timeout=30)
    assert json.loads((root / "exit.json").read_text(encoding="utf-8")) == {
        "qt_closed": True, "ipc_removed": True,
    }
    print("PASS F8 SESSION: Blender normal exit closes real Qt and removes its mailbox")


if __name__ == "__main__":
    if "--exit-probe" in sys.argv:
        probe_quit(Path(sys.argv[sys.argv.index("--exit-probe") + 1]))
    else:
        with TemporaryDirectory(prefix="animref_f8_exit_") as directory:
            exercise(Path(directory))
