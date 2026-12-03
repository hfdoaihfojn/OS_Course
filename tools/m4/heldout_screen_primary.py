"""Manual collection of the six original screen-photo-C sessions."""
import argparse
import json
import heldout_owner_first as owner
import heldout_owner_resume_16 as last
from heldout_screen_ledger import audit_segment, CONFLICT, CAPTURE_SHA
from heldout_protocol import load_protocol, LABELS
from field_collect import checks, inventory, adb, PACKAGE, REMOTE, verify_extension, LABEL
from field_ledger import PIN, classify, digest, history, need, now, packed, receipt, unique_id, write_once
import heldout_unknown_primary as prior
from heldout_segment import metadata as standard_metadata
import screen03_deviation as mixed

EV = owner.EV.parent/"screen-after-unknown"
ORDER_SHA = "53a3d2189fee6c674b5f33b5d7ac9acdf34abeec2c88c10b89769f1d2910b078"
SEG = owner.SEG.parent/"independent-screen-primary"
previous = owner.previous
live_page = last.advancing_page

def approved(pin):
    raw=(EV/"order.json").read_bytes()
    need(pin==ORDER_SHA==digest(raw),"screen order SHA")
    plan=json.loads(raw)
    order=owner.approved(plan["parent_order"])
    need(plan["parent_protocol"]==PIN and plan["unknown_order"]==prior.ORDER_SHA and
         plan["session_slots"]==[g for g in order["session_slots"] if g[0]["group"]=="screen"],"frozen screen sessions")
    return plan

plan=approved(ORDER_SHA)
HEAD,HOLD=plan["old_head"],plan["old_inventory"]

def historical():
    base,ids,_=prior.historical()
    parents=dict(order_sha256=prior.ORDER_SHA,protocol=PIN,old_head=prior.HEAD,
                 old_inventory=prior.HOLD,field_extension=verify_extension())
    state,closed=prior.verify_segment(prior.plan,parents,base,ids)
    need(state["cursor"]==30 and state["active"] is None and state["head"]==HEAD
         and digest(packed(state["inventory"]))==HOLD,"sealed participant baseline")
    prior.verify_segment(prior.plan,parents,base,ids,state["inventory"])
    for rec in closed:
        ids.update(rec[k] for k in ("camera_session","attempt","file_id"))
    return state["inventory"],ids,{"participant_sealed":True}


def metadata(root, closed, plan, inv, witness, synthetic=False):
    fid = closed["file_id"]
    capture_sha = inv["scores/"+fid]
    if capture_sha != mixed.REVIEWED_SHA:
        need("presentation_deviation" not in closed, "unexpected presentation exception")
        return standard_metadata(root, closed, plan, inv, witness, synthetic)
    raw = (root/"scores"/(fid+".json")).read_bytes()
    mapping = (root/"maps"/(fid+".json")).read_bytes()
    truth = (root/"truth"/(fid+".json")).read_bytes()
    need(digest(mapping)==inv["maps/"+fid] and digest(truth)==closed["truth_sha256"], "sidecar SHA")
    return mixed.admit(raw, expected_sha=capture_sha, closed=closed, plan=plan,
                       mapping=json.loads(mapping), truth=json.loads(truth), witness=witness, synthetic=synthetic)


def verify_segment(order,parents,base,ids,actual=None):
    state=audit_segment(SEG,order,parents,base,ids,actual)
    rows,head=history(SEG)
    closed=[r for r in rows if r["event"]=="closed"]
    slots=[s for block in order["session_slots"] for s in block]
    expected_seals=set()
    for i,event in enumerate(closed):
        plan=slots[i]; record=event["data"]
        need(record["status"] in ("recorded",CONFLICT),"previous field incident requires review")
        w=json.loads((SEG/"witness"/(plan["slot"]+".json")).read_bytes())
        armed=next(r for r in rows if r["event"]=="armed" and r["data"]["plan"]==plan)
        need(w["previous"]==armed["previous"] and armed["data"]["witness_sha256"]==digest(packed(w)),"witness receipt")
        if record["status"] == CONFLICT:
            fid = record["file_id"]
            need(plan["slot"]=="test-screen-04" and digest((SEG/"scores"/(fid+".json")).read_bytes())==CAPTURE_SHA
                 and digest((SEG/"maps"/(fid+".json")).read_bytes())==state["inventory"]["maps/"+fid]
                 and w["plan"]==plan and w["camera_session"]==record["camera_session"],
                 "archived source-conflict evidence")
        else:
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
        if i == len(slots):return
        group=slots[i]["session_plan"]
        need(slots[i]["group"] == "screen", "screen-only session")
        label=LABEL["screen"]
        if i % 5 == 0:
            print(group,label,"。本人照片 C 屏幕呈现，每组 5 次。请打开新检测页，暂不采集。")
            if input("请现场确认同意本地保存分数和匿名映射；使用已选定且有权使用的同一张本人照片 C，与 A、B 不同，原模板未变。继续输入 Y，暂停按回车：").strip().upper()!="Y":return
        check=checks()
        if i % 5 == 0:
            rows,_=history(SEG)
            last=rows[-1] if rows else {}
            reuse=(last.get("event")=="session" and last["data"]["session"]==group
                   and last["data"]["before"]==actual and last["data"]["parents"]==parents)
            if not reuse:
                receipt(SEG,"session",session=group,before=actual,checks=dict(check,consent=True,photo_c_distinct=True),parents=parents)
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
        print("本组五次已归档。请先关闭检测；下一组重新进入。")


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
