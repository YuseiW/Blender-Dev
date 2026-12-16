"""Project defaults and inputs shared by Blender and the external Manager."""

DEFAULT_PROJECT_NAME = "Untitled Project"
DEFAULT_PROJECT_FPS = 24


def validate_project_name(name):
    if isinstance(name, str):
        name = name.strip()
        if 1 <= len(name) <= 128 and all(char.isprintable() for char in name):
            return name
    raise ValueError("プロジェクト名は印字可能な文字を1〜128文字で入力してください。")
