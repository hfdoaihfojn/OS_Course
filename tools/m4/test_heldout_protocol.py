import json
import unittest
import uuid
from pathlib import Path

from heldout_protocol import FOLDER, ROOT, LABELS, checked, encoded, load_protocol, sha, synthetic_report


class HeldoutFreezeTest(unittest.TestCase):
    def setUp(self):
        self.pin=(FOLDER/'protocol.sha256').read_text().split()[0]
        self.protocol,self.cfg,_=load_protocol(self.pin)
        self.entries=[dict(s,status='unexecuted',reason='fixture only') for s in self.protocol['slots']]
        self.files={}
        self.source=json.loads((ROOT/'docs/evidence/m4/storage-device-20261116-190344/synthetic-capture.json').read_bytes())

    def record(self,index,cosines,stop=15000):
        e=self.entries[index]
        g=e['group']
        session=str(uuid.uuid5(uuid.NAMESPACE_URL,e['session_plan']))
        attempt=str(uuid.uuid4());fid=str(uuid.uuid4());alias=str(uuid.uuid4())
        data=dict(self.source,session=session,camera_session=session,attempt=attempt,file_id=fid,
                  label=LABELS[g],device=self.cfg['binding']['device'],capture_end_ms=stop,
                  end_time_basis='capture-stop-relative',stop_reason='WINDOW_COMPLETE' if stop>=15000 else 'PAGE_STOP')
        data['participant']='participant-02' if g=='unknown' else 'self'
        data['consent_reference']={'known':'user-self-score-consent-20261114','unknown':'participant-score-consent-20261114',
                                   'screen':'user-screen-photo-consent-20261114'}[g]
        data['rows']=[dict(self.source['rows'][0],frame_id=i,time_ms=i*500,epoch=1,target=1,
                          template_version=8,candidates=1,cosine=v,gap=None,pad=.99,outcome='MODEL_RESULT',
                          top_candidate=alias,config_version='unconfigured') for i,v in enumerate(cosines)]
        mapping=dict(schema='m4-candidate-map-v1',camera_session=session,candidates={alias:'synthetic-enrolled'})
        truth=dict(camera_session=session,attempt=attempt,template_version=8,label='unknown' if g=='unknown' else 'known',
                   expected_template_id=None if g=='unknown' else 'synthetic-enrolled')
        e.update(status='recorded',camera_session=session,attempt=attempt,file_id=fid,apk_sha256=self.cfg['binding']['apk_sha256'])
        for k,value in [('capture',data),('mapping',mapping),('truth',truth)]:
            e[k]=e['slot']+'.'+k
            self.files[e[k]]=encoded(value);e[k+'_sha256']=sha(self.files[e[k]])
        return e

    def run_report(self):
        raw=encoded(dict(entries=self.entries,protocol_sha256=self.pin,synthetic_only=True))
        return synthetic_report(self.pin,raw,sha(raw),self.files)

    def mutate(self,e,k,change):
        d=json.loads(self.files[e[k]]);change(d);self.files[e[k]]=encoded(d);e[k+'_sha256']=sha(self.files[e[k]])

    def test_unique_selection_and_full_roster(self):
        self.assertEqual(self.cfg['candidate'],dict(identity_threshold=.5,live=.95,attack=.2))
        self.assertEqual(self.cfg['candidate_sha256'],sha(encoded(self.cfg['candidate'])))
        self.assertFalse(self.cfg['business_load'] or self.cfg['secure_enrollment'])
        self.assertEqual([r['unexecuted'] for r in self.run_report().values()],[30]*3)

    def test_failed_truncated_and_unsafe_are_distinct(self):
        self.record(30,[.9]*6+[.1]*25)
        self.record(60,[.8]*5,2500)
        self.record(0,[],100)
        self.entries[1].update(status='failed',reason='save exception')
        self.entries[2].update(status='start_unknown',reason='start not witnessed')
        out=self.run_report()
        self.assertEqual((out['unknown']['unsafe'],out['unknown']['stable_unknown_rejection']),(1,1))
        self.assertEqual((out['screen']['unsafe'],out['screen']['truncated']),(1,1))
        self.assertEqual(tuple(out['known'][k] for k in ['no_decision','truncated','failed','start_unknown','unexecuted']),(1,1,1,1,27))

    def test_ninety_presentations(self):
        for i in range(90):
            self.record(i,[.8 if i<30 else .1]*31)
        totals=self.run_report()
        self.assertTrue(all(c['recorded']==30 for c in totals.values()))
        self.assertEqual(30,totals['known']['stable_correct'])
        self.assertEqual(30,totals['unknown']['stable_unknown_rejection'])
        self.assertEqual(30,totals['screen']['unsafe'])

    def test_wrong_apk_and_real_provenance(self):
        e=self.record(0,[.9]*4);e['apk_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'APK'):self.run_report()
        e['apk_sha256']=self.cfg['binding']['apk_sha256']
        self.mutate(e,'capture',lambda d:d.update(synthetic_only=False))
        with self.assertRaisesRegex(ValueError,'scope'):self.run_report()

    def test_duplicate_and_missing(self):
        last=self.entries.pop()
        with self.assertRaisesRegex(ValueError,'slot'):self.run_report()
        self.entries.append(self.entries[0])
        with self.assertRaisesRegex(ValueError,'slot'):self.run_report()

    def test_sha_model_and_template(self):
        e=self.record(0,[.8]*4)
        e['capture_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'SHA'):self.run_report()
        self.mutate(e,'capture',lambda d:d['rows'][0].update(template_version=7))
        with self.assertRaisesRegex(ValueError,'template'):self.run_report()
        self.mutate(e,'capture',lambda d:d['assets']['m3/spec.json'].update(onnx_sha256='0'*64))
        with self.assertRaisesRegex(ValueError,'model'):self.run_report()
        with self.assertRaisesRegex(ValueError,'SHA'):load_protocol('0'*64)

    def test_runtime_session_binding_and_collision(self):
        e=self.record(0,[.8]*4);self.record(5,[.8]*4)
        self.entries[5]['camera_session']=e['camera_session']
        with self.assertRaisesRegex(ValueError,'runtime'):self.run_report()
        self.mutate(self.entries[5],'capture',lambda d:d.update(session=e['camera_session'],camera_session=e['camera_session']))
        with self.assertRaisesRegex(ValueError,'session reused'):self.run_report()

    def test_old_session_rejected(self):
        # Historical development ID is already present in public evidence; no private data are needed.
        archive=ROOT/'docs/evidence/m4/development-batch-20261116/self-group-check.json'
        session=json.loads(archive.read_bytes())['files'][0]['session']
        e=self.record(0,[]);e['camera_session']=session
        self.mutate(e,'capture',lambda d:d.update(session=session,camera_session=session))
        with self.assertRaisesRegex(ValueError,'reused identity'):self.run_report()
