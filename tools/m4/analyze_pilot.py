"""Descriptive pilot analysis. Never selects thresholds or estimates population accuracy."""
import argparse,json,statistics,hashlib,collections
from pathlib import Path
from export_private_scores import validate_capture
ROOT=Path(__file__).resolve().parents[2]
def describe(values):
 return None if not values else {'n':len(values),'min':min(values),'median':statistics.median(values),'max':max(values)}
def summarize(captures):
 groups={}
 for data in captures:
  validate_capture(data)
  g=groups.setdefault(data['label'],{'captures':0,'rows':0,'outcomes':collections.Counter(),'pad':[],'cosine':[],'template_versions':set(),'candidates':set()})
  g['captures']+=1;g['rows']+=len(data['rows'])
  for row in data['rows']:
   g['outcomes'][row['outcome']]+=1;g['template_versions'].add(row['template_version']);g['candidates'].add(row['candidates'])
   for key in ('pad','cosine'):
    if row[key] is not None:g[key].append(row[key])
 result={}
 for label,g in groups.items():
  result[label]={'captures':g['captures'],'rows':g['rows'],'outcomes':dict(g['outcomes']),'pad':describe(g['pad']),'cosine':describe(g['cosine']),'template_versions':sorted(g['template_versions']),'candidate_counts':sorted(g['candidates'])}
 def separation(a,b,metric):
  x=result.get(a,{}).get(metric);y=result.get(b,{}).get(metric)
  return None if not x or not y else {'observed_ranges_disjoint':x['min']>y['max'] or y['min']>x['max'],'higher_expected_group_min_minus_other_max':x['min']-y['max']}
 live=[v for label,g in groups.items() if label.startswith('live-') for v in g['pad']]
 screen=groups.get('screen-static-self-unassigned-split',{}).get('pad',[])
 pooled={'live':describe(live),'screen':describe(screen),'ranges_overlap':bool(live and screen and max(min(live),min(screen))<=min(max(live),max(screen)))}
 return {'pooled_live_vs_screen':pooled,'groups':result,'identity_self_vs_unknown':separation('live-self-unassigned-split','live-unknown-unassigned-split','cosine'),'pad_self_vs_screen':separation('live-self-unassigned-split','screen-static-self-unassigned-split','pad'),'threshold_selected':False,'limits':'Correlated frames, few presentations, unassigned splits. Descriptive ranges only; no accuracy, attack success rate or generalization claim.'}
def main():
 p=argparse.ArgumentParser();p.add_argument('--date',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 captures=[];hashes={}
 for f in (ROOT/'.local/private-data/m4-self-scores').glob('*.json'):
  raw=f.read_bytes();d=json.loads(raw)
  if d['date']!=a.date:continue
  for name in ('m3/spec.json','m4/edgeface_xxs.json','m4/minifas_v2.json'):
   if d['assets'].get(name)!=json.loads((ROOT/'.local/m3/assets'/name).read_text(encoding='utf-8')):raise ValueError('model spec mismatch')
  captures.append(d);hashes[f.name]=hashlib.sha256(raw).hexdigest()
 if not captures:raise ValueError('no selected captures')
 report=summarize(captures);report['date']=a.date
 a.output.parent.mkdir(parents=True,exist_ok=True)
 with a.output.open('x',encoding='utf-8') as out:json.dump(report,out,ensure_ascii=False,indent=2)
 # Private provenance remains next to private inputs, never part of public evidence.
 private=ROOT/'.local/private-data'/('pilot-provenance-'+a.date+'.json')
 if not private.exists():private.write_text(json.dumps(hashes,indent=2),encoding='utf-8')
 print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
