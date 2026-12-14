"""Build a clean AnimRef legacy Blender addon ZIP from a committed revision."""
import argparse
import ast
import hashlib
import io
from pathlib import Path, PurePosixPath
import subprocess
import zipfile

PREFIX = 'scripts/addons/anim_reference_tool/'
REQUIRED = {'__init__.py', 'core/properties.py', 'core/utils.py', 'managers/timeline_manager.py', 'managers/camera_overlay_manager.py', 'managers/image_manager.py', 'managers/reference_manager.py', 'managers/cut_manager.py', 'storage/project_io.py', 'storage/validation.py', 'ipc/manager_ipc.py', 'qt/qt_manager_app.py', 'qt/qt_viewer_page.py', 'operators/manager_external.py', 'ui/main_panel.py'}
RETIRED = {'managers/viewer_manager.py', 'operators/viewer.py', 'ui/viewer_panel.py'}

def git(*args):
    return subprocess.check_output(['git', *args])

def build():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--check', action='store_true')
    group.add_argument('--build', action='store_true')
    args = parser.parse_args()
    root = Path(git('rev-parse', '--show-toplevel').decode().strip()).resolve()
    if root != Path.cwd().resolve():
        raise SystemExit('Run from repository root.')
    revision = git('rev-parse', 'HEAD').decode().strip()
    # Reject local source changes, including untracked Python files; ignore caches.
    status = git('status', '--porcelain', '-z', '--untracked-files=all', '--', PREFIX).decode('utf-8', errors='replace').split('\0')
    dirty = [s for s in status if s and '__pycache__/' not in s and not s.endswith(('.pyc', '.pyo'))]
    if dirty:
        raise SystemExit('Commit addon changes before building:\n' + '\n'.join(dirty))
    paths = git('ls-tree', '-r', '--name-only', '-z', revision, '--', PREFIX).decode('utf-8').split('\0')
    files = {}
    for p in paths:
        if not p.startswith(PREFIX):
            continue
        rel = p[len(PREFIX):]
        parts = PurePosixPath(rel).parts
        if not parts or any(x.startswith('.') or x == '__pycache__' for x in parts):
            continue
        if not rel.endswith('.py'):
            if not rel.endswith(('.pyc', '.pyo')):
                raise SystemExit('Unexpected non-Python addon resource; review packaging policy: ' + rel)
            continue
        files[rel] = git('show', f'{revision}:{p}')
    if REQUIRED - files.keys():
        raise SystemExit('Missing required files: ' + str(sorted(REQUIRED - files.keys())))
    if RETIRED & files.keys():
        raise SystemExit('V-5.3 not committed: ' + str(sorted(RETIRED & files.keys())))
    trees = {p: ast.parse(b, filename=p) for p, b in files.items()}
    for p, tree in trees.items():
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.split('.')[-1] in {'viewer_manager', 'viewer_panel'}:
                raise SystemExit('Retired import in ' + p)
    info = next(ast.literal_eval(n.value) for n in trees['__init__.py'].body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'bl_info' for t in n.targets))
    version = '.'.join(map(str, info['version']))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        for rel, data in sorted(files.items()):
            entry = zipfile.ZipInfo('anim_reference_tool/' + rel, date_time=(2020,1,1,0,0,0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o644 << 16
            z.writestr(entry, data)
    data = buf.getvalue()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert z.testzip() is None
        assert set(z.namelist()) == {'anim_reference_tool/' + p for p in files}
        assert all(z.read('anim_reference_tool/'+p) == b for p,b in files.items())
    print(f'PASS: {len(files)} Python files, ZIP integrity verified, version {version}, commit {revision[:12]}')
    if args.build:
        out = root / 'dist' / f'AnimRef-{version}-{revision[:8]}.zip'
        out.parent.mkdir(exist_ok=True)
        out.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        out.with_suffix('.zip.sha256').write_text(f'{digest}  {out.name}\n', encoding='ascii')
        print(out)
        print('SHA256:', digest)

if __name__ == '__main__':
    build()
