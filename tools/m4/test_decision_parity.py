import csv,unittest
from pathlib import Path
from calibration import replay_pad
class DecisionParityTest(unittest.TestCase):
 def test_shared_android_temporal_fixture(self):
  path=Path(__file__).resolve().parents[2]/'app/src/test/resources/m4/decision-parity.csv'
  rows=list(csv.DictReader(path.open()))
  seq=[dict(time_ms=int(r['time']),session='fixture-session',epoch=int(r['epoch']),target=int(r['target']),template_version=int(r['template']),config_version=r['config'],frame_id=i,score=float(r['pad'])) for i,r in enumerate(rows)]
  states=replay_pad(seq,dict(samples=2,max_gap_ms=3000,window_ms=6000),.9,.2)['events']
  self.assertEqual([r['expected'] for r in rows],[{'no_decision':'INSUFFICIENT','live':'UNKNOWN','attack':'ATTACK_SUSPECTED'}[s] for s in states])
