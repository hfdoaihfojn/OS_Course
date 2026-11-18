"""Manual collection console for slots 06 onward. Read-only ADB except original score export to host."""
import argparse
import json
import re
import time

from field_collect import PRIVATE, PACKAGE, LABEL, adb, checks, end_slot, inventory, shell, verify_extension
from field_ledger import PIN, audit, digest, history, need, now, packed, receipt, write_once
from heldout_blind_v2 import EV, FIRST_HEAD, first_group, inspect_file
from heldout_protocol import ROOT, load_protocol

WATCH = PRIVATE/"resume-v2-witnesses"
CALLBACK = re.compile(r"session=([a-f0-9-]{36}) frameId=(\d+) requestId=\d+ event=CALLBACK ns=(\d+) generation=(\d+) pid=(\d+)")


def fresh_callback():
    pid=shell("pidof","-s",PACKAGE)
    need(pid.isdecimal(),"app process unavailable")
    lines=adb("logcat","--pid="+pid,"-t","700","-s","FaceOSFrame:I","*:S").decode(errors="replace")
    matches=list(CALLBACK.finditer(lines))
    need(bool(matches),"open the new detection page without starting capture")
    session,frame,ns,epoch,source_pid=matches[-1].groups()
    uptime=float(shell("cat","/proc/uptime").split()[0])
    need(source_pid==pid and -.1 <= uptime-int(ns)/1e9 < 4,"no recent frame from app process")
    return dict(camera_session=session,frame=int(frame),epoch=int(epoch),ns=int(ns),pid=pid)


def live_page():
    first=fresh_callback()
    time.sleep(.4)
    other=fresh_callback()
    need(other["pid"]==first["pid"] and other["camera_session"]==first["camera_session"]
         and other["frame"]>first["frame"],"camera session not advancing")
    return other


def validate_witness(plan, witness, closed, rows):
    need(witness["plan"]==plan and witness["camera_session"]==closed["camera_session"],"prearmed camera session mismatch")
    need(all(r["frame_id"]>witness["frame"] and r["epoch"]>=witness["epoch"] for r in rows),"frame predates registration")


def archive_check(state, protocol):
    entries=[r["data"] for r in history(PRIVATE)[0] if r["event"]=="closed"]
    for idx,closed in enumerate(entries[5:],5):
        plan=protocol["slots"][idx]
        witness=json.loads((WATCH/(plan["slot"]+".json")).read_bytes())
        if closed["status"]=="recorded":
            cap=json.loads((PRIVATE/"scores"/(closed["file_id"]+".json")).read_bytes())
            validate_witness(plan,witness,closed,cap["rows"])
            inspect_file(closed,plan,state["inventory"])
    return entries


def page_for(plan, entries, slots):
    page=live_page()
    for prior,closed in zip(slots,entries):
        if closed["status"]=="recorded":
            need((prior["session_plan"]==plan["session_plan"]) ==
                 (closed["camera_session"]==page["camera_session"]),"camera session isolation")
    return page


def ready():
    manifest=(EV/"adapter.json").read_bytes()
    need(digest(manifest)==(EV/"adapter.sha256").read_text().split()[0],"revision digest")
    rev=json.loads(manifest)
    need(rev["parent_sha256"]==PIN and rev["field_extension"]==verify_extension(),"revision origin")
    for name,sha in rev["source_sha256_lf"].items():
        need(digest((ROOT/name).read_bytes().replace(b"\r\n",b"\n"))==sha,"revision code changed")
    baseline=json.loads((EV/"first-group.json").read_bytes())
    blind=first_group()
    need(rev["first_group_sha256"]==digest((EV/"first-group.json").read_bytes()) and blind["passed"]
         and blind["files"]==baseline["files"] and blind["first_session_head"]==FIRST_HEAD,"first group audit")
    state=audit(PRIVATE,inventory())
    need(state["cursor"]>=5,"first group missing")
    protocol=load_protocol(PIN)[0]
    entries=archive_check(state,protocol)
    return protocol,state,entries


