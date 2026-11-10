"""Portable FP32 preprocessing reference, compared separately with pinned upstream code."""
import numpy as np

def resize_rgb(image, width, height):
    sh, sw, _ = image.shape
    # Half-pixel bilinear, replicate border, nearest integer output (ties upward).
    xx=(np.arange(width)+.5)*sw/width-.5; yy=(np.arange(height)+.5)*sh/height-.5
    xx=np.clip(xx,0,sw-1); yy=np.clip(yy,0,sh-1)
    x0=xx.astype(int);y0=yy.astype(int);x1=np.minimum(x0+1,sw-1);y1=np.minimum(y0+1,sh-1)
    wx=(xx-x0)[None,:,None];wy=(yy-y0)[:,None,None]
    out=(image[y0[:,None],x0[None,:]]*(1-wx)+image[y0[:,None],x1[None,:]]*wx)*(1-wy)+(image[y1[:,None],x0[None,:]]*(1-wx)+image[y1[:,None],x1[None,:]]*wx)*wy
    return np.clip(np.floor(out+.5),0,255).astype(np.uint8)

def crop_box(width,height,bbox,scale):
    x,y,w,h=bbox
    if w<=0 or h<=0:raise ValueError('invalid box')
    scale=min((height-1)/h,(width-1)/w,scale)
    nw,nh=w*scale,h*scale;cx,cy=x+w/2,y+h/2
    l,t,r,b=cx-nw/2,cy-nh/2,cx+nw/2,cy+nh/2
    if l<0:r-=l;l=0
    if t<0:b-=t;t=0
    if r>width-1:l-=r-width+1;r=width-1
    if b>height-1:t-=b-height+1;b=height-1
    return tuple(int(z) for z in [l,t,r,b])

def prepare(model,image,bbox=None):
    if model=='scrfd_500m_kps':
        h,w,_=image.shape;scale=min(640/w,640/h);nw,nh=int(w*scale),int(h*scale)
        out=np.zeros((640,640,3),np.uint8);out[:nh,:nw]=resize_rgb(image,nw,nh)
        return ((out.astype(np.float32)-127.5)/128).transpose(2,0,1)[None].copy()
    if model=='edgeface_xxs':
        if image.shape!=(112,112,3):raise ValueError('EdgeFace requires aligned 112x112 RGB input')
        return ((image.astype(np.float32)/255-.5)/.5).transpose(2,0,1)[None].copy()
    scale=2.7 if model=='minifas_v2' else 4.0
    l,t,r,b=crop_box(image.shape[1],image.shape[0],bbox,scale)
    out=resize_rgb(image[t:b+1,l:r+1],80,80)
    return out[:,:,::-1].astype(np.float32).transpose(2,0,1)[None].copy()

def softmax(x):
    y=np.exp(x-np.max(x,axis=-1,keepdims=True));return y/y.sum(axis=-1,keepdims=True)

def metrics(ref,out,atol=1e-4,rtol=1e-3):
    if ref.shape!=out.shape:raise ValueError('shape mismatch')
    if ref.dtype!=np.float32 or out.dtype!=np.float32:raise ValueError('dtype mismatch')
    delta=np.abs(ref-out)
    return {'max_abs':float(delta.max(initial=0)),'mean_abs':float(delta.mean()) if delta.size else 0.,'max_relative_eps_1e-6':float((delta/np.maximum(np.abs(ref),1e-6)).max(initial=0)),'all_finite':bool(np.isfinite(out).all()),'pass':bool(np.isfinite(out).all() and np.allclose(ref,out,atol=atol,rtol=rtol))}
