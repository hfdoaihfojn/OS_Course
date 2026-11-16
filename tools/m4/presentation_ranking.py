"""Internal presentation ranking after bound replay; not a provenance validator or policy exporter."""
import json

def rank(reports, *, min_attempts_per_group=10):
 if type(min_attempts_per_group) is not int or min_attempts_per_group<1:raise ValueError('invalid minimum')
 if not reports:raise ValueError('no candidates')
 reference=None;ranked=[];seen_candidates=set()
 for report in reports:
  candidate=report['candidate'];canonical=json.dumps(candidate,sort_keys=True,separators=(',',':'))
  if canonical in seen_candidates:raise ValueError('duplicate candidate')
  seen_candidates.add(canonical)
  entries=report['presentations'];keys=set();groups={g:0 for g in ('known','unknown','screen')}
  unsafe=failed=undecided=truncated=0
  for entry in entries:
   attempt=entry['attempt'];group=entry['group']
   if not isinstance(attempt,str) or not attempt or attempt in {a for a,g in keys} or group not in groups:raise ValueError('duplicate/invalid presentation')
   keys.add((attempt,group));groups[group]+=1
   m=entry['metrics'];pad=entry['pad_ever_live']
   for value in [pad,m['ever_wrong_accept'],m['stable_correct'],m['truncated']]:
    if type(value) is not bool:raise ValueError('explicit Boolean result required')
   counts=m['frame_counts']
   if set(counts)-{'correct_accept','wrong_accept','rejected','no_decision'} or any(type(n) is not int or n<0 for n in counts.values()):raise ValueError('invalid decision counts')
   if bool(counts.get('wrong_accept',0))!=m['ever_wrong_accept']:raise ValueError('wrong-accept flag/count contradiction')
   if m['stable_correct'] and (group!='known' or not counts.get('correct_accept',0) or not pad):raise ValueError('invalid stable correct result')
   # An ever-unsafe attempt remains unsafe regardless of later recovery or truncation.
   unsafe+=int(pad if group=='screen' else m['ever_wrong_accept'])
   failed+=int((group=='known' and not m['stable_correct']) or (group in ('known','unknown') and not pad))
   undecided+=int(sum(counts.values())==counts.get('no_decision',0))
   truncated+=int(m['truncated'])
  if any(n<min_attempts_per_group for n in groups.values()):raise ValueError('insufficient presentations in group')
  if reference is None:reference=keys
  elif keys!=reference:raise ValueError('candidate denominators differ')
  ranked.append(dict(candidate=candidate,unsafe_attempts=unsafe,failed_live_or_known_attempts=failed,no_decision_attempts=undecided,truncated_attempts=truncated,groups=groups,sort_key=(unsafe,failed,undecided,canonical)))
 ranked.sort(key=lambda r:r['sort_key'])
 for r in ranked:del r['sort_key']
 return dict(ranked=ranked,production_approved=False,threshold_activation_allowed=False,scope='Internal ranking of already-bound replay metrics only. Does not verify raw captures, configuration provenance, window rules, consent, or permit scalar-score substitution. Ranking winner is not a validated security policy.')
