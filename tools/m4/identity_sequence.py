"""Presentation-level safety, usability and descriptive frame diagnostics.
Input states must come from a version-bound decision replay, not raw top scores.
"""
from collections import Counter

def evaluate(sequence, expected_identity, *, window_ms, stable_frames, stable_ms, max_gap_ms):
 if type(window_ms) is not int or window_ms<=0 or type(stable_frames) is not int or stable_frames<2 or type(stable_ms) is not int or not 0<=stable_ms<=window_ms:raise ValueError('explicit observation/stability rules required')
 if type(max_gap_ms) is not int or max_gap_ms<=0:raise ValueError('explicit maximum gap required')
 if expected_identity is not None and (not isinstance(expected_identity,str) or not expected_identity):raise ValueError('invalid anonymous truth')
 counts=Counter();details=Counter();times=[];rejection_run=[];stable_rejection=False;all_correct=True;wrong=False;first=None;run=[];last=-1;key=None;seen=set();stable_at=None
 for f in sequence:
  t=f['time_ms'];state=f['state'];frame=(f['session'],f['epoch'],f['frame_id'])
  if type(t) is not int or not 0<=t<=window_ms or t<=last or frame in seen:raise ValueError('invalid time/window/duplicate')
  gap=t-last if last>=0 else 0
  seen.add(frame);last=t
  current=(f['session'],f['epoch'],f['target'],f['template_version'],f['config_version'])
  detailed=state;details[detailed]+=1;times.append(t)
  if state in ('unknown','uncertain','attack'):state='rejected'
  elif state in ('no_face','multiple_faces','no_result','model_error','input_error','cancelled_at_stop','cancelled_stale_result','cancelled_before_run','config_invalid','insufficient'):state='no_decision'
  if state not in ('accepted','rejected','no_decision'):raise ValueError('invalid decision state')
  identity=f.get('accepted_identity')
  if state=='accepted':
   if f.get('calibrated') is not True or f.get('pad_valid') is not True or not isinstance(identity,str) or not identity or not f['config_version'] or f['config_version']=='unconfigured':raise ValueError('acceptance requires calibrated identity and valid PAD')
   result='correct_accept' if expected_identity is not None and identity==expected_identity else 'wrong_accept'
  else:
   if identity is not None:raise ValueError('identity without acceptance')
   result=state
  all_correct=all_correct and result=='correct_accept'
  if key!=current or gap>max_gap_ms or detailed!='unknown':rejection_run=[]
  if detailed=='unknown' and expected_identity is None:
   rejection_run.append(t)
   if len(rejection_run)>=stable_frames and t-rejection_run[0]>=stable_ms:stable_rejection=True
  counts[result]+=1
  if result=='wrong_accept':wrong=True
  if result!='no_decision' and first is None:first=dict(time_ms=t,outcome=result)
  if key!=current or gap>max_gap_ms or result!='correct_accept':run=[]
  key=current
  if result=='correct_accept':
   run.append(t)
   if stable_at is None and len(run)>=stable_frames and t-run[0]>=stable_ms:stable_at=t
 complete=bool(times) and times[0]<=max_gap_ms and times[-1]>=window_ms and all(b-a<=max_gap_ms for a,b in zip(times,times[1:]))
 return dict(observed_until_ms=times[-1] if times else 0,observed_span_ms=times[-1]-times[0] if times else 0,window_complete=complete,truncated=not complete,stable_correct_entire_window=complete and all_correct and stable_at is not None,stable_unknown_rejection=stable_rejection,detailed_frame_counts=dict(details),ever_wrong_accept=wrong,stable_correct=stable_at is not None,time_to_stable_correct_ms=stable_at,first_decision=first,frame_counts=dict(counts),observed_frames=sum(counts.values()),window_ms=window_ms,stable_frames=stable_frames,stable_ms=stable_ms,max_gap_ms=max_gap_ms,scope='One presentation; frame counts descriptive only. Missing frames/time gaps require upstream evidence expiry. No threshold activation.')
