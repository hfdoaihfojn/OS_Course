"""One separate, manually started owner session. No primary study slot can be written."""
import argparse
import json
import heldout_owner_first as owner
import heldout_owner_resume_16 as last
from heldout_owner_ledger import audit_segment
from heldout_protocol import load_protocol, LABELS
from field_collect import checks, inventory, adb, PACKAGE, REMOTE, verify_extension, LABEL
from field_ledger import PIN, classify, digest, history, need, now, packed, receipt, unique_id, write_once
from heldout_supplement_admission import approved, admit, EV, SUPPLEMENT_SHA

SEG = owner.SEG.parent/"independent-owner-supplement-31-35"
plan = approved(SUPPLEMENT_SHA)
HEAD, HOLD = plan["parent_head"], plan["parent_inventory"]
previous = owner.previous
live_page = last.advancing_page


def historical():
    parent_pin=plan["parent_order"]
    order=owner.approved(parent_pin)
    base,ids,_=owner.historical()
    parents=dict(order_sha256=parent_pin,protocol=PIN,old_head=owner.HEAD,
                 old_inventory=owner.HOLD,field_extension=verify_extension())
    state,closed=last.verify_segment(order,parents,base,ids)
    need(state["cursor"]==20 and state["head"]==HEAD and digest(packed(state["inventory"]))==HOLD,
         "parent seal or inventory changed")
    last.verify_segment(order,parents,base,ids,state["inventory"])
    ids.update(state["quarantine_ids"])
    for rec in closed:
        if rec["status"]=="recorded": ids.update(rec[k] for k in ("attempt","file_id","camera_session"))
    return state["inventory"],ids,{"sealed_parent":True}

def metadata(root,closed,plan,inv,witness,synthetic=False):
    fid=closed["file_id"]
    raw=(root/"scores"/(fid+".json")).read_bytes()
    mapping=(root/"maps"/(fid+".json")).read_bytes()
    truth=(root/"truth"/(fid+".json")).read_bytes()
    need(digest(mapping)==inv["maps/"+fid] and digest(truth)==closed["truth_sha256"],"sidecar SHA")
    if "window_review" in closed:
        from supplement_stop_boundary import review
        need(plan["slot"] == "supp-known-34" and inv["scores/"+fid] ==
             "23cf1ed2b03d55e6c2efb6e24845f8ad69327a2e7d0f8c4a7b01403435508633", "reviewed capture only")
        view, audit = review(raw, expected_sha=inv["scores/"+fid], closed=closed, plan=plan,
                             mapping=json.loads(mapping), truth=json.loads(truth), witness=witness, synthetic=synthetic)
        need(audit == closed["window_review"] and digest(view) ==
             "112e8f37712b2073ac7927e473c27d202de99245e7709084e9271653f55178a3", "approved window binding")
        return raw, audit
    return admit(raw,expected_sha=inv["scores/"+fid],closed=closed,plan=plan,
                 mapping=json.loads(mapping),truth=json.loads(truth),witness=witness,synthetic=synthetic)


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
        if i == 5:return
        group=slots[i]["session_plan"]
        need(slots[i]["group"] == "known", "owner-only session")
        label=LABEL["known"]
        if i % 5 == 0:
            print(group,label,"。本人补充组 31–35，单独统计。请打开新检测页，暂不采集。")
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
                    page=live_page()
                    if j % 5 == 0:
                        session=page["camera_session"]
                        used=(session in ids or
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
            need(page["camera_session"] not in ids and digest(page["camera_session"].encode()) not in load_protocol(PIN)[2],"old session")
            for e in closed:
                prior=next(s for s in slots if s["slot"]==e["slot"])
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
        print("补充组五次已结束，请关闭检测。")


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
