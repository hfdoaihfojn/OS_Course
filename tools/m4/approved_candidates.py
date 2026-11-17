"""Byte-exact approved candidate entry; never canonicalize before hash checking."""
import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def load():
 raw=(ROOT/'docs/models/m4-calibration-candidates-approved.json').read_bytes()
 expected=(ROOT/'docs/models/m4-calibration-candidates-approved.sha256').read_text().strip()
 if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('approved candidate bytes differ')
 return raw,expected
if __name__=='__main__':
 raw,digest=load();print(digest);print('candidate_combinations:',json.loads(raw)['candidate_combinations'])
