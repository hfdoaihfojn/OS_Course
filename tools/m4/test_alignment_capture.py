import unittest,tempfile,copy
from pathlib import Path
from alignment_check import validate_capture
class CaptureTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  self.data={'synthetic_only':True,'cases':[{'index':i,'embedding':[1.0]+[0.0]*511} for i in range(4)]}
  for i in range(4):(self.root/f'm4-alignment-{i}.rgb').write_bytes(bytes(112*112*3))
 def tearDown(self):self.tmp.cleanup()
 def test_complete(self):validate_capture(self.data,self.root)
 def test_missing_case(self):
  self.data['cases'].pop()
  with self.assertRaises(AssertionError):validate_capture(self.data,self.root)
 def test_duplicate_case(self):
  self.data['cases'][3]['index']=0
  with self.assertRaises(AssertionError):validate_capture(self.data,self.root)
 def test_invalid_vector(self):
  for value in [float('nan'),float('inf'),0.0]:
   data=copy.deepcopy(self.data);data['cases'][0]['embedding'][0]=value
   with self.assertRaises(AssertionError):validate_capture(data,self.root)
 def test_short_warp(self):
  (self.root/'m4-alignment-0.rgb').write_bytes(b'')
  with self.assertRaises(AssertionError):validate_capture(self.data,self.root)
if __name__=='__main__':unittest.main()
