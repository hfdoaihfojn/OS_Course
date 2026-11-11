import unittest,json
from pathlib import Path
import numpy as np
from geometry import similarity,warp,decode
from contracts import softmax,prepare
class GeometryTests(unittest.TestCase):
 def test_transform_and_immutable(self):
  s=np.array([[20.,20],[70,20],[45,45],[25,70],[65,70]]);t=s@np.array([[0.,2.],[-2.,0.]])+[100,5];before=t.copy();m=similarity(s,t)
  np.testing.assert_allclose(np.c_[s,np.ones(5)]@m.T,t,atol=1e-9);np.testing.assert_array_equal(t,before)
 def test_mirror_not_permitted(self):
  s=np.array([[20.,20],[70,20],[45,45],[25,70],[65,70]]);t=s*[-1,1];m=similarity(s,t)
  self.assertGreater(np.linalg.det(m[:,:2]),0);self.assertGreater(np.max(abs(np.c_[s,np.ones(5)]@m.T-t)),1)
 def test_warp_translation_and_border(self):
  img=np.zeros((112,112,3),np.uint8);img[30,20]=[17,81,233];m=np.array([[1.,0,5],[0,1,7]])
  out=warp(img,m);np.testing.assert_array_equal(out[37,25],img[30,20]);self.assertEqual(int(out[:7].sum()),0)
 def test_degenerate(self):
  with self.assertRaises(ValueError):similarity(np.zeros((5,2)),np.ones((5,2)))
 def test_multiscale_threshold_nms_restore(self):
  heads=[]
  for stride in (8,16,32):
   n=640//stride;count=n*n*2;s=np.zeros(count);b=np.ones((count,4));k=np.zeros((count,10));i=(3*n+3)*2;s[i]=.5;s[i+1]=.49
   heads.append((s,b,k))
  rows=decode(heads,scale=2,original=(320,320));self.assertEqual(len(rows),3)
  for r,stride in zip(rows,(8,16,32)):
   np.testing.assert_array_equal(r[1],np.array([2,2,4,4])*stride/2);np.testing.assert_array_equal(r[2],np.ones((5,2))*3*stride/2)
  heads[0][0][(3*80+3)*2+1]=.9;self.assertEqual(len(decode(heads)),3)
 def test_boundary_and_empty(self):
  heads=[(np.zeros((640//s)**2*2),np.ones(((640//s)**2*2,4)),np.zeros(((640//s)**2*2,10))) for s in (8,16,32)]
  self.assertEqual(decode(heads),[]);heads[0][0][0]=1;np.testing.assert_array_equal(decode(heads)[0][1],[0,0,8,8])
 def test_fusion_independent_formula(self):
  a=softmax(np.array([[0.,np.log(2),0.]]));b=softmax(np.array([[np.log(2),0.,0.]]));np.testing.assert_allclose((a+b)/2,[[.375,.375,.25]])
  y,x=np.mgrid[:240,:320];im=np.stack([x%256,y%256,(x+y)%256],-1).astype(np.uint8)
  self.assertFalse(np.array_equal(prepare('minifas_v2',im,[120,80,48,60]),prepare('minifas_v1se_reference',im,[120,80,48,60])))
if __name__=='__main__':unittest.main(verbosity=2)
