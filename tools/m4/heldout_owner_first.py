"""Offline by default. --field opens manual prompts only, and requires the approved order digest."""
import argparse
import json
from pathlib import Path

from field_collect import PRIVATE, checks, inventory, adb, PACKAGE, REMOTE, verify_extension
from field_ledger import PIN, audit, classify, digest, history, need, now, packed, receipt, unique_id, write_once
from heldout_batch_draft import HEAD, HOLD, ADAPTER, proposal, verify_local_baseline
from heldout_protocol import ROOT, load_protocol, LABELS
from heldout_resume_v2 import WATCH, live_page, validate_witness
from heldout_blind_v2 import FIRST_SEAL
from heldout_admission_v3 import admit
from heldout_owner_ledger import audit_segment
import heldout_segment as previous
from heldout_segment import metadata
from field_collect import LABEL

EV = ROOT/"docs/evidence/m4/heldout-owner-first-20261203"
SEG = PRIVATE.parent/"independent-owner-first-v2"
PREVIOUS_ORDER = "b7687a500789f3fd39f778c3a0e29dcf5db55bda8f0afcb40f25fca37cd98b46"


def approved(pin):
    old = previous.approved(PREVIOUS_ORDER)
    raw = (EV/"order.json").read_bytes()
    need(digest(raw) == pin == (EV/"order.sha256").read_text().split()[0], "order SHA")
    order = json.loads(raw)
    known = old["original_slots"][10:30]
    need([s["slot"] for s in known] == [f"test-known-{i:02}" for i in range(11,31)], "owner slots")
    expected = [known[i:i+5] for i in range(0,20,5)] + old["session_slots"]
    need(order["session_slots"] == expected and order["parent_order"] == PREVIOUS_ORDER and
         order["parent_protocol"] == PIN and order["old_head"] == HEAD and order["old_inventory"] == HOLD, "order scope")
    for name, expected_sha in order["sources_sha256_lf"].items():
        need(digest((ROOT/name).read_bytes().replace(b"\r\n",b"\n")) == expected_sha, "source SHA")
    return order


def historical():
    need(not any(p.is_file() and p != previous.SEG/"operator.lock"
                 for p in previous.SEG.rglob("*")), "prior batch has evidence; reconcile before starting")
    return previous.historical()


def verify_segment(order,parents,base,ids,actual=None):
    state=audit_segment(SEG,order,parents,base,ids,actual)
    rows,head=history(SEG)
    closed=[r for r in rows if r["event"]=="closed"]
    slots=[s for block in order["session_slots"] for s in block]
    expected_seals=set()
    for i,event in enumerate(closed):
        plan=slots[i]; record=event["data"]
        need(record["status"]=="recorded","previous field incident requires review")
        w=json.loads((SEG/"witness"/(plan["slot"]+".json")).read_bytes())
        armed=next(r for r in rows if r["event"]=="armed" and r["data"]["plan"]==plan)
        need(w["previous"]==armed["previous"] and armed["data"]["witness_sha256"]==digest(packed(w)),"witness receipt")
        metadata(SEG,record,plan,state["inventory"],w)
        if (i+1)%5==0:
            name=plan["session_plan"]+".json"
            expected_seals.add(name)
            seal=json.loads((SEG/"session-seals"/name).read_bytes())
            need(seal==dict(parents=parents,closed=i+1,head=digest((SEG/"journal"/f"{event['seq']:04d}.json").read_bytes())),"session seal")
    need({p.name for p in (SEG/"session-seals").glob("*.json")}==expected_seals,"seal set")
    return state, [r["data"] for r in closed]


