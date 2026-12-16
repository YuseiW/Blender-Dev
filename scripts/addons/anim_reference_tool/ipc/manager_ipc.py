"""Plain-Python message transport shared by Blender and the Qt manager.

Only JSON files are exchanged. No Blender Python API is invoked by Qt.
"""
import json
import os
from pathlib import Path
from uuid import uuid4

MAX_JSON_BYTES = 2_000_000
LIVE_SCHEMA = 2
LIVE_INTERVAL_MS = 40
CATALOG_ID_FIELDS = ("project_token", "structure_version")
CATALOG_FIELDS = ("project", "fps", "project_filepath", "project_revision",
                  "project_dirty", "images", "cuts")


def split_live_state(state):
    catalog = {key: state[key] for key in (*CATALOG_ID_FIELDS, *CATALOG_FIELDS)}
    live = {key: value for key, value in state.items() if key not in CATALOG_FIELDS}
    return catalog, live


def merge_live_state(live, catalog):
    if (not isinstance(live, dict) or not isinstance(catalog, dict)
            or not isinstance(live.get("project_token"), str)
            or type(live.get("structure_version")) is not int
            or type(live.get("state_version")) is not int
            or not {"scene", "frame", "active_category", "active_cut_index",
                    "display_frame", "display_reference_uid"}.issubset(live)
            or any(live[key] != catalog.get(key) for key in CATALOG_ID_FIELDS)
            or not all(key in catalog for key in CATALOG_FIELDS)
            or not isinstance(catalog["images"], list) or not isinstance(catalog["cuts"], list)):
        raise ValueError("Invalid live state or catalog version")
    return dict(live, **{key: catalog[key] for key in CATALOG_FIELDS})


def write_json_atomic(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    contents = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    if len(contents.encode("utf-8")) > MAX_JSON_BYTES:
        raise ValueError("JSON message exceeds size limit")
    temp = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    try:
        with temp.open("w", encoding="utf-8") as handle:
            handle.write(contents)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def read_json(path):
    path = Path(path)
    if path.stat().st_size > MAX_JSON_BYTES:
        raise ValueError("JSON message exceeds size limit")
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)
