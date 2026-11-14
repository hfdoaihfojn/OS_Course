"""Bind score records to an audited manifest; never collects data or authorizes activation."""
from audit_dataset import audit
from calibration import validate

def bind(manifest, scores, lock_sha):
    report = audit(manifest, lock_sha)
    if manifest.get('schema') != 2 or not report['structural_pass']:
        raise ValueError('schema 2 audited manifest required: ' + str(report['errors']))
    if scores.get('synthetic_only') is not manifest['synthetic_only']:
        raise ValueError('synthetic flag mismatch')
    rows = scores['records']
    try: validate(rows)
    except (AssertionError,KeyError,TypeError) as error: raise ValueError("invalid score records") from error
    queries = {r['id']: r for r in manifest['records'] if r['split'] != 'enrollment'}
    if {r['id'] for r in rows} != set(queries):
        raise ValueError('every query, including no-result attempts, must have one score record')
    enrolled = {(r['participant'], r['session']) for r in manifest['records'] if r['split']=='enrollment'}
    labels = {'enrolled':'known','unknown':'unknown','bona_fide':'live','attack':'attack'}
    for row in rows:
        source = queries[row['id']]
        for key in ('participant','session','attempt','source_group','split','consent_reference'):
            if row[key] != source[key]: raise ValueError('metadata mismatch: '+key)
        if row['kind'] != source['purpose']: raise ValueError('purpose mismatch')
        if source['label'] in labels:
            if row['label'] != labels[source['label']]: raise ValueError('label mismatch')
        else:
            # No-result source needs a separately recorded ground truth; never infer it from a score.
            if row.get('score') is not None or row.get('sequence'): raise ValueError('no-result has scores')
            if not row.get('ground_truth_reference'): raise ValueError('no-result ground truth required')
        if row['kind']=='identity' and row['label']=='known':
            if (row['participant'],row['enrollment_session']) not in enrolled:
                raise ValueError('unknown enrollment session')
        if row['kind']=='identity' and row['label']=='unknown' and any(p==row['participant'] for p,_ in enrolled):
            raise ValueError('unknown participant is enrolled')
        for frame in row.get('sequence',[]):
            if frame['session'] != row['session']: raise ValueError('PAD sequence session mismatch')
    return report
