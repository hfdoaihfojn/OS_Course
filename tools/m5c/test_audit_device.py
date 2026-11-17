import unittest,copy,json
from pathlib import Path
from audit_device import audit
ROOT=Path(__file__).resolve().parents[2]
class AuditTest(unittest.TestCase):
 def rows(self):return json.loads((ROOT/'docs/evidence/m5c/device-20261117-181136/m5c-k1.json').read_bytes())
 def reject(self,rows):
  with self.assertRaises(ValueError):audit(rows,1)
 def test_historical_complete_trace(self):self.assertTrue(audit(self.rows(),1)['pass_audit'])
 def test_no_ack(self):self.reject([r for r in self.rows() if r['state']!='REMOTE_RELEASED'])
 def test_duplicate_terminal(self):
  r=self.rows();i=next(i for i,x in enumerate(r) if x['state']=='RESULT');r.insert(i+1,r[i].copy());self.reject(r)
 def test_old_generation_ack(self):
  r=self.rows();next(x for x in r if x['state']=='REMOTE_RELEASED')['generation']=9;self.reject(r)
 def test_false_permit_count(self):
  r=self.rows();next(x for x in r if x['state']=='RESULT')['logical_free']=0;self.reject(r)
 def test_release_before_run_start(self):
  r=self.rows();i=next(i for i,x in enumerate(r) if x['state']=='REMOTE_RELEASED');release=r.pop(i);j=next(i for i,x in enumerate(r) if x['state']=='REMOTE_RUN_START');r.insert(j,release);self.reject(r)
 def test_forged_early_release_time(self):
  r=self.rows();next(x for x in r if x['state']=='REMOTE_RELEASED')['remote_ns']=1;self.reject(r)
 def test_remote_pid_cannot_be_local_or_another_service(self):
  for state in ['REMOTE_ACCEPTED','REMOTE_RUN_START','REMOTE_RESULT','REMOTE_RELEASED','REMOTE_CLOSED']:
   for pid in [None,999999]:
    r=self.rows();e=next(x for x in r if x['state']==state);e['remote_pid']=e['pid'] if pid is None else pid
    with self.subTest(state=state,pid=pid):self.reject(r)
 def test_result_before_run_or_missing_terminal(self):
  for state in ['REMOTE_RUN_START','REMOTE_RESULT']:
   self.reject([r for r in self.rows() if r['state']!=state])
 def test_wrong_request_or_sent_binding(self):
  for field,value in [('request',999),('sent_ns',1)]:
   r=self.rows();next(x for x in r if x['state']=='REMOTE_RELEASED')[field]=value;self.reject(r)
 def test_forged_early_close_time(self):
  r=self.rows();e=next(x for x in r if x['state']=='REMOTE_CLOSED');registered=next(x for x in r if x['state']=='REMOTE_REGISTERED');e['remote_ns']=registered['remote_ns']+1;self.reject(r)
if __name__=='__main__':unittest.main()
