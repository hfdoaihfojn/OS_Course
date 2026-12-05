"""Additional witnesses for formal E0/E6 trials, shared with the trace audit."""
from audit_wall_preflight import geometry
from collections import Counter
import json
from window_metrics import distribution, require

def camera_metrics(events,proxies,samples,groups,ids,start,end,source,rotation):
    by_frame={p["frame"]:p for p in proxies}
    require(sorted(by_frame)==list(range(1,len(proxies)+1)),"ImageProxy coverage")
    require(len({(p["raw_w"],p["raw_h"],p["rotation"]) for p in proxies})==1,"camera geometry changed")
    require(all((p["raw_w"],p["raw_h"])==(640,480) and p["close"]=="ok" and
                p["callback_ns"]<=p["close_ns"]<=p["ns"] and p["outcome"] in {"SKIPPED","OFFERED","CLOSED"} for p in proxies),"proxy or geometry")
    for proxy in proxies:
        geometry(proxy)
        require(proxy["rotation"]==rotation and proxy["crop"]==[0,0,640,480],"frozen orientation/crop")
    timings={k:[] for k in ("conversion_ms","callback_to_ui_ms","kernel_submission_to_accept_ms","release_after_remote_ms")}
    frames=set()
    joined={}
    for rid,ph in groups.items():
        offer=ph.get("CAMERA_OFFER")
        if offer is None:continue
        frame=offer["frame"]
        require(frame not in frames and frame in by_frame,"frame reused")
        frames.add(frame)
        proxy=by_frame[frame]
        admission=ph["QUEUED"] if "QUEUED" in ph else ph["DROPPED_NEW"]
        require(proxy["outcome"]=="OFFERED" and proxy["callback_ns"]==offer["callback_ns"]<=offer["convert_start"]<=offer["convert_end"]<=proxy["close_ns"]<=admission["ns"],"camera copy/close order")
        dims=(proxy["rgb_w"],proxy["rgb_h"])
        require(proxy["rgb_bytes"]==921600 and (proxy["camera_session"],proxy["epoch"])==(offer["camera_session"],offer["epoch"]),"RGB/frame binding")
        payload=dims if source=="wall" else (320,240)
        require((offer["width"],offer["height"])==payload,"payload geometry")
        if "SENT" in ph:
            require(ph["SENT"]["length"]==payload[0]*payload[1]*3,"shared payload length")
        if "REMOTE_RESULT" in ph:
            raw=ph["REMOTE_RESULT"]["digest"]
            status=json.loads(raw)["status"] if raw.startswith("{") else raw
            require(status==("NO_FACE" if source=="wall" else "THREE_MODELS_RAN"),"remote scene result")
        outcome=ph.get("CAMERA_RESULT")
        if outcome:
            status=outcome["summary"]
            if status.startswith("{"):status=json.loads(status)["status"]
            require(status==("NO_FACE" if source=="wall" else "THREE_MODELS_RAN"),"source model path")
        if rid in ids:
            data=dict(frame=frame,epoch=offer["epoch"],camera_session=offer["camera_session"],sensor_ns=offer["sensor_ns"],
                      callback_ns=proxy["callback_ns"],convert_start=offer["convert_start"],convert_end=offer["convert_end"],close_ns=proxy["close_ns"],
                      ui_ns=ph["UI_APPLIED"]["ns"],binder_sent_ns=ph["SENT"]["sent_ns"],accepted_ns=ph["REMOTE_ACCEPTED"]["remote_ns"],
                      remote_released_ns=ph["REMOTE_RELEASED"]["remote_ns"],physical_ns=ph["PHYSICAL_RELEASED"]["ns"],ort=json.loads(ph["REMOTE_STAGES"]["digest"]))
            joined[rid]=data
            for k,delta in zip(timings,[data["convert_end"]-data["convert_start"],data["ui_ns"]-data["callback_ns"],
                                        data["accepted_ns"]-data["binder_sent_ns"],data["physical_ns"]-data["remote_released_ns"]]):
                require(delta>=0,"negative duration")
                timings[k].append(delta/1e6)
    require(frames=={f for f,p in by_frame.items() if p["outcome"]=="OFFERED"},"proxy/offer coverage")
    require(not any(p["low"] or p["thermal"]>=3 for p in samples),"resource stop")
    valid=[r for r in samples if start<=r["ns"]<end and "cpu_pct" in r["main_proc"] and "cpu_pct" in r["service_proc"]]
    require(len(valid)>=3,"too few resource samples in window")
    resource={name:{key:distribution([r[name][key] for r in valid]) for key in ("cpu_pct","pss_kib","fd","threads")} for name in ("main_proc","service_proc")}
    return dict(raw_geometry=[by_frame[1][k] for k in ("raw_w","raw_h","rotation")],proxies=len(proxies),window_proxies=sum(start<=p["callback_ns"]<end for p in proxies),
                proxy_outcomes=dict(Counter(p["outcome"] for p in proxies)),durations={k:distribution(v) for k,v in timings.items()},
                resources=resource,paired_resource_n=len(valid),joined=joined)

