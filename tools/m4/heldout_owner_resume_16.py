"""Resume the original owner journal after the specifically reviewed slot-12 incident."""
import argparse
import time
from heldout_resume_v2 import fresh_callback
import json
from heldout_owner_first import (SEG, PIN, HEAD, HOLD, LABEL, approved, load_protocol, verify_extension,
    historical, inventory, checks, previous, receipt, write_once, packed, now, history,
    digest, metadata, need, save)
from heldout_owner_ledger_r2 import audit_segment, SLOT17_EXPORT_HEAD
from pathlib import Path
import heldout_admission_v4_candidate as approved_slot17

SLOT17_ADAPTER = "6aa47c3c5af8f35aafc68ecb02d15c77b1a4d75629e813201f0907f6b9ae6ead"


def slot17_metadata(root, record, plan, inv, witness):
    need(plan["slot"] == record["slot"] == "test-known-17", "slot-17 approval scope")
    need(digest(Path(approved_slot17.__file__).read_bytes().replace(b"\r\n",b"\n")) == SLOT17_ADAPTER, "adapter SHA")
    fid = record["file_id"]
    raw = (root/"scores"/(fid+".json")).read_bytes()
    mapping = (root/"maps"/(fid+".json")).read_bytes()
    truth = (root/"truth"/(fid+".json")).read_bytes()
    need(digest(mapping)==inv["maps/"+fid] and digest(truth)==record["truth_sha256"], "slot 17 sidecars")
    return approved_slot17.admit(raw, expected_sha=inv["scores/"+fid], closed=record, plan=plan,
                                 mapping=json.loads(mapping), truth=json.loads(truth), witness=witness)


def verify_segment(order,parents,base,ids,actual=None):
    state=audit_segment(SEG,order,parents,base,ids,actual)
    rows,head=history(SEG)
    closed=[r for r in rows if r["event"]=="closed"]
    slots=[s for block in order["session_slots"] for s in block]
    expected_seals=set()
    positions={s["slot"]:i for i,s in enumerate(slots)}
    for event in closed:
        record=event["data"]
        i=positions[record["slot"]]
        plan=slots[i]
        w=json.loads((SEG/"witness"/(plan["slot"]+".json")).read_bytes())
        armed=next(r for r in rows if r["event"]=="armed" and r["data"]["plan"]==plan)
        need(w["previous"]==armed["previous"] and armed["data"]["witness_sha256"]==digest(packed(w)),"witness receipt")
        if i == 1:
            need(record == dict(slot="test-known-12",status="start_unknown") and w["plan"] == plan and
                 w["camera_session"] == closed[0]["data"]["camera_session"],"wrong reviewed incident")
            continue
        need(record["status"]=="recorded","previous field incident requires review")
        if plan["slot"] == "test-known-17":
            need(event["previous"] == SLOT17_EXPORT_HEAD, "reviewed export binding")
            slot17_metadata(SEG,record,plan,state["inventory"],w)
        else:
            metadata(SEG,record,plan,state["inventory"],w)
        if (i+1)%5==0:
            name=plan["session_plan"]+".json"
            expected_seals.add(name)
            seal=json.loads((SEG/"session-seals"/name).read_bytes())
            need(seal==dict(parents=parents,closed=closed.index(event)+1,head=digest((SEG/"journal"/f"{event['seq']:04d}.json").read_bytes())),"session seal")
    need({p.name for p in (SEG/"session-seals").glob("*.json")}==expected_seals,"seal set")
    return state, [r["data"] for r in closed]


