"""Break one witness at a time and reseal copies to exercise semantic checks."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from audit_request import analyze
from audit_trial_journal import rows

class MutationTests(unittest.TestCase):
    trial=Path(__file__).resolve().parents[2]/"docs/evidence/m6/request-stage/device-02"

    def check_mutation(self,state,change):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            events=rows(self.trial/"events.jsonl")
            samples=rows(self.trial/"samples.jsonl")
            idx=next(i for i,r in enumerate(events) if r["state"]==state and r.get("request")==1)
            change(events,idx)
            stream=sorted(events+samples,key=lambda r:r["record_seq"])
            for i,row in enumerate(stream,1):row["record_seq"]=i
            hashes={}
            for n,data in (("events.jsonl",events),("samples.jsonl",samples)):
                raw=b"".join(json.dumps(r).encode()+b"\n" for r in data)
                (d/n).write_bytes(raw)
                hashes[n]=hashlib.sha256(raw).hexdigest()
            (d/"seal.json").write_text(json.dumps(dict(records=len(stream),sha256=hashes)))
            with self.assertRaises((ValueError,KeyError)):analyze(d)

    def test_missing_ui(self):self.check_mutation("UI_APPLIED",lambda e,i:e.pop(i))
    def test_wrong_session(self):self.check_mutation("REMOTE_STAGES",lambda e,i:e[i].update(session="old"))
    def test_wrong_generation(self):self.check_mutation("UI_APPLIED",lambda e,i:e[i].update(generation=9))
    def test_duplicate_result(self):self.check_mutation("CAMERA_RESULT",lambda e,i:e.insert(i,dict(e[i])))

if __name__=="__main__":unittest.main()
