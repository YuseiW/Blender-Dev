import importlib.util
from pathlib import Path
import sys
import types

ADDON = Path(__file__).resolve().parents[1] / "scripts/addons/anim_reference_tool/managers"

class FakeImage(dict):
    def __init__(self, path):
        super().__init__()
        self.filepath = path
        self.name = ''
        self.users = 0
        self.size = (4, 4)

class FakeImageStore(list):
    def __init__(self):
        super().__init__()
        self.load_count = 0
    def load(self, path, check_existing=False):
        assert check_existing is False
        self.load_count += 1
        result = FakeImage(path)
        self.append(result)
        return result
    def remove(self, item):
        assert item.users == 0
        super().remove(item)

class FakeSlot:
    def __init__(self):
        self._image = None
        self.alpha = 1.0
    def as_pointer(self):
        return id(self)
    @property
    def image(self):
        return self._image
    @image.setter
    def image(self, value):
        if self._image is not None:
            self._image.users -= 1
        self._image = value
        if value is not None:
            value.users += 1

class FakeSlots(list):
    def new(self):
        slot = FakeSlot()
        self.append(slot)
        return slot
    def remove(self, slot):
        slot.image = None
        super().remove(slot)

class FakeCamera(dict):
    def __init__(self):
        super().__init__()
        self.background_images = FakeSlots()
        self.show_background_images = False
    def as_pointer(self):
        return id(self)

class FakeScene(dict):
    def __init__(self, cam, project):
        super().__init__()
        self.camera = types.SimpleNamespace(type='CAMERA', data=cam)
        self.animref_project = project
        self.animref_overlay_enabled = False
        self.animref_overlay_opacity = 0.5
        self.frame_current = 1
    def as_pointer(self):
        return id(self)

def mock_blender():
    bpy = types.ModuleType('bpy')
    bpy.path = types.SimpleNamespace(abspath=lambda path: path)
    bpy.data = types.SimpleNamespace(images=FakeImageStore(), cameras=[], window_managers=[], scenes=[], store=None)
    bpy.types = types.SimpleNamespace(Scene=type('BlenderScene', (), {}))
    props = types.ModuleType('bpy.props')
    props.BoolProperty = lambda **kw: kw
    props.FloatProperty = lambda **kw: kw
    bpy.props = props
    sys.modules['bpy'] = bpy
    sys.modules['bpy.props'] = props
    for name, path in [('phase_v4_fake_pkg', ADDON.parent),
                       ('phase_v4_fake_pkg.managers', ADDON),
                       ('phase_v4_fake_pkg.core', ADDON.parent/'core')]:
        pkg = types.ModuleType(name)
        pkg.__path__ = [str(path)]
        sys.modules[name] = pkg
    context = types.ModuleType('phase_v4_fake_pkg.core.project_context')
    context.project_token = lambda: 'a' * 32
    context.find_project_store = lambda: bpy.data.store
    sys.modules[context.__name__] = context
    timeline = types.ModuleType('phase_v4_fake_pkg.managers.timeline_manager')
    def resolve(project, cut, category, frame):
        items = cut.categories.get(category, [])
        ref = next((r for r in items if r.start <= frame <= r.end), None)
        asset = next((a for a in project.images if ref and a.uid == ref.image_id), None)
        return (ref, asset, ref.start if ref else None, ref.end if ref else None)
    def display(project, scene):
        frame = getattr(project, 'display_frame', scene.frame_current)
        ref, asset, _, _ = resolve(project, project.cuts[0], project.active_category, frame)
        return frame, ref, asset
    timeline.display_reference = display
    sys.modules[timeline.__name__] = timeline
    spec = importlib.util.spec_from_file_location('phase_v4_fake_pkg.managers.camera_overlay_manager', ADDON/'camera_overlay_manager.py')
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return bpy, mod