def advancing_page(read=fresh_callback, pause=time.sleep):
    first = read()
    for _ in range(8):
        pause(0.4)
        current = read()
        need((current["pid"],current["camera_session"]) == (first["pid"],first["camera_session"]),
             "camera session changed while observing preview")
        need(current["frame"] >= first["frame"], "camera frame counter regressed")
        if current["frame"] > first["frame"]:
            return current
    raise ValueError("camera session not advancing")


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
        need(i >= 10,"approved interruption receipt required")
        if i >= 20:return
        group=slots[i]["session_plan"]
        need(slots[i]["group"] == "known", "owner-only session")
        label=LABEL["known"]
        if i % 5 == 0:
            print(group,label,"。仅手动打开本组新检测页，暂不采集。")
            if input("确认现场同意、来源和保存范围均有效、模板未变。继续输入 Y，暂停按回车：").strip().upper()!="Y":return
        check=checks()
        if i % 5 == 0:
            rows,_=history(SEG)
            last=rows[-1] if rows else {}
            reuse=(last.get("event")=="session" and last["data"]["session"]==group
                   and last["data"]["before"]==actual and last["data"]["parents"]==parents)
            if not reuse:
                receipt(SEG,"session",session=group,before=actual,checks=dict(check,consent=True,photo_c_distinct=None),parents=parents)
        for j in range(i,len(slots)):
            plan=slots[j]
            if plan["session_plan"]!=group:break
            before=inventory()
            state,closed=verify_segment(order,parents,base,ids,before)
            while True:
                try:
                    page=advancing_page()
                    if j % 5 == 0:
                        session=page["camera_session"]
                        used=(session in state["quarantine_ids"] or session in ids or
                              digest(session.encode()) in load_protocol(PIN)[2] or
                              any(session in (e.get("camera_session"),e.get("attempt"),e.get("file_id")) for e in closed))
                        if used:
                            if input("仍在旧相机会话。请点手机上的关闭检测，再重新进入 M4 身份与活体。看到新预览后按回车重查，输入 Q 暂停：").strip():
                                return
                            need(inventory()==before,"inventory changed before registration")
                            continue
                    break
                except ValueError as err:
                    if str(err) not in ("camera session not advancing","no recent frame from app process",
                                        "open the new detection page without starting capture"):
                        raise
                    if input("当前未看到新的预览帧。请保持检测页并勿采集，预览恢复后按回车重查，输入 Q 退出：").strip():
                        return
                    need(inventory()==before, "device inventory changed before registration")
            need(page["camera_session"] not in state["quarantine_ids"] and page["camera_session"] not in ids and digest(page["camera_session"].encode()) not in load_protocol(PIN)[2],"old session")
            for e in closed:
                prior=next(s for s in slots if s["slot"]==e["slot"])
                if e == dict(slot="test-known-12",status="start_unknown"):
                    continue
                need((prior["session_plan"]==group)==(e["camera_session"]==page["camera_session"])
                     and page["camera_session"] not in (e["attempt"],e["file_id"]),"session reuse")
            w=dict(plan=plan,**page,utc=now(),previous=state["head"])
            write_once(SEG/"witness"/(plan["slot"]+".json"),packed(w))
            receipt(SEG,"armed",plan=plan,before=before,witness_sha256=digest(packed(w)))
            print("已登记",plan["slot"],"。现在可在手机上手动选择",label,"并开始一次。每次等本窗口提示，勿提前开始下一次。")
            key=input("手机显示正在采集时，只按回车；不确定请输入 ?：").strip()
            while key not in ("","?"):
                key=input("此处无需输入 Y。看到手机正在采集只按回车，不确定请输入 ?：").strip()
            if key == "?":
                why=input("登记现场观察：").strip() or "operator explicitly reported start unknown"
                save(plan,before,"start_unknown",why,cfg)
            receipt(SEG,"started",slot=plan["slot"])
            answer=input("看到保存成功按回车；失败 F，取消 C：").strip().upper()
            need(answer in ("","F","C"),"invalid witness")
            save(plan,before,{"":"saved","F":"failed","C":"cancelled"}[answer],
                 input("记录现场情况：").strip() if answer else "operator witnessed save",cfg)
            state=audit_segment(SEG,order,parents,base,ids,inventory())
            if (j+1)%5==0:
                write_once(SEG/"session-seals"/(group+".json"),packed(dict(parents=parents,closed=len(closed)+1,head=state["head"])))
            print("已归档",plan["slot"])
        print("本组计划槽位已登记结束，请关闭检测。下一组须重新进入检测页。")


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
