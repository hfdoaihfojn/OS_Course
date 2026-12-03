"""Run isolated cameraLab instrumentation. Real camera access requires --wall-ready."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = "com.faceoslab.diagnostic"
ORIGINAL = "com.faceoslab"
TEST = PACKAGE + ".test"
CLASS = "com.faceoslab.ipc.CameraIpcTest"
MODELS = {"scrfd_500m_kps": "m3/scrfd", "edgeface_xxs": "m4/edgeface_xxs", "minifas_v2": "m4/minifas_v2"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adb", required=True)
    parser.add_argument("--port", default="5039")
    parser.add_argument("--serial", required=True)
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--wall-ready", action="store_true")
    parser.add_argument("--install", action="store_true")
    a = parser.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    command = [a.adb, "-P", a.port, "-s", a.serial]

    def adb(*args, timeout=40):
        return subprocess.check_output(command + list(args), stderr=subprocess.STDOUT, timeout=timeout)

    def shell(*args):
        return adb("shell", *args).decode().strip()

    def installed(pkg):
        path = shell("pm", "path", pkg).removeprefix("package:")
        return shell("sha256sum", path).split()[0]

    original_sha = json.loads((ROOT/"docs/evidence/m4/independent-freeze-20261118/apk-inspection.json").read_bytes())["apk_sha256"]
    if installed(ORIGINAL) != original_sha:
        raise ValueError("frozen M4 installed APK differs")
    lock = ROOT/"docs/models/model-lock.json"
    locked = {m["id"]: m["converted_onnx_sha256"] for m in json.loads(lock.read_bytes())["models"]}
    files = {PACKAGE:a.build/"cameraLab/app-cameraLab.apk", TEST:a.build/"androidTest/cameraLab/app-cameraLab-androidTest.apk"}
    for pkg, path in files.items():
        metadata = json.loads((path.parent/"output-metadata.json").read_bytes())
        if metadata["applicationId"] != pkg:
            raise ValueError("build package name mismatch")
    with zipfile.ZipFile(files[PACKAGE]) as z:
        for model, relative in MODELS.items():
            if sha(z.read("assets/"+relative+".onnx")) != locked[model]:
                raise ValueError("model lock mismatch " + model)
    with zipfile.ZipFile(files[TEST]) as z:
        if sha(z.read("assets/m5c/pattern.rgb")) != "eb63f4737f6f80eab6b598f723ed2885e954af2449edf93ebb0bc6c60a6381a8":
            raise ValueError("packaged procedural fixture differs")
    manifest = {"original_sha":original_sha, "device":shell("getprop","ro.product.marketname"),
                "model_lock_sha256":sha(lock.read_bytes()), "models":{m:locked[m] for m in MODELS},
                "apk_sha":{p:sha(f.read_bytes()) for p,f in files.items()}, "wall_ready":a.wall_ready,
                "source_git":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()}
    (a.out/"manifest.json").write_text(json.dumps(manifest,indent=2))
    if a.install:
        for pkg, path in files.items():
            if "package:"+pkg in shell("pm","list","packages",pkg).splitlines() and installed(pkg)==manifest["apk_sha"][pkg]:
                continue
            try:
                raw=adb("install","-r","-t",str(path),timeout=120)
            except (subprocess.CalledProcessError,subprocess.TimeoutExpired) as exc:
                (a.out/("install-"+pkg+".txt")).write_bytes(exc.output or b"")
                raise
            (a.out/("install-"+pkg+".txt")).write_bytes(raw)
            if b"Success" not in raw:
                raise ValueError("installation failed: "+pkg)
    for pkg in files:
        if installed(pkg)!=manifest["apk_sha"][pkg]:
            raise ValueError("installed package SHA mismatch: "+pkg)
    def save_exit(stage):
        (a.out/("exit-"+stage+".txt")).write_text(shell("dumpsys","activity","exit-info",PACKAGE),encoding="utf-8")
    save_exit("before")
    methods=["localSynthetic","remoteSyntheticAndInflightStop"]
    if a.wall_ready:
        permissions = shell("dumpsys","package",PACKAGE)
        if "android.permission.CAMERA: granted=true" not in permissions:
            raise ValueError("Grant camera permission to the diagnostic app in Android settings before the wall test")
        methods=["emptySceneLifecycle"]
    with (a.out/"events.txt").open("wb") as stream:
        logger=subprocess.Popen(command+["logcat","-v","threadtime","-T","1","FaceOSCameraIPC:I","FaceOSRgb:I","FaceOSPool:I","FaceOSCameraMem:I","*:S"],stdout=stream,stderr=subprocess.STDOUT)
        try:
            for method in methods:
                launched=shell("am","start","-W","-n",PACKAGE+"/com.faceoslab.ipc.CameraDiagnosticActivity")
                (a.out/(method+"-foreground.txt")).write_text(launched)
                args=["shell","am","instrument","-w","-r","-e","class",CLASS+"#"+method]
                if a.wall_ready: args+=["-e","wallReady","yes"]
                try:
                    raw=adb(*args,TEST+"/androidx.test.runner.AndroidJUnitRunner",timeout=100)
                except (subprocess.CalledProcessError,subprocess.TimeoutExpired) as exc:
                    (a.out/(method+".txt")).write_bytes(exc.output or b"")
                    raise
                (a.out/(method+".txt")).write_bytes(raw)
                if b"OK (1 test)" not in raw or b"FAILURES" in raw:
                    raise ValueError("instrumentation failed: "+method)
            if not a.wall_ready:
                for name in ["camera-synthetic-local.json","camera-synthetic-events.json"]:
                    (a.out/name).write_bytes(adb("exec-out","run-as",PACKAGE,"cat","files/"+name))
        finally:
            logger.terminate()
            logger.wait(timeout=10)
            save_exit("after")
            if installed(ORIGINAL)!=original_sha:
                raise ValueError("M4 APK changed")
    print("passed", methods)


if __name__=="__main__":
    main()
