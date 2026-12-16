import os
import bpy

from collections import Counter

from ..core.utils import generate_uid
from .reference_manager import CATEGORY_COLLECTIONS, get_reference_collection

SUPPORTED_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".bmp",
    ".tif",
    ".tiff",
    ".webp",
    ".exr",
}


def normalize_filepath(filepath: str) -> str:
    """
    比較用にファイルパスを正規化する。
    """

    return os.path.normcase(
        os.path.abspath(
            os.path.normpath(filepath)
        )
    )


def is_supported_image(filepath: str) -> bool:
    """
    対応している画像形式か確認する。
    """

    extension = os.path.splitext(filepath)[1].lower()

    return extension in SUPPORTED_EXTENSIONS


def find_image_by_filepath(project, filepath):
    """
    同じファイルパスのImageAssetを検索する。
    """

    target_path = normalize_filepath(filepath)

    for image_asset in project.images:

        current_path = normalize_filepath(
            image_asset.filepath
        )

        if current_path == target_path:
            return image_asset

    return None


def add_image_asset(project, filepath):
    """
    画像をImage Poolへ登録する。

    Returns:
        (ImageAsset | None, status)

    status:
        "ADDED"
        "DUPLICATE"
        "NOT_FOUND"
        "UNSUPPORTED"
        "LOAD_ERROR"
    """

    filepath = os.path.abspath(filepath)

    # --------------------------------
    # ファイル存在確認
    # --------------------------------

    if not os.path.isfile(filepath):
        return None, "NOT_FOUND"

    # --------------------------------
    # 拡張子確認
    # --------------------------------

    if not is_supported_image(filepath):
        return None, "UNSUPPORTED"

    # --------------------------------
    # 重複確認
    # --------------------------------

    existing = find_image_by_filepath(
        project,
        filepath
    )

    if existing is not None:
        return existing, "DUPLICATE"

    # --------------------------------
    # Blenderへ画像ロード
    # --------------------------------

    image_count = len(bpy.data.images)
    try:
        loaded = bpy.data.images.load(
            filepath,
            check_existing=True
        )
        if not all(loaded.size):
            # Blender can return an Image for unreadable pixels. Only a new,
            # unused datablock created by this import may be discarded.
            if len(bpy.data.images) > image_count and loaded.users == 0:
                bpy.data.images.remove(loaded)
            return None, "LOAD_ERROR"
    except RuntimeError:
        return None, "LOAD_ERROR"

    # --------------------------------
    # ImageAsset生成
    # --------------------------------

    image_asset = project.images.add()

    image_asset.uid = generate_uid("img")

    image_asset.name = os.path.basename(
        filepath
    )

    image_asset.filepath = filepath

    return image_asset, "ADDED"


class ImageAssetsInUseError(ValueError):
    def __init__(self, usage):
        super().__init__("使用中の画像が含まれるため削除を中止しました。未使用の画像だけを選び直してください。")
        self.usage = usage


def remove_image_assets(project, uids):
    """Validate the whole batch, then remove only unused ImageAsset records."""
    wanted = set(uids)
    images = project.images
    targets = {index: asset for index, asset in enumerate(images) if asset.uid in wanted}
    if not wanted or len(targets) != len(wanted) or {a.uid for a in targets.values()} != wanted:
        raise ValueError("画像プールの削除対象を特定できません。画面を更新して選び直してください。")

    names = {asset.uid: asset.name for asset in targets.values()}
    usage = []
    for cut in project.cuts:
        for category in CATEGORY_COLLECTIONS:
            counts = Counter(
                ref.image_id for ref in get_reference_collection(cut, category)
                if ref.image_id in wanted
            )
            for uid, count in counts.items():
                usage.append({"image_name": names[uid], "cut_name": cut.name,
                              "category": category, "count": count})
    if usage:
        raise ImageAssetsInUseError(usage)

    active = project.active_image_index
    for index in reversed(targets):
        images.remove(index)
    # Keep the same active image when it survives, or clamp the vacated index.
    shifted = active - sum(index < active for index in targets)
    project.active_image_index = max(0, min(shifted, len(images) - 1))
    return len(targets)
