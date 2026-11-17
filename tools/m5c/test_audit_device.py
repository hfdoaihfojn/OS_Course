import unittest
from audit_device import audit
class AuditTest(unittest.TestCase):
 def rows(self):
  def e(s,**kw):return dict(session='s',state=s,request=1,slot=1,generation=1,**kw)
  return [e('QUEUED'),e('DISPATCH'),e('TIMEOUT'),e('REMOTE_RELEASED'),e('PHYSICAL_RELEASED'),e('REMOTE_CLOSED',mappings=0),e('LOCAL_CLOSED'),e('UNBOUND')]
 def test_valid_timeout_then_ack(self):self.assertTrue(audit(self.rows(),1)['pass_audit'])
 def test_no_ack(self):
  with self.assertRaises(ValueError):audit([r for r in self.rows() if r['state']!='REMOTE_RELEASED'],1)
 def test_duplicate_terminal(self):
  r=self.rows();r.insert(3,r[2].copy())
  with self.assertRaises(ValueError):audit(r,1)
 def test_old_generation_ack(self):
  r=self.rows();r[3]['generation']=9
  with self.assertRaises(ValueError):audit(r,1)
 def test_false_permit_count(self):
  r=self.rows();r[2].update(logical_free=0,physical_free=0,queued=0,physical=1)
  with self.assertRaises(ValueError):audit(r,1)
if __name__=='__main__':unittest.main()
