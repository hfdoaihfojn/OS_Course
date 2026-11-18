"""Offline held-out protocol checker. This preparation entry point accepts synthetic fixtures only."""
import json
from collections import Counter
from pathlib import Path

from calibrate_sequences import encoded, sha
from calibration import replay_pad
from export_private_scores import validate_capture
from replay_identity_capture import capture_binding, replay
from replay_pilot import sequence

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT/'docs/evidence/m4/independent-freeze-20261118'
LABELS = {'known':'live-self-unassigned-split', 'unknown':'live-unknown-unassigned-split',
          'screen':'screen-static-self-unassigned-split'}


def need(condition, why):
    if not condition:
        raise ValueError(why)


def checked(raw, pin):
    need(sha(raw)==pin, 'SHA mismatch')
    return json.loads(raw)


def load_protocol(pin):
    protocol = checked((FOLDER/'protocol.json').read_bytes(), pin)
    cfg = checked((FOLDER/'selected-config.json').read_bytes(), protocol['config_sha256'])
    rule = checked((FOLDER/'selection.json').read_bytes(), protocol['selection_sha256'])
    excluded = checked((FOLDER/'excluded-id-digests.json').read_bytes(), protocol['excluded_sha256'])
    need(cfg['use']=='independent-test-only' and cfg['business_load'] is False and
         cfg['secure_enrollment'] is False and not protocol['capture_authorized'], 'offline scope')
    need(sha(encoded(cfg['candidate']))==rule['candidate_sha256']==cfg['candidate_sha256'] and
         rule['config_sha256']==protocol['config_sha256'], 'candidate binding')
    for path, expected in protocol['implementation_sha256'].items():
        need(sha((ROOT/path).read_bytes().replace(b'\r\n', b'\n'))==expected,'replay implementation changed')
    slots=protocol['slots']
    need(Counter(s['group'] for s in slots)==Counter(known=30,unknown=30,screen=30)
         and len({s['slot'] for s in slots})==len({s['attempt_plan'] for s in slots})==90, 'roster')
    need(len({s['session_plan'] for s in slots})==18 and
         set(Counter(s['session_plan'] for s in slots).values())=={5}, 'planned sessions')
    return protocol,cfg,set(excluded)


def verify_roster(protocol, entries):
    slots={s['slot']:s for s in protocol['slots']}
    need(len(entries)==90 and {e['slot'] for e in entries}==set(slots), 'missing or duplicate slot')
    for e in entries:
        s=slots[e['slot']]
        need(all(e[k]==s[k] for k in ('session_plan','attempt_plan','group','source_group')), 'wrong assignment')


def synthetic_report(pin, manifest_raw, manifest_pin, files, *, details=None):
    protocol,cfg,excluded=load_protocol(pin)
    bundle=checked(manifest_raw,manifest_pin)
    need(bundle['protocol_sha256']==pin and bundle['synthetic_only'] is True,'manifest binding')
    entries=bundle['entries']
    verify_roster(protocol,entries)
    lock=checked((ROOT/'docs/models/model-lock.json').read_bytes(),cfg['binding']['model_lock_sha256'])
    approved={m['id']:m for m in lock['models']}
    sessions={}; owners={}; attempts=set(); file_ids=set()
    totals={g:Counter() for g in LABELS}
    for e in entries:
        counts=totals[e['group']]
        counts['planned']+=1
        if e['status'] in ('unexecuted','failed','start_unknown'):
            need(bool(e['reason']) and not any(k in e for k in ('capture','mapping','truth')), 'status evidence')
            counts[e['status']]+=1
            if details is not None:
                details[e['slot']]={'status':e['status'],'reason':e['reason']}
            continue
        need(e['status']=='recorded' and e['apk_sha256']==cfg['binding']['apk_sha256'], 'status/APK')
        data,mapping,truth=[checked(files[e[k]],e[k+'_sha256']) for k in ('capture','mapping','truth')]
        validate_capture(data,allow_synthetic=True)
        sess=data['camera_session']; att=data['attempt']; fid=data['file_id']
        need(data['synthetic_only'] is True and data['contract_revision']==2 and
             data['label']==LABELS[e['group']] and data['alignment']==cfg['binding']['alignment']
             and data['device']==cfg['binding']['device'],'capture scope')
        need((sess,att,fid)==(e['camera_session'],e['attempt'],e['file_id']) and sess==data['session'],
             'runtime binding')
        need(all(sha(x.encode()) not in excluded for x in (att,sess,fid)) and
             att not in attempts and fid not in file_ids,'reused identity')
        attempts.add(att);file_ids.add(fid)
        need(sessions.setdefault(e['session_plan'],sess)==sess and owners.setdefault(sess,e['session_plan'])==e['session_plan'],
             'session reused or switched')
        expected={'m3/spec.json':'scrfd_500m_kps','m4/edgeface_xxs.json':'edgeface_xxs','m4/minifas_v2.json':'minifas_v2'}
        need(set(data['assets'])==set(expected),'model set')
        for path,model in expected.items():
            spec=data['assets'][path]; ref=approved[model]
            need(spec['id']==model and spec['onnx_sha256']==ref['converted_onnx_sha256'] and
                 spec['weight_sha256']==ref['sha256'],'model mismatch')
        version=cfg['binding']['template_version']
        need(truth['template_version']==version and all(r['template_version']==version and r['candidates']<=1 for r in data['rows']),
             'template contract')
        # Only a fixture identity may be used here. Real template commitment stays in the frozen configuration.
        template='synthetic-enrolled'
        need(set(mapping['candidates'].values())=={template} and
             truth['label']==('unknown' if e['group']=='unknown' else 'known') and
             truth['expected_template_id']==(None if e['group']=='unknown' else template),'truth binding')
        # Margin is unreachable for a single candidate. Same adapter convention as the approved comparison.
        raw_cfg=encoded(dict(schema=1,synthetic_only=True,binding=capture_binding(data),
                             candidate=dict(cfg['candidate'],margin=1.0),temporal=cfg['pad']))
        metrics=replay(files[e['capture']],raw_cfg,sha(raw_cfg),mapping,truth,cfg['observation'],
                       assets_sha256=sha(encoded(data['assets'])),allow_synthetic=True)['metrics']
        pad=replay_pad(sequence(data,allow_synthetic=True),cfg['pad'],cfg['candidate']['live'],cfg['candidate']['attack'])
        frames=metrics['frame_counts'];screen=e['group']=='screen'
        if details is not None:
            details[e['slot']]=dict(status='recorded',group=e['group'],metrics=metrics,ever_pad_live=pad['ever_live'])
        counts.update(stable_known_failure=int(e['group']=='known' and not metrics['stable_correct']),
                      live_pad_failure=int(not screen and not pad['ever_live']),
                      model_or_input_error_seen=int(any(r['outcome'] in ('MODEL_ERROR','INPUT_ERROR') for r in data['rows'])),
                      recorded=1,ever_pad_live=int(pad['ever_live']),truncated=int(metrics['truncated']),
                      ever_wrong_accept=int(metrics['ever_wrong_accept'] or (screen and frames.get('correct_accept',0)>0)),
                      unsafe=int(pad['ever_live'] if screen else metrics['ever_wrong_accept']),
                      stable_correct=int(e['group']=='known' and metrics['stable_correct']),
                      stable_unknown_rejection=int(e['group']=='unknown' and metrics['stable_unknown_rejection']),
                      known_ever_rejected=int(e['group']=='known' and frames.get('rejected',0)>0),
                      no_decision=int(sum(frames.values())==frames.get('no_decision',0)))
    return totals
