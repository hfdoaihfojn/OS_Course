"""Verify a sealed non-formal wall preflight journal, without camera pixels."""
import hashlib
import json
import sys
from pathlib import Path


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def geometry(row):
    w, h = row["raw_w"], row["raw_h"]
    need((w, h) == (640, 480), "negotiated resolution")
    l, t, r, b = row["crop"]
    need(0 <= l < r <= w and 0 <= t < b <= h, "crop")
    angle = row["rotation"]
    need(angle in (0, 90, 180, 270) and row["format"] == 35, "YUV format/rotation")
    rows, pixels = row["row_strides"], row["pixel_strides"]
    need(len(rows) == len(pixels) == 3 and all(x > 0 for x in rows + pixels), "strides")
    dims = (r-l, b-t)
    if angle in (90, 270):
        dims = dims[::-1]
    if "rgb_bytes" in row:
        need(dims == (row["rgb_w"], row["rgb_h"]), "oriented RGB size")
        need(row["rgb_bytes"] == dims[0]*dims[1]*3 <= row["capacity"] == 2764800, "RGB slot length")
    return (w,h,angle,*row["crop"],*rows,*pixels)


def inspect(directory):
    seal = json.loads((directory/"seal.json").read_bytes())
    events = []
    for name in ("events.jsonl", "samples.jsonl"):
        data = (directory/name).read_bytes()
        need(hashlib.sha256(data).hexdigest() == seal["sha256"][name], "journal SHA")
        events.extend(map(json.loads, data.splitlines()))
    need(sorted(e["record_seq"] for e in events) == list(range(1,seal["records"]+1)), "journal sequence")
    sessions = {e["session"] for e in events}
    need(len(sessions)==1, "gateway session")
    def states(state):
        return [e for e in events if e.get("state")==state]
    def keyed(state):
        rows=states(state)
        mapped={e["request"]:e for e in rows}
        need(len(rows)==len(mapped),state+" duplicate")
        return mapped
    proxies=[e for e in events if e["kind"]=="proxy"]
    need(proxies and all(e["close"]=="ok" and e["outcome"] in ("SKIPPED","OFFERED","CLOSED") for e in proxies),"proxy close/outcome")
    configs={geometry(e) for e in proxies}
    need(len(configs)==1,"configuration changed")
    byframe={e["frame"]:e for e in proxies}
    need(len(byframe)==len(proxies),"duplicate frame")
    offers=keyed("CAMERA_OFFER")
    def binding(e):
        return e["camera_session"], e["epoch"], e["frame"]
    for e in offers.values():
        p=byframe[e["frame"]]
        need(binding(e)==binding(p) and p["outcome"]=="OFFERED" and (e["width"],e["height"])==(p["rgb_w"],p["rgb_h"]),"offer frame")
    dispatched,remote,physical,sent=map(keyed,("DISPATCH","REMOTE_RELEASED","PHYSICAL_RELEASED","SENT"))
    need(dispatched.keys()==remote.keys()==physical.keys()==sent.keys(),"physical ownership")
    for i,e in dispatched.items():
        chain=[e,sent[i],remote[i],physical[i]]
        need(len({(v["slot"],v["generation"]) for v in chain})==1 and all(a["ns"]<=b["ns"] for a,b in zip(chain,chain[1:])),"release order")
        need(sent[i]["length"]==byframe[offers[i]["frame"]]["rgb_bytes"],"sent length")
    remote_results=keyed("REMOTE_RESULT")
    for i,e in remote_results.items():
        need(i in dispatched,"remote request")
    stages=keyed("REMOTE_STAGES")
    for i,e in remote_results.items():
        if e["digest"]=="THREE_MODELS_RAN":
            spans=json.loads(stages[i]["digest"])
            need(all(k in spans and spans[k][1]>=spans[k][0] for k in
                     ("ort_scrfd_500m_kps","ort_minifas_v2","ort_edgeface_xxs")),"missing model execution")
    cancelled=keyed("CANCELLED_CLOSE")
    for i,e in cancelled.items():
        need(i in physical and e["physical_free"]==0 and e["ns"]<=physical[i]["ns"],"cancel ownership")
    results=keyed("CAMERA_RESULT")
    for i,e in keyed("UI_APPLIED").items():
        need(i in results and binding(e)==binding(results[i]) and i not in cancelled,"stale UI")
    for i,e in results.items():
        need(e["summary"]==remote_results[i]["digest"] and binding(e)==binding(offers[i]) and i in dispatched,"wall outcome/frame")
    need(len(states("REMOTE_CLOSED"))==len(states("UNBOUND"))==1,"results and close")
    need(not any(states(s) for s in ("TIMEOUT","FAILED_RUN","FAILED_EXECUTOR","DISCONNECTED","BINDING_DIED","TRANSPORT_UNCONFIRMED")),"error")
    return dict(session=sessions.pop(),config=list(configs.pop()),proxies=len(proxies),results=len(results),dispatch=len(dispatched),physical=len(physical),formal_samples=0, outcomes={i:e["digest"] for i,e in remote_results.items()},cancelled=list(cancelled))


def wall_gate(report):
    need(report["results"]>=3 and all(status=="NO_FACE" for status in report["outcomes"].values()),"strict wall gate")


def audit(directory):
    report=inspect(directory)
    wall_gate(report)
    return report


def audit_fixed_wall(directory):
    report=audit(directory)
    events=list(map(json.loads,(directory/"events.jsonl").read_bytes().splitlines()))
    configured,=[e for e in events if e.get("state")=="CAMERA_TARGET_CONFIGURED"]
    proxies=[e for e in events if e["kind"]=="proxy"]
    need(configured["expected_rotation"]==0 and configured["ns"]<=min(p["callback_ns"] for p in proxies),"pre-bind target")
    need(report["config"][:7]==[640,480,0,0,0,640,480],"first and all frames")
    ids=sorted(p["frame"] for p in proxies)
    need(ids==list(range(ids[0],ids[0]+len(ids))),"frame gap")
    spans={e["request"]:json.loads(e["digest"]) for e in events if e.get("state")=="REMOTE_STAGES"}
    need(set(spans)==set(report["outcomes"]) and len(spans)==report["dispatch"],"all remote results")
    for phases in spans.values():
        need({k for k in phases if k.startswith("ort_")}=={"ort_scrfd_500m_kps"},"wall model path")
        start,end=phases["ort_scrfd_500m_kps"]
        need(0<start<=end,"SCRFD timing")
    report.update(first_frame=ids[0],last_frame=ids[-1],target=configured["target"],scrfd_runs=len(spans))
    return report


if __name__=="__main__":
    reports=[audit(Path(d)) for d in sys.argv[1:]]
    need(len(reports)==2 and reports[0]["session"]!=reports[1]["session"] and reports[0]["config"]==reports[1]["config"],"restart stability")
    print(json.dumps(reports,indent=2))
