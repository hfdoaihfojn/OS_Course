"""Draw a procedural test pattern; contains no photographs or participant data."""
import numpy as np
import cv2


def pattern():
    height, width = 240, 320
    yy, xx = np.indices((height, width))
    x = (xx - 155) / 63
    y = (yy - 116) / 83
    image = np.full((height, width, 3), (135, 153, 167), np.uint8)
    mask = x*x + y*y < 1
    depth = np.sqrt(np.maximum(0, 1 - x*x - y*y))
    shade = 52*depth - 12*x + 10*np.exp(-x*x*160 - y*y*6)
    for eye in (-.40, .40):
        shade -= 32*np.exp(-(x-eye)**2*25 - (y+.19)**2*100)
    for c, color in enumerate((162, 119, 93)):
        image[:,:,c][mask] = np.clip(color+shade[mask], 0, 255).astype(np.uint8)
    def oval(center, axes, color, angle=0):
        cv2.ellipse(image, center, axes, angle, 0, 360, color, -1, cv2.LINE_AA)
    for cx in (131,179):
        oval((cx,101),(11,5),(100,66,56))
        oval((cx,101),(10,4),(230,219,207))
        oval((cx,101),(4,4),(63,51,43))
        oval((cx,101),(2,3),(29,24,20))
        oval((cx-1,100),(1,1),(242,242,238))
        oval((cx,89),(13,2),(85,59,47),-4 if cx==131 else 4)
    oval((155,131),(9,5),(177,127,101))
    for cx in (149,161): oval((cx,133),(3,1),(107,73,61))
    oval((155,154),(15,4),(161,93,83))
    oval((155,153),(14,1),(95,54,49))
    return image

from pathlib import Path
import sys,json,hashlib,gzip,unittest
import onnxruntime as ort
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/m2'))
sys.path.insert(0,str(ROOT/'tools/m4'))
from contracts import prepare
from geometry import decode
from exact_alignment_reference import align

class CameraFixtureTest(unittest.TestCase):
    def test_detection_driven_chain(self):
        assets=ROOT/'.local/m3/assets'
        lock=json.loads((ROOT/'docs/models/model-lock.json').read_bytes())
        rgb=pattern()
        saved=ROOT/'app/src/androidTestCameraLab/assets/m5c/pattern.rgb.gz'
        self.assertEqual(gzip.decompress(saved.read_bytes()),rgb.tobytes())
        sessions={}
        for model,relative in [('scrfd_500m_kps','m3/scrfd'),('edgeface_xxs','m4/edgeface_xxs'),('minifas_v2','m4/minifas_v2')]:
            p=(assets/relative).with_suffix('.onnx')
            expected=next(m['converted_onnx_sha256'] for m in lock['models'] if m['id']==model)
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),expected)
            opt=ort.SessionOptions();opt.intra_op_num_threads=1;opt.inter_op_num_threads=1
            sessions[model]=ort.InferenceSession(str(p),opt,providers=['CPUExecutionProvider'])
        def run(model,src,box=None):
            s=sessions[model]
            return s.run(None,{s.get_inputs()[0].name:prepare(model,src,box)})
        for name,img,count in [('drawn',rgb,1),('blank',np.zeros_like(rgb),0),('pair',np.tile(rgb,(1,2,1)),2)]:
            with self.subTest(name=name):
                h,w=img.shape[:2]
                raw=run('scrfd_500m_kps',img)
                found=decode(list(zip(raw[:3],raw[3:6],raw[6:])),scale=min(640/w,640/h),original=(w,h))
                self.assertEqual(len(found),count)
                if count!=1:continue
                _,box,points=found[0]
                x,y,r,b=box.astype(int).clip([0,0,0,0],[w-1,h-1,w-1,h-1])
                self.assertGreaterEqual(min(r-x,b-y),20)
                logits=run('minifas_v2',img,(x,y,r-x,b-y))[0]
                feature=run('edgeface_xxs',align(img,points))[0]
                self.assertEqual((logits.size,feature.size),(3,512))
                self.assertTrue(np.isfinite(logits).all() and np.isfinite(feature).all())
                print('procedural RGB, real SCRFD box/five points, 11 finite outputs; SHA',hashlib.sha256(img.tobytes()).hexdigest())

if __name__=='__main__':unittest.main()
