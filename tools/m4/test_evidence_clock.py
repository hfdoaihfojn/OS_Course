import csv,unittest
from pathlib import Path
from evidence_clock import observed_state
class EvidenceClockTest(unittest.TestCase):
 def test_shared_fixture(self):
  p=Path(__file__).resolve().parents[2]/'app/src/test/resources/m4/evidence-clock.csv'
  with p.open() as f:
   for r in csv.DictReader(f):self.assertEqual(r['expected'],observed_state(r['event'],*[int(r[k]) for k in ('wall','expires','now','observed','age')]))
