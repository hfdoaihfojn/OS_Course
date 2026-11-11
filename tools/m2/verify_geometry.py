"""Analytic synthetic checks against pinned upstream geometry; no face accuracy claim."""
import importlib.util,json,datetime,hashlib
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
def load(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
scrpath=ROOT/'.local/m2/upstream/insightface/detection/scrfd/tools/scrfd.py'
alignpath=ROOT/'.local/m2/upstream/edgeface/face_alignment/mtcnn_pytorch/src/matlab_cp2tform.py'
scr=load('scrfd_reference',scrpath);align=load('alignment_reference',alignpath)
checks=[]
def check(name,actual,expected):
 error=float(np.max(np.abs(actual-expected),initial=0));ok=bool(np.allclose(actual,expected,atol=1e-9,rtol=1e-9));checks.append({'name':name,'max_abs':error,'pass':ok});assert ok,name
points=np.array([[16.,24.],[0.,0.]])
check('distance_box_stride8',scr.distance2bbox(points,np.array([[1,2,3,4],[0,0,1,1]])*8),np.array([[8,8,40,56],[0,0,8,8]]))
check('five_keypoints_stride8',scr.distance2kps(points,np.tile(np.arange(10),(2,1))*8),np.array([[16,32,32,48,48,64,64,80,80,96],[0,8,16,24,32,40,48,56,64,72]]))
check('empty_boxes',scr.distance2bbox(np.empty((0,2)),np.empty((0,4))),np.empty((0,4)))
obj=object.__new__(scr.SCRFD);obj.nms_thresh=.4
check('nms_duplicate_and_separate',np.array(obj.nms(np.array([[0,0,20,20,.9],[0,0,20,20,.8],[50,50,60,60,.7]]))),np.array([0,2]))
src=np.array([[20.,20.],[70.,20.],[45.,45.],[25.,70.],[65.,70.]])
for name,angle,scale,shift in [('identity',0,1,[0,0]),('translation',0,1,[13,-7]),('rotate_scale',.3,1.7,[5,9])]:
 rot=np.array([[np.cos(angle),-np.sin(angle)],[np.sin(angle),np.cos(angle)]])*scale
 dst=src@rot.T+shift
 transform,inverse=align.get_similarity_transform(src.copy(),dst.copy())
 check('alignment_'+name,align.tformfwd(transform,src),dst)
 check('inverse_'+name,align.tformfwd(inverse,dst),src)
report={'executed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'scope':'desktop upstream analytic geometry only; not Android implementation, image warp, real face detection or full alignment validation','atol':1e-9,'rtol':1e-9,'sources':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [scrpath,alignpath]},'checks':checks,'all_pass':all(c['pass'] for c in checks)}
out=ROOT/'docs/evidence/m2/geometry-20261111.json';out.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))