def save(slot,before,report,why,cfg):
    name=slot["slot"]
    receipt(SEG,"observed_end",slot=name,report=report,witness=why)
    after=inventory()
    # Archive new bytes before interpreting the result, including contradictory pairs.
    for key in after.keys()-before.keys():
        area,fid=key.split("/")
        need(area in REMOTE and unique_id(fid),"device filename")
        raw=adb("exec-out","run-as",PACKAGE,"cat",REMOTE[area]+"/"+fid+".json")
        dest=SEG/area/(fid+".json")
        need(digest(raw)==after[key],"export SHA")
        write_once(dest,raw)
        need(digest(dest.read_bytes())==after[key],"backup readback")
    need(inventory()==after,"inventory changed during backup")
    receipt(SEG,"export",slot=name,after=after)
    fid=classify(before,after,report)
    if fid is None:
        receipt(SEG,"closed",slot=name,status=report)
        raise ValueError("field incident preserved")
    cap=json.loads((SEG/"scores"/(fid+".json")).read_bytes())
    group=slot["group"]
    truth=packed(dict(slot=slot,attempt=cap["attempt"],camera_session=cap["camera_session"],file_id=fid,
                      identity_label="unknown" if group=="unknown" else "known",
                      presentation="screen-photo-C" if group=="screen" else "live",
                      template_id_sha256=None if group=="unknown" else cfg["binding"]["template_id_sha256"],
                      template_version=8,protocol=PIN))
    write_once(SEG/"truth"/(fid+".json"),truth)
    record=dict(slot=name,status="recorded",attempt=cap["attempt"],file_id=fid,camera_session=cap["camera_session"],
                duration_ms=cap["capture_end_ms"],stop_reason=cap["stop_reason"],truth_sha256=digest(truth))
    # On rejection, export and witnessed outcome remain sealed; never advance this slot.
    witness=json.loads((SEG/"witness"/(name+".json")).read_bytes())
    metadata(SEG,record,slot,after,witness)
    receipt(SEG,"closed",**record)


def run(pin):
    order=approved(pin)
    cfg=load_protocol(PIN)[1]
    parents=dict(order_sha256=pin,protocol=PIN,old_head=HEAD,old_inventory=HOLD,field_extension=verify_extension())
    slots=[s for block in order["session_slots"] for s in block]
    while True:
        base,ids,_=historical()
        actual=inventory()
        state,closed=verify_segment(order,parents,base,ids,actual)
        i=state["cursor"]
        if i >= 20:return
        group=slots[i]["session_plan"]
        need(slots[i]["group"] == "known", "owner-only session")
        label=LABEL["known"]
        print(group,label,"。仅手动打开本组新检测页，暂不采集。")
        if input("确认现场同意、来源和保存范围均有效、模板未变。继续输入 Y，暂停按回车：").strip().upper()!="Y":return
        check=checks()
        receipt(SEG,"session",session=group,before=actual,checks=dict(check,consent=True,photo_c_distinct=None),parents=parents)
        for j in range(i,len(slots)):
            plan=slots[j]
            if plan["session_plan"]!=group:break
            before=inventory()
            state,closed=verify_segment(order,parents,base,ids,before)
            page=live_page()
            need(page["camera_session"] not in ids and digest(page["camera_session"].encode()) not in load_protocol(PIN)[2],"old session")
            for prior,e in zip(slots,closed):
                need((prior["session_plan"]==group)==(e["camera_session"]==page["camera_session"])
                     and page["camera_session"] not in (e["attempt"],e["file_id"]),"session reuse")
            w=dict(plan=plan,**page,utc=now(),previous=state["head"])
            write_once(SEG/"witness"/(plan["slot"]+".json"),packed(w))
            receipt(SEG,"armed",plan=plan,before=before,witness_sha256=digest(packed(w)))
            print("已登记",plan["slot"],"。现在可在手机上手动选择",label,"并开始一次。每次等本窗口提示，勿提前开始下一次。")
            if input("看到正在采集按回车，启动未知输入 ?：").strip():
                save(plan,before,"start_unknown",input("登记现场观察：").strip(),cfg)
            receipt(SEG,"started",slot=plan["slot"])
            answer=input("看到保存成功按回车；失败 F，取消 C：").strip().upper()
            need(answer in ("","F","C"),"invalid witness")
            save(plan,before,{"":"saved","F":"failed","C":"cancelled"}[answer],
                 input("记录现场情况：").strip() if answer else "operator witnessed save",cfg)
            state=audit_segment(SEG,order,parents,base,ids,inventory())
            if (j+1)%5==0:
                write_once(SEG/"session-seals"/(group+".json"),packed(dict(parents=parents,closed=j+1,head=state["head"])))
            print("已归档",plan["slot"])
        print("本组五次已归档，请关闭检测。下一组须重新进入检测页。")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--field",action="store_true")
    parser.add_argument("--order-sha",required=True)
    args=parser.parse_args()
    approved(args.order_sha)
    if args.field:
        import msvcrt
        SEG.mkdir(parents=True,exist_ok=True)
        previous.SEG.mkdir(parents=True,exist_ok=True)
        with (previous.SEG/"operator.lock").open("a+b") as lock:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            run(args.order_sha)
    else:
        print(json.dumps(historical()[2],indent=2))
