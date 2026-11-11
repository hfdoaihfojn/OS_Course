import unittest,tempfile,hashlib,json
from pathlib import Path
import numpy as np
from geometry import decode
from artifact_guard import publish,verify
ROOT=Path(__file__).resolve().parents[2]
class CloseoutTests(unittest.TestCase):
 def heads(self):return [(np.zeros((640//s)**2*2),np.ones(((640//s)**2*2,4)),np.zeros(((640//s)**2*2,10))) for s in (8,16,32)]
 def test_saved_model_outputs(self):
  with np.load(ROOT/'docs/evidence/m2/desktop-20261111-094627/desktop-raw-outputs.npz') as data:
   for case in ('zero','seeded','image'):
    for kind in ('reference','ort'):
     with self.subTest(case=case,kind=kind):
      outputs=[data[f'scrfd_500m_kps__{case}__{kind}_{i}'] for i in range(9)]
      heads=[(outputs[i],outputs[i+3],outputs[i+6]) for i in range(3)]
      self.assertLess(max(float(h[0].max()) for h in heads),.5);self.assertEqual(decode(heads),[])
 def test_outside_nms(self):
  # Same clipped box, but distinct raw boxes have IoU 11/111 < .4.
  h=self.heads();h[0][0][:2]=[.9,.8];h[0][1][0]=[100/8,10/8,10/8,10/8];h[0][1][1]=[0,10/8,10/8,10/8]
  rows=decode(h);self.assertEqual(len(rows),2)
  import importlib.util
  p=ROOT/'.local/m2/upstream/insightface/detection/scrfd/tools/scrfd.py';spec=importlib.util.spec_from_file_location('official',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
  obj=object.__new__(m.SCRFD);obj.nms_thresh=.4
  self.assertEqual(len(obj.nms(np.array([[*r[1],r[0]] for r in rows]))),2)
  self.assertEqual(len(obj.nms(np.array([[0,0,10,10,.9],[0,0,10,10,.8]]))),1)
 def test_degenerate_candidate_skipped(self):
  h=self.heads();h[0][0][0]=.9;h[0][1][0]=[-2,1,1,1];self.assertEqual(decode(h),[])
 def test_missing_hash_preserves_artifact(self):self.exercise(None,False)
 def test_mismatch_preserves_artifact(self):self.exercise('0'*64,False)
 def test_success_publishes(self):self.exercise(hashlib.sha256(b'new').hexdigest(),True)
 def exercise(self,expected,success):
  with tempfile.TemporaryDirectory() as folder:
   p=Path(folder)/'approved.onnx';p.write_bytes(b'approved')
   if success:publish(p,expected,lambda q:q.write_bytes(b'new'))
   else:
    with self.assertRaises(ValueError):publish(p,expected,lambda q:q.write_bytes(b'new'))
   self.assertEqual(p.read_bytes(),b'new' if success else b'approved');self.assertEqual(list(Path(folder).iterdir()),[p])
 def test_writer_failure_preserves(self):
  with tempfile.TemporaryDirectory() as folder:
   p=Path(folder)/'approved.onnx';p.write_bytes(b'approved')
   def fail(q):q.write_bytes(b'partial');raise RuntimeError('conversion failed')
   with self.assertRaises(RuntimeError):publish(p,'0'*64,fail)
   self.assertEqual(p.read_bytes(),b'approved');self.assertEqual(list(Path(folder).iterdir()),[p])
 def test_reference_tamper(self):
  with tempfile.TemporaryDirectory() as folder:
   p=Path(folder)/'reference.npz';p.write_bytes(b'original');expected=hashlib.sha256(p.read_bytes()).hexdigest();verify(p,expected);p.write_bytes(b'changed')
   with self.assertRaises(ValueError):verify(p,expected)
if __name__=='__main__':unittest.main(verbosity=2)