def preregister():
    protocol,state,entries=ready()
    need(state["cursor"]==5,"initial resume position")
    plan=protocol["slots"][5]
    need(plan["slot"]=="test-known-06","wrong planned slot")
    check=checks()
    page=page_for(plan,entries,protocol["slots"])
    # Private actual UUID; only its commitment is shared.
    path=WATCH/"initial.json"
    if path.exists():
        prior=json.loads(path.read_bytes())
        need(prior["plan"]==plan and prior["camera_session"]==page["camera_session"],"existing session witness differs")
    else:
        write_once(path,packed(dict(plan=plan,**page,utc=now(),head=state["head"])))
    return dict(preflight=check,next_slot=plan["slot"],new_session_checked=True,
                session_commitment=digest(page["camera_session"].encode()),first_session_head=state["head"],
                private_witness_sha256=digest(path.read_bytes()),collection_started=False)


def run():
    while True:
        proto,state,entries=ready()
        slots=proto["slots"]
        if state["cursor"]==len(slots):
            print("90 个计划槽已登记完毕，请关闭检测。")
            return
        plan=slots[state["cursor"]]
        print("计划会话",plan["session_plan"],"，类别",LABEL[plan["group"]])
        if input("请手动进入本组的新检测页（同组内保持原页）。两位当次同意、用途、模板及照片 C 均已确认，请输入 Y。暂停按回车：").strip().upper()!="Y":
            return
        check=checks()
        current_inventory=inventory()
        audit(PRIVATE,current_inventory)
        page_for(plan,entries,slots)
        receipt(PRIVATE,"session",session=plan["session_plan"],before=current_inventory,
                checks=dict(check,consent=True,photo_c_distinct=True))
        for slot in slots[state["cursor"]:]:
            if slot["session_plan"]!=plan["session_plan"]: break
            before=inventory()
            state=audit(PRIVATE,before)
            entries=archive_check(state,proto)
            page=page_for(slot,entries,slots)
            if slot["slot"]=="test-known-06":
                initial=json.loads((WATCH/"initial.json").read_bytes())
                need(initial["camera_session"]==page["camera_session"],"new page differs from approved witness")
            write_once(WATCH/(slot["slot"]+".json"),packed(dict(plan=slot,**page,utc=now(),previous=state["head"])))
            receipt(PRIVATE,"armed",plan=slot,before=before)
            print("已事前登记",slot["slot"],"。现在才可在手机上手动选择",LABEL[slot["group"]],"并开始。")
            if input("看到正在采集立即按电脑回车；未确认启动请输入 ? 再回车：").strip():
                end_slot(slot,before,"start_unknown",input("记录现场情况：").strip())
                return
            receipt(PRIVATE,"started",slot=slot["slot"])
            answer=input("看到保存成功按电脑回车。失败输入 F，取消输入 C：").strip().upper()
            if answer in ("F","C"):
                end_slot(slot,before,{"F":"failed","C":"cancelled"}[answer],input("记录现场情况：").strip())
                return
            need(not answer,"unrecognized observation")
            state=end_slot(slot,before,"saved","operator witnessed save success")
            archive_check(state,proto)
            print("文件与版本兼容核验通过，已登记",state["cursor"],"/ 90。")
        path=ROOT/"docs/evidence/m4/independent-field-20261118/session-seals"/(plan["session_plan"]+".json")
        write_once(path,packed(dict(protocol=PIN,extension=verify_extension(),head=state["head"],
                                    slots_closed=state["cursor"],sealed_utc=now())))
        print("本会话已封存，请关闭检测。需要休息可以在下一组输入 Y 前暂停。")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["preflight","run"])
    mode=parser.parse_args().action
    if mode=="preflight": print(json.dumps(preregister(),indent=2))
    else: run()
