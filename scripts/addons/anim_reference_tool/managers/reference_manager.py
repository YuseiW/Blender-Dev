from ..core.utils import generate_uid


CATEGORY_COLLECTIONS = {
    'STORYBOARD': 'storyboard_items',
    'LAYOUT': 'layout_items',
    'KEYFRAME': 'keyframe_items',
}


CATEGORY_ACTIVE_INDEX = {
    'STORYBOARD': 'active_storyboard_index',
    'LAYOUT': 'active_layout_index',
    'KEYFRAME': 'active_keyframe_index',
}


def get_reference_collection(cut, category):
    """
    categoryに対応するReferenceItemのCollectionを返す。
    """

    collection_name = CATEGORY_COLLECTIONS.get(category)

    if collection_name is None:
        raise ValueError(
            f"Unknown reference category: {category}"
        )

    return getattr(
        cut,
        collection_name
    )


def get_active_index_property(category):
    """
    categoryに対応するactive indexのプロパティ名を返す。
    """

    property_name = CATEGORY_ACTIVE_INDEX.get(category)

    if property_name is None:
        raise ValueError(
            f"Unknown reference category: {category}"
        )

    return property_name


def find_reference_by_image_id(
    collection,
    image_id
):
    """
    同じ画像が既に登録されているか確認する。
    """

    for reference in collection:

        if reference.image_id == image_id:
            return reference

    return None


def add_reference(
    cut,
    category,
    image_id,
    duration=1
):
    """
    ReferenceItemを追加する。

    同じカテゴリ内への同一画像の重複登録は防止する。
    """

    collection = get_reference_collection(
        cut,
        category
    )

    existing = find_reference_by_image_id(
        collection,
        image_id
    )

    if existing is not None:

        return existing, "DUPLICATE"

    reference = _append_reference(collection, image_id, duration)

    # 追加したReferenceItemを選択状態にする
    active_property = get_active_index_property(
        category
    )

    setattr(
        cut,
        active_property,
        len(collection) - 1
    )

    return reference, "ADDED"


def _append_reference(collection, image_id, duration=1):
    reference = collection.add()
    reference.uid = generate_uid("ref")
    reference.image_id = image_id
    reference.duration = duration
    reference.instruction = ""
    return reference


def add_references(cut, category, image_ids, insertion_index):
    """Insert a validated batch as one edit. Return new UIDs and duplicate count."""
    collection = get_reference_collection(cut, category)
    size = len(collection)
    if type(insertion_index) is not int or not 0 <= insertion_index <= size:
        raise ValueError("資料の挿入位置が不正です")
    known = {ref.image_id for ref in collection}
    new_images = list(dict.fromkeys(uid for uid in image_ids if uid not in known))
    duplicates = len(image_ids) - len(new_images)
    if not new_images:
        return [], duplicates

    active_property = get_active_index_property(category)
    previous_active = getattr(cut, active_property)
    added_uids = []
    moved = 0
    try:
        for uid in new_images:
            added_uids.append(_append_reference(collection, uid).uid)
        if insertion_index < size:
            for offset in range(len(added_uids)):
                collection.move(size + offset, insertion_index + offset)
                moved += 1
        setattr(cut, active_property, insertion_index + len(added_uids) - 1)
    except Exception:
        # Only new rows move. Removing their inserted prefix and remaining
        # suffix restores the original order, including a partially filled row.
        for index in range(insertion_index + moved - 1, insertion_index - 1, -1):
            collection.remove(index)
        while len(collection) > size:
            collection.remove(len(collection) - 1)
        setattr(cut, active_property, previous_active)
        raise
    return added_uids, duplicates



def remove_reference(
    cut,
    category,
    index
):
    """
    ReferenceItemを削除する。
    """

    collection = get_reference_collection(
        cut,
        category
    )

    if index < 0 or index >= len(collection):
        return False

    collection.remove(index)

    active_property = get_active_index_property(
        category
    )

    if len(collection) == 0:

        setattr(
            cut,
            active_property,
            0
        )

    else:

        setattr(
            cut,
            active_property,
            min(
                index,
                len(collection) - 1
            )
        )

    return True


def move_reference(
    cut,
    category,
    index,
    direction
):
    """
    ReferenceItemを上下に並べ替える。

    direction:
        -1 = 上
         1 = 下
    """

    collection = get_reference_collection(
        cut,
        category
    )

    new_index = index + direction

    if index < 0:
        return False

    if index >= len(collection):
        return False

    if new_index < 0:
        return False

    if new_index >= len(collection):
        return False

    collection.move(
        index,
        new_index
    )

    active_property = get_active_index_property(
        category
    )

    setattr(
        cut,
        active_property,
        new_index
    )

    return True