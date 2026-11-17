import unittest,tempfile,json,uuid,copy
from pathlib import Path
from calibrate_sequences import compare,sha,encoded,ROOT

def fixture(base):
 plan_raw=(ROOT/'docs/models/m4-calibration-candidates-approved.json').read_bytes()
 source=json.loads((ROOT/'docs/evidence/m4/storage-device-20261116-190344/synthetic-capture.json').read_bytes())
 pre=dict(plan_sha256=sha(plan_raw),synthetic_only=True,split='calibration',excluded_sessions=['old-development-session'],excluded_source_groups=['dev-photo-A'],enrollment_reference='synthetic-enrollment-only',enrollment_session='synthetic-enrollment-session',slots=[])
 entries=[];template=str(uuid.uuid4())
 for group,label,participant,consent in [('known','live-self-unassigned-split','self','user-self-score-consent-20261114'),('unknown','live-unknown-unassigned-split','participant-02','participant-score-consent-20261114'),('screen','screen-static-self-unassigned-split','self','user-screen-photo-consent-20261114')]:
  session=str(uuid.uuid4());alias=str(uuid.uuid4())
  for i in range(10):
   key=f'{group}-{i}';d=copy.deepcopy(source);attempt=str(uuid.uuid4())
   d.update(session=session,camera_session=session,attempt=attempt,file_id=str(uuid.uuid4()),participant=participant,label=label,consent_reference=consent,synthetic_only=True,stop_reason='WINDOW_COMPLETE',capture_end_ms=15000,end_time_basis='capture-stop-relative')
   row=copy.deepcopy(d['rows'][0]);d['rows']=[]
   for frame,t in enumerate(range(0,15001,500)):
    r={**row,'frame_id':frame,'time_ms':t,'epoch':1,'target':1,'template_version':8,'outcome':'MODEL_RESULT','pad':.01 if group=='screen' else .999,'cosine':.1 if group=='unknown' else .8,'gap':None,'candidates':1,'config_version':'unconfigured','top_candidate':alias};d['rows'].append(r)
   mapping=dict(schema='m4-candidate-map-v1',camera_session=session,candidates={alias:template})
   truth=dict(camera_session=session,attempt=attempt,template_version=8,label='unknown' if group=='unknown' else 'known',expected_template_id=None if group=='unknown' else template,enrollment_reference=pre['enrollment_reference'],enrollment_session=pre['enrollment_session'])
   entry={'id':key}
   for kind,value in [('capture',d),('mapping',mapping),('truth',truth)]:
    raw=encoded(value);name=key+'-'+kind+'.json';(base/name).write_bytes(raw);entry[kind]=name;entry[kind+'_sha256']=sha(raw)
   entries.append(entry)
   slot={k:d[k] for k in ('participant','consent_reference','device','date','alignment')};slot.update(id=key,group=group,purpose=label,medium='screen_static' if group=='screen' else 'live',source_group='cal-'+group);pre['slots'].append(slot)
 pre_raw=encoded(pre);bundle=dict(synthetic_only=True,preassignment_sha256=sha(pre_raw),entries=entries)
 return bundle,plan_raw,pre_raw

