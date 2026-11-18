"""Operator console for the frozen M4 phone. Produces local evidence only; never calls replay."""
import argparse
import json
import subprocess
import sys
import zipfile
from pathlib import Path

from field_ledger import (PIN, audit, classify, digest, history, need, now, packed, receipt,
                          unique_id, write_once)
from heldout_protocol import ROOT, load_protocol

PRIVATE = ROOT/".local/private-data/independent-field-v1"
ADB = "D:/FaceOSWork/android-sdk/platform-tools/adb.exe"
DEVICE = "8f5acc3c"
PACKAGE = "com.faceoslab"
REMOTE = {"scores":"files/m4-private-scores", "maps":"files/m4-private-maps"}
LABEL = {"known":"本人真人","unknown":"已同意的另一参与者","screen":"本人照片屏幕呈现（照片 C）"}
PROBE = "/data/local/tmp/faceos-m4-heldout-probe.jar"
PROBE_SHA = "26b99fcdae18406c4b686fe73c7e16a3e91fea473bcb4b25df51fe83c38c0b56"


def adb(*args):
    return subprocess.run([ADB,"-s",DEVICE,*args],check=True,stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE,timeout=45).stdout


def shell(*args):
    return adb("shell",*args).decode().strip()


def inventory():
    result = {}
    for area, directory in REMOTE.items():
        # A successful ls of the directory itself is required even for an empty inventory.
        names = shell("run-as",PACKAGE,"ls","-1A",directory).splitlines()
        if not names:
            continue
        for name in names:
            need(name.endswith(".json") and unique_id(name[:-5]),"unrecognized device file; preserve and investigate")
        paths = [directory+"/"+n for n in names]
        pairs = shell("run-as",PACKAGE,"sha256sum",*paths).splitlines()
        need(len(pairs)==len(names),"partial inventory")
        for name, path, line in zip(names,paths,pairs):
            sha, actual = line.split()
            need(actual==path and len(bytes.fromhex(sha))==32,"invalid device digest")
            result[area+"/"+name[:-5]] = sha
    return result


def verify_extension():
    folder=ROOT/"docs/evidence/m4/independent-field-20261118"
    expected=(folder/"extension.sha256").read_text().split()[0]
    raw=(folder/"extension.json").read_bytes()
    need(digest(raw)==expected,"field extension pin")
    extension=json.loads(raw)
    need(extension["parent_sha256"]==PIN,"frozen parent")
    for path,sha in extension["source_sha256_lf"].items():
        need(digest((ROOT/path).read_bytes().replace(b"\r\n",b"\n"))==sha,"field implementation mismatch")
    return expected


def checks():
    _,cfg,_ = load_protocol(PIN)
    binding = cfg["binding"]
    need(digest((ROOT/"docs/models/model-lock.json").read_bytes())==binding["model_lock_sha256"],"model lock")
    installed = shell("pm","path",PACKAGE).splitlines()
    need(len(installed)==1 and installed[0].startswith("package:"),"unexpected installed APK set")
    apk_sha = shell("sha256sum",installed[0][8:]).split()[0]
    apk = ROOT/"app/build/outputs/apk/debug/app-debug.apk"
    need(apk_sha==binding["apk_sha256"]==digest(apk.read_bytes()),"APK mismatch")
    models = {m["id"]:m for m in json.loads((ROOT/"docs/models/model-lock.json").read_bytes())["models"]}
    with zipfile.ZipFile(apk) as z:
        need("assets/m4/policy.json" not in z.namelist(),"business policy present")
        for specpath,onnx in (("m3/spec","m3/scrfd"),("m4/edgeface_xxs","m4/edgeface_xxs"),("m4/minifas_v2","m4/minifas_v2")):
            spec=json.loads(z.read("assets/"+specpath+".json"))
            ref=models[spec["id"]]
            need(spec["weight_sha256"]==ref["sha256"] and digest(z.read("assets/"+onnx+".onnx"))==
                 spec["onnx_sha256"]==ref["converted_onnx_sha256"],"packaged model mismatch")
    need(shell("getprop","ro.product.model")==binding["device"] and
         shell("getprop","ro.build.fingerprint")==binding["fingerprint"],"device mismatch")
    need(shell("sha256sum",PROBE).split()[0]==PROBE_SHA,"metadata probe mismatch")
    probe=shell("run-as",PACKAGE,"env","CLASSPATH="+PROBE,"app_process","/system/bin","TemplateCheck").split()
    need(probe==[str(binding["template_version"]),str(binding["candidate_count"]),binding["template_id_sha256"]],"template mismatch")
    return dict(binding=binding,policy_asset_absent=True,template_probe_sha256=PROBE_SHA,
                model_bytes_verified=True,extension_sha256=verify_extension(),checked_utc=now())


