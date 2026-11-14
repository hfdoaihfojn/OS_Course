import json,subprocess,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
class CalibrationCliTest(unittest.TestCase):
 def test_freeze_heldout_and_fail_closed(self):
  fixtures=ROOT/'docs/evidence/m4/core-closeout-20261114'
  with tempfile.TemporaryDirectory(dir=ROOT/'.local') as directory:
   d=Path(directory);source=json.loads((fixtures/'synthetic-temporal-scores.json').read_text());query=json.loads((fixtures/'synthetic-temporal-heldout.json').read_text())
   def run(data,output,extra=()):
    (d/'input.json').write_text(json.dumps(data))
    return subprocess.run([sys.executable,str(ROOT/'tools/m4/calibration.py'),str(d/'input.json'),'--output',str(output),*extra],capture_output=True)
   candidate=d/'candidate.json'
   self.assertEqual(0,run(source,candidate).returncode)
   before=candidate.read_bytes();self.assertNotEqual(0,run(source,candidate).returncode);self.assertEqual(before,candidate.read_bytes())
   self.assertFalse(json.loads(before)['production_approved'])
   self.assertEqual(0,run(query,d/'test.json',['--evaluate-config',str(candidate)]).returncode)
   query['binding']={'wrong':'contract'}
   self.assertNotEqual(0,run(query,d/'bad.json',['--evaluate-config',str(candidate)]).returncode);self.assertFalse((d/'bad.json').exists())
   source['synthetic_only']=False
   self.assertNotEqual(0,run(source,d/'unauthorized.json').returncode);self.assertFalse((d/'unauthorized.json').exists())
if __name__=='__main__':unittest.main()