class SequenceCalibrationTest(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.base=Path(self.temp.name);self.b,self.plan,self.pre=fixture(self.base)
 def tearDown(self):self.temp.cleanup()
 def runcompare(self):return compare(self.b,self.base,self.plan,sha(self.plan),self.pre,sha(self.pre),allow_synthetic=True)
 def mutate(self,index,kind,change):
  e=self.b['entries'][index];p=self.base/e[kind];d=json.loads(p.read_bytes());change(d);raw=encoded(d);p.write_bytes(raw);e[kind+'_sha256']=sha(raw)
 def test_full_54_candidate_comparison(self):
  r=self.runcompare();self.assertEqual(54,len(r['ranked']));self.assertEqual(30,len(r['candidate_frame_counts'][0]['presentation_metrics']));self.assertIn('time_to_stable_correct_ms',r['candidate_frame_counts'][0]['presentation_metrics'][0]['metrics']);self.assertFalse(r['production_approved']);self.assertFalse(r['margin_calibrated']);self.assertEqual({'known':10,'unknown':10,'screen':10},r['ranked'][0]['groups'])
 def test_unknown_early_accept_not_erased(self):
  self.mutate(10,'capture',lambda d:[r.update(cosine=.99) for r in d['rows'][:5]])
  r=self.runcompare();self.assertTrue(all(x['unsafe_attempts']==1 for x in r['ranked']))
 def test_missing_attempt_and_plan_freeze_rejected(self):
  self.b['entries'].pop()
  with self.assertRaises(ValueError):self.runcompare()
  with self.assertRaises(ValueError):compare(self.b,self.base,self.plan,'0'*64,self.pre,sha(self.pre),allow_synthetic=True)
 def test_multi_candidate_and_model_hash_rejected(self):
  self.mutate(0,'capture',lambda d:d['rows'][0].update(candidates=2,gap=.2))
  with self.assertRaises(ValueError):self.runcompare()
  self.b,self.plan,self.pre=fixture(self.base)
  self.mutate(0,'capture',lambda d:d['assets']['m4/edgeface_xxs.json'].update(onnx_sha256='0'*64))
  with self.assertRaises(ValueError):self.runcompare()
 def test_metadata_and_cross_split_rejected(self):
  self.mutate(0,'capture',lambda d:d.update(device='different'))
  with self.assertRaises(ValueError):self.runcompare()
  self.b,self.plan,self.pre=fixture(self.base);p=json.loads(self.pre);p['slots'][0]['source_group']='dev-photo-A';self.pre=encoded(p);self.b['preassignment_sha256']=sha(self.pre)
  with self.assertRaises(ValueError):self.runcompare()
 def test_path_and_enrollment_provenance_rejected(self):
  self.b['entries'][0]['capture']='../private.json'
  with self.assertRaises(ValueError):self.runcompare()
  self.b,self.plan,self.pre=fixture(self.base)
  self.mutate(0,'truth',lambda d:d.update(enrollment_session=d['camera_session']))
  with self.assertRaises(ValueError):self.runcompare()
 def test_truncation_and_no_face_remain(self):
  self.mutate(0,'capture',lambda d:d.update(rows=[],capture_end_ms=100,stop_reason='PAGE_STOP'))
  r=self.runcompare();self.assertTrue(all(x['truncated_attempts']==1 and x['no_decision_attempts']==1 and x['groups']['known']==10 for x in r['ranked']))

 def test_real_requires_complete_development_exclusions(self):
  p=json.loads(self.pre);p['synthetic_only']=False;self.pre=encoded(p);self.b['synthetic_only']=False;self.b['preassignment_sha256']=sha(self.pre)
  with self.assertRaisesRegex(ValueError,'development exclusion inventory incomplete'):self.runcompare()

 def test_missing_enrollment_session_needs_explicit_attestation(self):
  p=json.loads(self.pre);p['enrollment_session']=None;self.pre=encoded(p);self.b['preassignment_sha256']=sha(self.pre)
  with self.assertRaisesRegex(ValueError,'attestation required'):self.runcompare()
 def test_attested_enrollment_never_claims_machine_verified_history(self):
  p=json.loads(self.pre);p['enrollment_session']=None;p['enrollment_attestation']={'kind':'user-confirmation-camera-session-unrecorded','reference':'synthetic-attestation','unchanged_template':True,'registered_before_queries':True};self.pre=encoded(p);self.b['preassignment_sha256']=sha(self.pre)
  for i in range(30):self.mutate(i,'truth',lambda d:d.update(enrollment_session=None))
  r=self.runcompare();self.assertFalse(r['enrollment_camera_session_recorded']);self.assertFalse(r['enrollment_chronology_machine_verified']);self.assertFalse(r['production_approved'])

 def test_semantically_equal_reformat_is_not_approved_bytes(self):
  self.plan=encoded(json.loads(self.plan))
  with self.assertRaisesRegex(ValueError,'approved candidate artifact'):self.runcompare()
