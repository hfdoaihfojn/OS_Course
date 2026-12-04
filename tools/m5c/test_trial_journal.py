"""Syntheticly timed journal using the archived short procedural-fixture event shapes."""
import json
import re
import unittest
from pathlib import Path
from audit_trial_journal import validate

class TrialTest(unittest.TestCase):
    def setUp(self):
        root=Path(__file__).resolve().parents[2]/"docs/evidence/m4/combined-budget-20261204/device-01"
        self.ref=json.loads((root/"reference.json").read_bytes())
        self.events=[]
        self.samples=[]
        seq=0
        for line in (root/"events.txt").read_text().splitlines():
            if "FaceOSCameraIPC: {state=" in line:
                values=dict(re.findall(r"(\w+)=([^,} ]+)",line.split("FaceOSCameraIPC: {",1)[1]))
                r={k:int(v) if re.fullmatch(r"-?\d+",v) else v for k,v in values.items()}
                if r["state"]=="CAMERA_RESULT":r["summary"]=json.dumps(self.ref)
                self.events.append(dict(r,kind="ledger",record_seq=seq+1))
                seq+=1
                if r["state"]=="REMOTE_READY":pid=r["remote_pid"]
                if r["state"]=="CAMERA_RESULT":
                    n=len(self.samples)
                    self.samples.append(dict(kind="sample",record_seq=seq+1,session=r["session"],count=n+1,request=r["request"],
                        pid=pid,begin_ms=n*4200,end_ms=n*4200+25,status="OK",low=False,thermal=0,svc_pss=200000,main_pss=140000))
                    seq+=1
            elif "FaceOSCameraIPC: proxy " in line:
                r=dict(re.findall(r"(\w+)=(\S+)",line))
                self.events.append(dict(r,frame=int(r["frame"]),kind="proxy",record_seq=seq+1))
                seq+=1
    def check(self):
        return validate(self.events,self.samples,self.ref,len(self.events)+len(self.samples))
    def test_baseline(self):
        self.assertEqual(self.check()["camera"]["releases"],13)
    def test_negative(self):
        for name in ("deleted_enqueue","duplicate_enqueue","unbound_dispatch","missing_sample","repeat_count","skip_count","wrong_request","early_release","repeat_release","old_generation","wrong_session","short","unsealed_gap"):
            self.setUp()
            def first(state):return next(r for r in self.events if r.get("state")==state)
            if name=="deleted_enqueue":self.events.remove(first("QUEUED"))
            elif name=="duplicate_enqueue":self.events.insert(2,first("QUEUED").copy())
            elif name=="unbound_dispatch":first("DISPATCH")["request"]=-1
            elif name=="missing_sample":self.samples.pop(4)
            elif name=="repeat_count":self.samples[4]["count"]-=1
            elif name=="skip_count":self.samples[4]["count"]+=1
            elif name=="wrong_request":self.samples[1]["request"]+=1
            elif name=="early_release":first("PHYSICAL_RELEASED")["ns"]=1
            elif name=="repeat_release":self.events.append(first("PHYSICAL_RELEASED").copy())
            elif name=="old_generation":first("REMOTE_RELEASED")["generation"]+=1
            elif name=="wrong_session":first("REMOTE_RELEASED")["session"]="other"
            elif name=="short":
                for i,r in enumerate(self.samples):r.update(begin_ms=i*100,end_ms=i*100+1)
            elif name=="unsealed_gap":self.events[0]["record_seq"]=999999
            with self.subTest(case=name),self.assertRaises((ValueError,KeyError)):self.check()

if __name__=="__main__":unittest.main()
