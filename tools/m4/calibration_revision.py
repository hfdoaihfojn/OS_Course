"""Validate an explicitly pinned supplement revision, then reuse the existing replay."""
import json
from datetime import date

from calibrate_sequences import bound_read, compare, encoded, sha

SUPPLEMENT = 'cal-screen-B-supp-01'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def compare_revision(base, bundle_raw, bundle_pin, revision_raw, revision_pin,
                     parent_raw, registration_raw, inventory_raw, plan_raw, *, synthetic=False):
    require(sha(revision_raw) == revision_pin and sha(bundle_raw) == bundle_pin, 'external pin mismatch')
    revision = json.loads(revision_raw)
    registration = json.loads(registration_raw)
    bundle = json.loads(bundle_raw)
    parent = json.loads(parent_raw)
    require(revision['schema'] == 'm4-supplement-analysis-v1' and
            registration['schema'] == 'm4-supplement-registration-v1', 'schema')
    require(revision['status'] == 'approved-frozen' and registration['status'] == 'approved-frozen'
            and revision['approval_reference'] and registration['approval_reference'], 'approval required')
    require(all(x['synthetic_only'] is synthetic for x in (revision, registration, bundle, parent)),
            'mixed provenance')
    require(bundle['revision_sha256'] == revision_pin and
            revision['registration_sha256'] == sha(registration_raw) and
            revision['parent_sha256'] == registration['parent_sha256'] == sha(parent_raw) and
            revision['original_inventory_sha256'] == registration['original_inventory_sha256'] and
            revision['slot_bindings_sha256'] == sha(inventory_raw) and
            revision['plan_sha256'] == parent['plan_sha256'] == sha(plan_raw), 'source digest mismatch')

    slots = {s['id']: s for s in parent['slots']}
    gap = registration['planned_gap']
    require(len(slots) == len(parent['slots']) == 30 and slots[gap]['group'] == 'screen'
            and gap == revision['original_gap'] and registration['original_start'] == 'unknown', 'parent gap')
    old = json.loads(inventory_raw)
    require(len(old) == 29 and set(old) == set(slots)-{gap}
            and len({v['capture_sha256'] for v in old.values()}) == 29, 'original slot bindings')
    require(registration['id'] == revision['supplement_id'] == SUPPLEMENT and SUPPLEMENT not in slots,
            'supplement ID')
    entries = {e['id']:e for e in bundle['entries']}
    require(len(bundle['entries']) == 30 and set(entries) == set(old)|{SUPPLEMENT}, 'bundle IDs')
    require(revision['original_ids'] == [s['id'] for s in parent['slots'] if s['id'] != gap], 'original IDs')
    require(registration['device'] == slots[gap]['device'] and registration['alignment'] == slots[gap]['alignment']
            and registration['purpose'] == slots[gap]['purpose'] and registration['participant'] == slots[gap]['participant']
            and registration['model_lock_sha256'] == json.loads(plan_raw)['model_lock_sha256'], 'capture contract')
    require(bundle['supplement_apk_sha256'] == registration['apk_sha256'] and
            bundle['supplement_apk_sha256'] and len(bundle['supplement_apk_sha256']) == 64, 'APK binding')
    capture_date = date.fromisoformat(registration['collection_date']).isoformat()
    used_files, used_sessions, used_attempts = set(), set(), set()
    for key in [*old, SUPPLEMENT]:
        entry = entries[key]
        if key in old:
            require(all(entry[k] == old[key][k] for k in ('capture_sha256','mapping_sha256')), 'original bytes changed')
        data = json.loads(bound_read(base, entry, 'capture'))
        require(data['file_id'] not in used_files and data['attempt'] not in used_attempts, 'duplicate capture identity')
        if key == SUPPLEMENT:
            require(data['session'] not in used_sessions and data['camera_session']==data['session'], 'fresh session required')
        used_files.add(data['file_id'])
        used_attempts.add(data['attempt'])
        used_sessions.add(data['session'])

    # Materialize in memory; keep the new ID through ranking and preserve the parent bytes.
    revised_slots = [s for s in parent['slots'] if s['id'] != gap]
    revised_slots.append(dict(slots[gap], id=SUPPLEMENT, date=capture_date))
    view = encoded(dict(parent, slots=revised_slots))
    result = compare(dict(bundle,preassignment_sha256=sha(view)), base, plan_raw, sha(plan_raw),
                     view, sha(view), allow_synthetic=synthetic)
    result.update(parent_sha256=sha(parent_raw), revision_sha256=revision_pin,
                  registration_sha256=sha(registration_raw), slot_bindings_sha256=sha(inventory_raw),
                  postcollection_bundle_sha256=bundle_pin, original_saved=29, original_planned=30,
                  supplement_saved=1, supplement_id=SUPPLEMENT)
    return result


if __name__ == '__main__':
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('bundle', 'revision', 'parent', 'registration', 'inventory', 'plan', 'output'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--bundle-pin', required=True)
    parser.add_argument('--revision-pin', required=True)
    parser.add_argument('--synthetic', action='store_true')
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    report = compare_revision(args.bundle.parent, args.bundle.read_bytes(), args.bundle_pin,
                              args.revision.read_bytes(), args.revision_pin, args.parent.read_bytes(),
                              args.registration.read_bytes(), args.inventory.read_bytes(),
                              args.plan.read_bytes(), synthetic=args.synthetic)
    with args.output.open('x', encoding='utf8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
