"""Run independent non-GUI tests in fresh processes."""
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]
TESTS=("test_bridge_mock.py", "test_phase_v5_contract.py", "test_qt_save_reorder_contract.py", "test_reference_autoscroll.py", "test_qt_shutdown_overlay.py", "test_legacy_sync_retired.py", "test_phase_v5_3_contract.py", "test_phase_v5_3_1_contract.py", "test_scene_switch_contract.py", "test_f2_image_pool.py", "test_f3_project.py", "test_f4_startup.py", "test_f5_batch.py", "test_f6_history.py", "test_f7_1_navigation.py", "test_f7_3_ipc.py", "test_f8_ipc.py")
if __name__ == "__main__":
    failed=[]
    for name in TESTS:
        print("RUN:",name,flush=True)
        if subprocess.run([sys.executable,"-B",str(ROOT/"tests"/name)],cwd=ROOT).returncode:
            failed.append(name)
    print("FAIL:",failed) if failed else print("PASS: all non-GUI regression scripts")
    print("NOT RUN by this runner: Blender integration_smoke.py and tests/test_*_blender.py")
    print("NOT RUN by this runner: PySide6 tests/test_*_qt.py")
    raise SystemExit(bool(failed))
