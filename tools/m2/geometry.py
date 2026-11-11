"""Independent synthetic-test geometry interface; no camera/business integration."""
import numpy as np
import cv2

def similarity(source,target):
 s=np.asarray(source,dtype=float);t=np.asarray(target,dtype=float)
 if s.shape!=(5,2) or t.shape!=(5,2) or not np.isfinite(s).all() or not np.isfinite(t).all():raise ValueError('five finite points required')
 a=s-s.mean(0);b=t-t.mean(0)
 if np.linalg.matrix_rank(a)<2:raise ValueError('degenerate points')
 u,v,w=np.linalg.svd(a.T@b);fix=np.eye(2);fix[-1,-1]=np.linalg.det(u@w)
 rotation=u@fix@w;scale=np.trace(np.diag(v)@fix)/(a*a).sum()
 linear=scale*rotation;translation=t.mean(0)-s.mean(0)@linear
 return np.column_stack((linear.T,translation))

def warp(image,matrix):
 return cv2.warpAffine(image,matrix,(112,112),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT,borderValue=0)

def decode(heads,size=640,threshold=.5,nms=.4,scale=1.,original=(640,640)):
 rows=[]
 if scale<=0:raise ValueError('invalid scale')
 for stride,(scores,boxes,points) in zip((8,16,32),heads):
  n=size//stride
  if scores.size!=n*n*2 or boxes.shape!=(n*n*2,4) or points.shape!=(n*n*2,10):raise ValueError('head shape')
  for i in np.flatnonzero(scores.reshape(-1)>=threshold):
   x=(i//2%n)*stride;y=(i//2//n)*stride
   d=boxes[i]*stride;k=points[i].reshape(5,2)*stride+[x,y]
   box=np.array([x-d[0],y-d[1],x+d[2],y+d[3]])/scale
   box[[0,2]]=np.clip(box[[0,2]],0,original[1]-1);box[[1,3]]=np.clip(box[[1,3]],0,original[0]-1)
   rows.append((float(scores.reshape(-1)[i]),box,k/scale))
 rows.sort(key=lambda r:-r[0]);kept=[]
 for row in rows:
  b=row[1];reject=False
  for prev in kept:
   a=prev[1];wh=np.maximum(0,np.minimum(a[2:],b[2:])-np.maximum(a[:2],b[:2])+1);inter=wh.prod();union=np.prod(a[2:]-a[:2]+1)+np.prod(b[2:]-b[:2]+1)-inter
   if inter/union>nms:reject=True;break
  if not reject:kept.append(row)
 return kept
