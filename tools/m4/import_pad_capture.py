"""Explicit PAD-only conversion. No threshold selection, activation or frame filtering."""
import argparse,json,hashlib
from pathlib import Path
from replay_pilot import sequence
from calibration import validate

def convert(raw, plan, allow_synthetic=False):
 sha=hashlib.sha256(raw).hexdigest()
 if plan.get('capture_sha256')!=sha:raise ValueError('capture digest mismatch')
 data=json.loads(raw)
 if data.get('contract_revision')!=2:raise ValueError('revision 2 required; legacy remains diagnostic only')
 seq=sequence(data,allow_synthetic=allow_synthetic)
 for key in ('session','attempt','participant','consent_reference'):
  if plan.get(key)!=data[key]:raise ValueError('plan binding mismatch: '+key)
 if plan.get('split') not in ('development','calibration','test'):raise ValueError('explicit split required')
 if not plan.get('source_group') or not plan.get('id'):raise ValueError('explicit source group and record id required')
 assets_sha=hashlib.sha256(json.dumps(data['assets'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
 if plan.get('assets_sha256')!=assets_sha:raise ValueError('model asset binding mismatch')
 label='attack' if data['label']=='screen-static-self-unassigned-split' else 'live'
 if plan.get('label')!=label:raise ValueError('ground truth conflicts with capture purpose')
 row={key:plan[key] for key in ('id','session','attempt','participant','consent_reference','source_group','split')}
 row.update(kind='pad',label=label,score=None,sequence=seq)
 validate([row])
 return dict(synthetic_only=data['synthetic_only'],capture_sha256=sha,assets_sha256=assets_sha,record=row,limits='One attempted presentation, all admitted rows retained. Requires temporal evaluation and audited full manifest. Consent and preassignment need human verification.')

def main():
 p=argparse.ArgumentParser();p.add_argument('capture',type=Path);p.add_argument('plan',type=Path);p.add_argument('--output',required=True,type=Path);p.add_argument('--allow-synthetic',action='store_true');a=p.parse_args()
 result=convert(a.capture.read_bytes(),json.loads(a.plan.read_text(encoding='utf-8')),a.allow_synthetic)
 a.output.parent.mkdir(parents=True,exist_ok=True)
 with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
if __name__=='__main__':main()
