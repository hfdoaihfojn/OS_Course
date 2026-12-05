"""Verify the three classroom models and the K90 ARM64 ORT binaries inside a built APK."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
MODELS = {
    "scrfd_500m_kps": ("m3/scrfd.onnx", "m3/spec.json"),
    "edgeface_xxs": ("m4/edgeface_xxs.onnx", "m4/edgeface_xxs.json"),
    "minifas_v2": ("m4/minifas_v2.onnx", "m4/minifas_v2.json"),
}
ORT = ("lib/arm64-v8a/libonnxruntime.so", "lib/arm64-v8a/libonnxruntime4j_jni.so")


def verify(apk):
    specs = {s["id"]: s for s in json.loads((ROOT / "docs/models/ModelSpec.json").read_bytes())}
    locks = json.loads((ROOT / "docs/models/model-lock.json").read_bytes())["models"]
    model_hashes = {s["id"]: s["converted_onnx_sha256"] for s in locks}
    native = json.loads((ROOT / "docs/evidence/m2/native-library-audit.json").read_bytes())
    native_hashes = {s["path"]: s["sha256"] for s in native["libraries"]}
    required = {path: native_hashes[path] for path in ORT}
    with ZipFile(apk) as archive:
        entries = archive.namelist()
        for model, (weight, contract) in MODELS.items():
            path = "assets/" + contract
            if entries.count(path) != 1 or json.loads(archive.read(path)) != specs[model]:
                raise ValueError(f"Missing, duplicate or mismatched model contract: {path}")
            required["assets/" + weight] = model_hashes[model]
        for path, expected in required.items():
            if entries.count(path) != 1 or hashlib.sha256(archive.read(path)).hexdigest() != expected:
                raise ValueError(f"Missing, duplicate or mismatched APK entry: {path}")
    with apk.open("rb") as stream:
        apk_sha = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"apk_bytes": apk.stat().st_size, "apk_sha256": apk_sha, "verified_entries": required}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    print(json.dumps(verify(parser.parse_args().apk), indent=2))
