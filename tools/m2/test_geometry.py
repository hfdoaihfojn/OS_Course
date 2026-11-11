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
class ExtendedGeometryTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  import importlib.util
  root=Path(__file__).resolve().parents[2]/'.local/m2/upstream'
  def load(name,path):
   spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
  cls.align=load('official_align',root/'edgeface/face_alignment/mtcnn_pytorch/src/matlab_cp2tform.py')
  cls.scr=load('official_scr',root/'insightface/detection/scrfd/tools/scrfd.py')
 def test_noninteger_similarity_and_warp_official(self):
  # Compare independently fitted matrices; both image samplers use OpenCV.
  import cv2
  source=np.array([[20.,20],[70,20],[45,45],[25,70],[65,70]])
  yy,xx=np.mgrid[:112,:112];image=np.stack([xx%256,yy%256,(xx+yy)%256],-1).astype(np.uint8)
  for angle,scale in [(.17,.83),(-.43,1.21),(.61,.71)]:
   with self.subTest(angle=angle,scale=scale):
    linear=scale*np.array([[np.cos(angle),-np.sin(angle)],[np.sin(angle),np.cos(angle)]])
    target=source@linear.T+[9.25,13.75];saved=target.copy()
    actual=similarity(source,target);reference=self.align.get_similarity_transform_for_cv2(source.copy(),target.copy(),reflective=False)
    np.testing.assert_allclose(actual,reference,atol=1e-9,rtol=1e-9);np.testing.assert_array_equal(target,saved)
    expected=cv2.warpAffine(image,reference,(112,112),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)
    self.assertLessEqual(int(np.abs(warp(image,actual).astype(int)-expected.astype(int)).max()),1)
 def test_warp_bilinear_analytic(self):
  yy,xx=np.mgrid[:112,:112];image=np.stack([xx,yy,xx+yy],-1).astype(np.uint8)
  result=warp(image,np.array([[1.,0,.5],[0,1,.5]]))
  # Inverse maps target(40,30) to source(39.5,29.5); rounding <=1 intensity.
  np.testing.assert_allclose(result[30,40],[39.5,29.5,69.],atol=1,rtol=0)
 def test_decode_official_reference(self):
  rng=np.random.default_rng(42);heads=[];expected=[]
  for stride in (8,16,32):
   n=640//stride;count=n*n*2;s=np.zeros(count);b=np.ones((count,4));k=np.zeros((count,10));idx=(5*n+5)*2;s[idx]=.7+stride/1000;b[idx]=rng.uniform(.2,1,4);k[idx]=rng.uniform(-1,1,10)
   center=np.array([[5*stride,5*stride]])
   expected.append((s[idx],self.scr.distance2bbox(center,b[idx:idx+1]*stride)[0]/1.3,self.scr.distance2kps(center,k[idx:idx+1]*stride).reshape(5,2)/1.3));heads.append((s,b,k))
  expected.sort(key=lambda x:-x[0]);actual=decode(heads,scale=1.3,original=(493,493));self.assertEqual(len(actual),3)
  for a,e in zip(actual,expected):
   self.assertEqual(a[0],e[0]);np.testing.assert_allclose(a[1],e[1]);np.testing.assert_allclose(a[2],e[2])
 def test_nms_official(self):
  heads=[(np.zeros((640//s)**2*2),np.ones(((640//s)**2*2,4)),np.zeros(((640//s)**2*2,10))) for s in (8,16,32)]
  heads[0][0][0:2]=[.8,.9];obj=object.__new__(self.scr.SCRFD);obj.nms_thresh=.4
  self.assertEqual(obj.nms(np.array([[0,0,8,8,.8],[0,0,8,8,.9]])),[1]);self.assertEqual(decode(heads)[0][0],.9)
 def test_invalid_points_and_warp(self):
  source=np.array([[20.,20],[70,20],[45,45],[25,70],[65,70]])
  for target in [np.zeros((5,2)),np.full((5,2),np.nan),np.ones((4,2))]:
   with self.subTest(target=target.shape),self.assertRaises(ValueError):similarity(source,target)
  for matrix in [np.zeros((2,3)),np.full((2,3),np.inf),np.eye(3)]:
   with self.subTest(matrix=matrix.shape),self.assertRaises(ValueError):warp(np.zeros((112,112,3),np.uint8),matrix)
 def test_invalid_decode(self):
  def heads():return [(np.zeros((640//s)**2*2),np.ones(((640//s)**2*2,4)),np.zeros(((640//s)**2*2,10))) for s in (8,16,32)]
  for kwargs in [{'scale':float('nan')},{'scale':0},{'size':641},{'threshold':-1},{'nms':2},{'original':(0,640)}]:
   with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):decode(heads(),**kwargs)
  with self.assertRaises(ValueError):decode(heads()[:2])
  for component,value in [(0,np.nan),(0,2),(1,-1),(2,np.inf)]:
   h=heads();h[0][component].flat[0]=value
   with self.subTest(component=component,value=value),self.assertRaises(ValueError):decode(h)
if __name__=='__main__':unittest.main(verbosity=2)

