"""Reanalyse saved synthetic outputs; no new inference and no tolerance changes."""
import argparse,json,hashlib,datetime
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def unit(v):
 v=np.asarray(v,dtype=np.float64);assert v.shape==(512,) and np.isfinite(v).all();n=np.linalg.norm(v);assert n>0;return v/n

def main():
 p=argparse.ArgumentParser();p.add_argument('capture',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 index=json.loads((a.capture/'evidence-sha256.json').read_text())
 for name in ['alignment-raw.npz','alignment-comparison.json']:assert sha(a.capture/name)==index[name]
 report=json.loads((a.capture/'alignment-comparison.json').read_text());rows=[]
 with np.load(a.capture/'alignment-raw.npz',allow_pickle=False) as raw:
  for i in range(4):
   android=unit(raw[f'case{i}_android']);same=unit(raw[f'case{i}_torch']);official=unit(raw[f'case{i}_official_torch'])
   rows.append({'case':i,'same_warp_cosine_distance':float(1-np.clip(android@same,-1,1)),'official_warp_cosine_distance':float(1-np.clip(android@official,-1,1)),'normalized_l2':float(np.linalg.norm(android-official)),'official_elementwise_pass':report['cases'][i]['official_full_chain']['pass']})
 out={'time':datetime.datetime.now().astimezone().isoformat(),'source_npz_sha256':sha(a.capture/'alignment-raw.npz'),'source_report_sha256':sha(a.capture/'alignment-comparison.json'),'analysis_script_sha256':sha(Path(__file__)),'scope':'Historical synthetic arrays reanalysis only; not a new device/model run; cosine is diagnostic, not recognition acceptance or a relaxed elementwise gate','cases':rows}
 a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(out,indent=2),encoding='utf-8');print(json.dumps(out,indent=2))
if __name__=='__main__':main()
