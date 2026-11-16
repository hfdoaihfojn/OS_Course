import csv,unittest
from pathlib import Path
from calibration import replay_pad
from replay_identity_capture import identity_verdict
class DecisionParityTest(unittest.TestCase):
 def test_shared_android_temporal_fixture(self):
  path=Path(__file__).resolve().parents[2]/'app/src/test/resources/m4/decision-parity.csv'
  with path.open() as f:rows=list(csv.DictReader(f))
  seq=[dict(time_ms=int(r['time']),session='fixture-session',epoch=int(r['epoch']),target=int(r['target']),template_version=int(r['template']),config_version=r['config'],frame_id=i,score=float(r['pad'])) for i,r in enumerate(rows)]
  states=replay_pad(seq,dict(samples=2,max_gap_ms=3000,window_ms=6000),.9,.2)['events']
  actual=[]
  for r,s in zip(rows,states):
   if s=='live':
    v=identity_verdict(int(r['candidates']),float(r['cosine']) if r['cosine'] else None,float(r['gap']) if r['gap'] else None,.8,.1);actual.append({'accepted':'MATCH','uncertain':'UNCERTAIN','unknown':'UNKNOWN'}[v])
   else:actual.append({'no_decision':'INSUFFICIENT','attack':'ATTACK_SUSPECTED'}[s])
  self.assertEqual([r['expected'] for r in rows],actual)
