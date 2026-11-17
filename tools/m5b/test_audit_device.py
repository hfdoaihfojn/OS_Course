import unittest,json,copy
from pathlib import Path
from audit_device import audit_boundary, audit_v2_rejection_release
ROOT=Path(__file__).resolve().parents[2]
class BoundaryAuditTest(unittest.TestCase):
 def setUp(self):self.rows=json.loads((ROOT/'docs/evidence/m5b/split-20261117-164732/m5b-boundary.json').read_text())
 def test_original(self):self.assertTrue(audit_boundary(self.rows)['busy_no_release'])
 def test_missing_each_rejection(self):
  for rid,state in [(0,'REGISTER_REJECTED'),(1,'STALE_SLOT'),(2,'REJECTED'),(3,'REJECTED'),(4,'REJECTED'),(6,'NOT_ACCEPTED')]:
   with self.subTest(rid=rid),self.assertRaises(ValueError):audit_boundary([x for x in self.rows if not(x['request']==rid and x['state']==state)])
 def test_illegal_release(self):
  for rid in [1,6]:
   rows=copy.deepcopy(self.rows);e=next(x.copy() for x in rows if x['request']==5 and x['state']=='RELEASED');e['request']=rid;rows.append(e)
   with self.subTest(rid=rid),self.assertRaises(ValueError):audit_boundary(rows)
 def test_early_close(self):
  rows=copy.deepcopy(self.rows)
  for x in rows:
   if x['state']=='CLOSED':x['event_ns']=0
  with self.assertRaises(ValueError):audit_boundary(rows)
class V2ProofAuditTest(unittest.TestCase):
 def setUp(self):self.rows=json.loads((ROOT/'docs/evidence/m5b/device-20261117-173208/m5b-cleanup-rejected.json').read_text())
 def test_actual_v2(self):self.assertTrue(audit_v2_rejection_release(self.rows,2)['pass_audit'])
 def test_v1_not_proof(self):
  with self.assertRaises(ValueError):audit_v2_rejection_release(self.rows,1)
  for r in self.rows:
   if r['state']=='REGISTER_REJECTED_RELEASED':r['state']='REGISTER_REJECTED'
  with self.assertRaises(ValueError):audit_v2_rejection_release(self.rows,2)
 def test_bad_proofs(self):
  for field,value in [('generation',2),('request',1),('mappings',1),('pid',25814),('event_ns',10**18)]:
   rows=copy.deepcopy(self.rows);p=next(r for r in rows if r['state']=='REGISTER_REJECTED_RELEASED');p[field]=value
   with self.subTest(field=field),self.assertRaises(ValueError):audit_v2_rejection_release(rows,2)
 def test_duplicate_or_accepted_proof(self):
  for state in ['REGISTER_REJECTED_RELEASED','REGISTERED']:
   rows=copy.deepcopy(self.rows);p=next(r.copy() for r in rows if r['state']=='REGISTER_REJECTED_RELEASED');p['state']=state;rows.append(p)
   with self.subTest(state=state),self.assertRaises(ValueError):audit_v2_rejection_release(rows,2)
if __name__=='__main__':unittest.main()