def backup(before, after):
    for key, sha in after.items():
        if key in before and before[key]==sha:
            continue
        area, fid = key.split("/")
        raw = adb("exec-out","run-as",PACKAGE,"cat",REMOTE[area]+"/"+fid+".json")
        need(digest(raw)==sha,"backup SHA mismatch")
        dest=PRIVATE/area/(fid+".json")
        if dest.exists():
            need(digest(dest.read_bytes())==sha,"immutable backup conflict")
        else:
            write_once(dest,raw)
        need(digest(dest.read_bytes())==sha,"backup readback")


def end_slot(plan, before, report, witness):
    slot=plan["slot"]
    receipt(PRIVATE,"observed_end",slot=slot,report=report,witness=witness)
    after=inventory()
    backup(before,after)
    receipt(PRIVATE,"export",slot=slot,after=after)
    fid=classify(before,after,report)
    if fid is None:
        receipt(PRIVATE,"closed",slot=slot,status=report)
    else:
        # Read only acquisition metadata after the uninspected original pair and field observation are sealed.
        cap=json.loads((PRIVATE/"scores"/(fid+".json")).read_bytes())
        binding=load_protocol(PIN)[1]["binding"]
        truth=packed(dict(slot=plan,attempt=cap["attempt"],camera_session=cap["camera_session"],file_id=fid,
                          identity_label="unknown" if plan["group"]=="unknown" else "known",
                          presentation="screen-photo-C" if plan["group"]=="screen" else "live",
                          template_id_sha256=None if plan["group"]=="unknown" else binding["template_id_sha256"],
                          template_version=binding["template_version"],protocol=PIN))
        write_once(PRIVATE/"truth"/(fid+".json"),truth)
        receipt(PRIVATE,"closed",slot=slot,status="recorded",attempt=cap["attempt"],file_id=fid,
                camera_session=cap["camera_session"],duration_ms=cap["capture_end_ms"],
                stop_reason=cap["stop_reason"],truth_sha256=digest(truth))
    return audit(PRIVATE,after)


def session():
    protocol,_,_=load_protocol(PIN)
    state=audit(PRIVATE,inventory())
    if state["cursor"]==90:
        print("90 个计划槽位已完成现场登记。请停止采集。")
        return False
    slots=protocol["slots"]
    first=slots[state["cursor"]]
    print(f"下一组 {first['session_plan']}，类别 {LABEL[first['group']]}。组间须关闭检测后重新进入。")
    print("同一组保持检测页，五次之间离开画面再就位。任何异常请如实记录。")
    if input("两人本次现场同意、照片 C 来源和模板均未改变，请输入 Y。暂停请直接回车：").strip().upper()!="Y":
        return False
    check=checks()
    before=inventory()
    audit(PRIVATE,before)
    receipt(PRIVATE,"session",session=first["session_plan"],before=before,
            checks=dict(check,consent=True,photo_c_distinct=True))
    for plan in slots[state["cursor"]:]:
        if plan["session_plan"]!=first["session_plan"]:
            break
        before=inventory()
        audit(PRIVATE,before)
        receipt(PRIVATE,"armed",plan=plan,before=before)
        print(f"已事前登记 {plan['slot']}。现在才可在手机上手动开始一次，选“{LABEL[plan['group']]}”。")
        seen=input("看到手机“正在采集”立即按电脑回车；未能确认启动请输入 ? 再回车：").strip()
        if seen:
            reason=input("请写下实际观察，保留启动未知状态：").strip()
            need(bool(reason),"missing witness")
            end_slot(plan,before,"start_unknown",reason)
            return False
        receipt(PRIVATE,"started",slot=plan["slot"])
        seen=input("等待自动保存。亲眼看到保存成功按回车；出现错误输入 F，取消输入 C：").strip().upper()
        if seen in ("F","C"):
            reason=input("请记录看见的提示或动作：").strip()
            need(bool(reason),"missing observation")
            end_slot(plan,before,{"F":"failed","C":"cancelled"}[seen],reason)
            return False
        need(not seen,"unrecognized field observation; stop")
        state=end_slot(plan,before,"saved","operator witnessed save success")
        print(f"已校验并封存本次原件。累计登记 {state['cursor']}/90。")
    # Independently checkpoint every complete group outside the private journal, before replay.
    anchor=ROOT/"docs/evidence/m4/independent-field-20261118/session-seals"/(first["session_plan"]+".json")
    write_once(anchor,packed(dict(protocol=PIN,extension=check["extension_sha256"],head=state["head"],
                                  slots_closed=state["cursor"],sealed_utc=now())))
    print("本会话结束，请关闭检测。可在下一会话开始前暂停。")
    return True


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("preflight","run","status"))
    args=parser.parse_args()
    if args.action=="preflight":
        print(json.dumps(dict(preflight=checks(),audit=audit(PRIVATE,inventory())),ensure_ascii=False))
    elif args.action=="status":
        state=audit(PRIVATE,inventory())
        print(json.dumps({k:state[k] for k in ("counts","cursor","head")}))
    else:
        while session():
            pass


if __name__=="__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError, KeyboardInterrupt) as error:
        print("现场核验中止。请保留现场、原件和登记，不要重试或删除。",type(error).__name__,str(error),file=sys.stderr)
        sys.exit(1)
