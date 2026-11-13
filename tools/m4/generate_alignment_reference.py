"""Synthetic only; locked EdgeFace reference functions, no real face data."""
from pathlib import Path
import sys,json,hashlib,numpy as np,cv2
ROOT=Path(__file__).resolve().parents[2]
upstream=ROOT/'.local/m2/upstream/edgeface/face_alignment'
sys.path.insert(0,str(upstream));sys.path.insert(0,str(upstream/'mtcnn_pytorch/src'))
from mtcnn_pytorch.src.align_trans import get_reference_facial_points
from mtcnn_pytorch.src.matlab_cp2tform import get_similarity_transform_for_cv2
out=ROOT/'app/src/test/resources/m4';out.mkdir(parents=True,exist_ok=True)
target=get_reference_facial_points(default_square=True)
image=np.fromfunction(lambda y,x,c:(x*3+y*5+c*31)%256,(128,160,3),dtype=int).astype(np.uint8)
(out/'source.rgb').write_bytes(image.tobytes());rows=[]
for index,(angle,scale,tx,ty) in enumerate([(0,1,0,0),(.2,.8,12,-5),(-.3,1.2,-8,15),(0,1,3,4)]):
 linear=scale*np.array([[np.cos(angle),-np.sin(angle)],[np.sin(angle),np.cos(angle)]])
 points=((target-[tx,ty])@np.linalg.inv(linear).T).astype(np.float32)
 matrix=get_similarity_transform_for_cv2(points.copy(),target.copy())
 rows.append(' '.join(map(str,[*points.flatten(),*matrix.flatten()])))
 (out/f'warp-{index}.rgb').write_bytes(cv2.warpAffine(image,matrix,(112,112),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT).tobytes())
(out/'reference.txt').write_text('\n'.join(rows)+'\n',encoding='utf-8')
manifest={'scope':'synthetic RGB and analytic transformed landmarks only','matrix_atol':0.0001,'pixel_max_error_limit':8,'pixel_limit_reason':'Exact bilinear versus OpenCV 1/32 quantized interpolation: up to 255*(1/64+1/64), rounded, <=8 gray levels. Separate from model numeric tolerances.','reference_sources':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [upstream/'mtcnn_pytorch/src/align_trans.py',upstream/'mtcnn_pytorch/src/matlab_cp2tform.py']},'files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file() and p.name!='manifest.json'}}
(out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
print('Generated 4 official-reference synthetic fixtures')
