"""Independent least-squares + vectorized inverse warp for approved project alignment B."""
import numpy as np,json,hashlib,argparse
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def align(rgb,points):
 target=np.array([38.29459953,51.69630051,73.53179932,51.50139999,56.02519989,71.73660278,41.54930115,92.3655014,70.72990036,92.20410156]).reshape(5,2)
 points=np.asarray(points,dtype=np.float32).astype(np.float64).reshape(5,2)
 design=np.zeros((10,4));design[0::2,0]=points[:,0];design[0::2,1]=-points[:,1];design[0::2,2]=1
 design[1::2,0]=points[:,1];design[1::2,1]=points[:,0];design[1::2,3]=1
 a,b,tx,ty=np.linalg.lstsq(design,target.reshape(-1),rcond=None)[0]
 yy,xx=np.mgrid[:112,:112];den=a*a+b*b
 sx=(a*(xx-tx)+b*(yy-ty))/den;sy=(-b*(xx-tx)+a*(yy-ty))/den
 x=np.floor(sx).astype(int);y=np.floor(sy).astype(int);wx=sx-x;wy=sy-y
 output=np.zeros((112,112,3),np.float64)
 for dx,dy,weight in [(0,0,(1-wx)*(1-wy)),(1,0,wx*(1-wy)),(0,1,(1-wx)*wy),(1,1,wx*wy)]:
  valid=(x+dx>=0)&(x+dx<rgb.shape[1])&(y+dy>=0)&(y+dy<rgb.shape[0]);output[valid]+=rgb[(y+dy)[valid],(x+dx)[valid]]*weight[valid,None]
 return np.floor(output+.5).clip(0,255).astype(np.uint8)
def main():
 p=argparse.ArgumentParser();p.add_argument('capture',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 fixture=ROOT/'app/src/test/resources/m4';rgb=np.frombuffer((fixture/'source.rgb').read_bytes(),np.uint8).reshape(128,160,3)
 rows=(fixture/'reference.txt').read_text().strip().splitlines();index=json.loads((a.capture/'evidence-sha256.json').read_text());results=[]
 for i,row in enumerate(rows):
  source=a.capture/f'm4-alignment-{i}.rgb';actual=source.read_bytes();assert hashlib.sha256(actual).hexdigest()==index[source.name]
  expected=align(rgb,np.array(row.split()[:10],dtype=np.float32));difference=np.abs(expected.astype(int)-np.frombuffer(actual,np.uint8).reshape(112,112,3).astype(int))
  results.append({'case':i,'max_pixel_error':int(difference.max()),'exact_match':bool(not difference.any()),'android_warp_sha256':index[source.name]})
 a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps({'contract':'alignment-similarity-rgb112-v1','scope':'Independent Python B reference vs historical Android synthetic warps, not a new device run; original OpenCV failures unchanged','cases':results,'pass':all(r['exact_match'] for r in results)},indent=2),encoding='utf-8')
 print(results);assert all(r['exact_match'] for r in results)
if __name__=='__main__':main()
