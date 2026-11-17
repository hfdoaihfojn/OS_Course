import unittest,json,copy
from pathlib import Path
from audit_device import audit_boundary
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
if __name__=='__main__':unittest.main()
