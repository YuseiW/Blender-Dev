"""Non-GUI F-5 contracts using the real IPC dispatcher and reference manager."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import patch

from test_f2_image_pool import Collection, load_bridge, make_cut


class References(Collection):
    def move(self, source, destination):
        self.insert(destination, self.pop(source))


def test_batch(root):
    bpy, _, bridge = load_bridge()
    from anim_reference_tool.managers import reference_manager

    first = NS(name='A', frame_current=1, as_pointer=lambda: 1)
    second = NS(name='B', frame_current=8, as_pointer=lambda: 2)
    bpy.context = NS(window=NS(scene=first))
    project = NS(project_name='F5', project_filepath='', active_image_index=0,
                 active_cut_index=0, active_category='STORYBOARD', auto_sync=True,
                 overlay_enabled=False, overlay_opacity=.5, fps=24,
                 cuts=Collection(make_cut), images=Collection(NS))
    bpy.data.texts = [NS(library=None, get=lambda key: True, animref_project=project)]
    cut = project.cuts.add()
    cut.uid = 'cut1'
    cut.name = 'C001'
    cut.storyboard_items = References(NS)
    cut.layout_items = References(NS)
    paths = []
    for number in range(105):
        path = root / f'fixture{number:03}.png'
        path.write_bytes(b'disk fixture')
        paths.append(str(path))

    def send(action, **args):
        return bridge._process_request(dict(action=action, args=args,
                                            expect_project_token=bridge.project_token()))

    def batch(indices, slot=None, **overrides):
        args = dict(uids=[uids[index] for index in indices], cut_uid=cut.uid,
                    category=project.active_category, expected_refs=[r.uid for r in refs()],
                    insertion_index=slot)
        return send('add_references', **(args | overrides))

    def refs():
        return reference_manager.get_reference_collection(cut, project.active_category)

    def order():
        return [ref.image_id for ref in refs()]

    assert send('import_images', paths=paths[:100])['ok']
    assert send('import_images', paths=paths[100:])['ok']
    uids = [asset.uid for asset in project.images]
    assert send('add_reference', image_id=uids[5])['ok']  # F5-T01
    refs()[0].duration, refs()[0].instruction = 19, 'keep this note'
    original = refs()[0].uid
    result = batch([4, 2, 5], 0)  # F5-T05, T09, T10
    assert result['reference_counts'] == dict(added=2, duplicates=1, failed=0)
    assert result['reveal_reference_uid'] == refs()[0].uid
    assert order() == [uids[index] for index in (2, 4, 5)]
    assert (refs()[2].uid, refs()[2].duration, refs()[2].instruction) == (original, 19, 'keep this note')
    assert all(ref.duration == 1 and ref.instruction == '' for ref in refs()[:2])
    assert batch([3, 1], 1)['ok']  # F5-T06
    assert order() == [uids[index] for index in (2, 1, 3, 4, 5)]
    assert batch([6, 0], len(refs()))['ok']  # F5-T07
    assert order()[-2:] == [uids[0], uids[6]]
    assert batch([1, 5])['reference_counts']['duplicates'] == 2
    before = send('snapshot')['state']
    for kwargs in (
        {'uids': [uids[7], 'missing']},
        {'uids': []},
        {'uids': [uids[7], uids[7]]},
        {'cut_uid': 'other'},
        {'category': 'LAYOUT'},
        {'expected_refs': list(reversed([ref.uid for ref in refs()]))},
        {'insertion_index': -1},
        {'insertion_index': True},
        {'insertion_index': len(refs()) + 1},
    ):
        result = batch([7, 8], **kwargs)
        assert not result['ok'] and result['state'] == before  # F5-T11, T12

    original_move = refs().move
    active_index = cut.active_storyboard_index

    def fail_second_move(source, destination):
        if destination == 2:
            raise RuntimeError('second insert failed')
        original_move(source, destination)

    with patch.object(refs(), 'move', fail_second_move):
        failed = batch([9, 8, 7], 1)  # F5-T28
    assert failed['reference_counts'] == dict(added=0, duplicates=0, failed=3)
    assert failed['state'] == before and cut.active_storyboard_index == active_index
    append = reference_manager._append_reference

    def fail_after_allocating(collection, uid):
        if uid == uids[8]:
            collection.add()
            raise RuntimeError('property initialization failed')
        return append(collection, uid)

    with patch.object(reference_manager, '_append_reference', fail_after_allocating):
        result = batch([7, 8], 0)
    assert result['state'] == before and cut.active_storyboard_index == active_index
    assert not send('remove_images', uids=[uids[5], uids[100]])['ok']  # F5-T24

    # Save both categories, including a separate 105-image registration.
    bpy.context.window.scene = second
    project.active_category = 'LAYOUT'
    assert batch(list(reversed(range(105))), 0)['reference_counts']['added'] == 105  # F5-T02, T08, T22
    assert order() == uids and send('snapshot')['state']['scene'] == 'B'
    saved_cuts = send('snapshot')['state']['cuts']
    path = str(root / 'f5.json')
    token = bridge.project_token()
    assert send('save_project', path=path)['ok']
    assert send('load_project', path=path)['state']['cuts'] == saved_cuts  # F5-T21
    stale = bridge._process_request(dict(action='add_references', expect_project_token=token,
                                        args={'uids': [uids[7]]}))
    assert stale['code'] == 'PROJECT_CHANGED'  # F5-T13
    assert Path(paths[5]).read_bytes() == b'disk fixture'
    print('PASS F-5 IPC: registration slots, 105-image order, rejection, rollback, JSON, F-2 protection')


if __name__ == '__main__':
    with TemporaryDirectory(prefix='animref_f5_') as directory:
        test_batch(Path(directory))
