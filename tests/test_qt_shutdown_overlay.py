"""Qt shutdown regression; no Blender or Qt required."""
import ast
from pathlib import Path
from types import SimpleNamespace

BASE = Path(__file__).resolve().parents[1] / 'scripts/addons/anim_reference_tool'

def load_function(path, name, scope):
    node = next(n for n in ast.parse(path.read_text(encoding='utf-8-sig')).body
                if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), scope)
    return scope[name]

def main():
    project = SimpleNamespace(overlay_enabled=True, overlay_opacity=.4)
    camera = SimpleNamespace(slots=['user', 'animref'], visibility=True)
    runtime = {1: 'cached'}
    def retire(cam, token):
        assert token is None
        cam.visibility = False
        cam.slots.remove('animref') if 'animref' in cam.slots else None
    overlay_path = BASE/'managers/camera_overlay_manager.py'
    clear = load_function(overlay_path, 'clear_owned_overlays', {
        'bpy': SimpleNamespace(data=SimpleNamespace(cameras=[camera])),
        '_retire_foreign_slots': retire, '_RUNTIME': runtime})
    overlay = load_function(overlay_path, 'end_session', {
        'clear_owned_overlays': clear,
        'find_project_store': lambda: SimpleNamespace(animref_project=project)})
    removed = []
    scope = dict(_process=object(), _session_dir='session', project_context=SimpleNamespace(source_window_pointer=1),
                 _last_live_signature=1, _last_live_error=1,
                 camera_overlay_manager=SimpleNamespace(end_session=overlay),
                 shutil=SimpleNamespace(rmtree=lambda p, **kw: removed.append(p)))
    cleanup = load_function(BASE/'operators/manager_external.py', '_cleanup', scope)
    cleanup()
    assert camera.slots == ['user'] and not camera.visibility and not runtime
    assert project.overlay_opacity == .4 and not project.overlay_enabled
    assert scope['_process'] is None and scope['_session_dir'] is None
    assert scope['project_context'].source_window_pointer is None
    assert removed == ['session']
    project.overlay_enabled = True
    cleanup()
    assert project.overlay_enabled
    print('PASS: session cleanup, overlay disable, user layer preservation (mock), idle guard')

if __name__ == '__main__':
    main()
