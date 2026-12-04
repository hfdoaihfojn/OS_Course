"""Inspect ELF program headers in the supplied AAR/APK. Never modify an artifact."""
import argparse
import hashlib
import json
import struct
import zipfile
from pathlib import Path


def inspect(path):
    libs = []
    with zipfile.ZipFile(path) as archive:
        for name in sorted(archive.namelist()):
            if not name.endswith(".so") or name.split("/")[0] not in ("lib", "jni"):
                continue
            data = archive.read(name)
            if data[:4] != b"\x7fELF" or data[5] != 1 or data[4] not in (1, 2):
                raise ValueError(f"unsupported ELF: {name}")
            wide = data[4] == 2
            offset, = struct.unpack_from("<Q" if wide else "<I", data, 32 if wide else 28)
            size, count = struct.unpack_from("<HH", data, 54 if wide else 42)
            loads = []
            for i in range(count):
                header = struct.unpack_from("<IIQQQQQQ" if wide else "<IIIIIIII", data, offset + i*size)
                if header[0] == 1:
                    file_offset, address = header[2:4] if wide else header[1:3]
                    loads.append(dict(align=header[-1], congruent_16k=(address-file_offset)%16384 == 0))
            if not loads:
                raise ValueError(f"missing LOAD: {name}")
            libs.append(dict(name=name, sha256=hashlib.sha256(data).hexdigest(), loads=loads,
                             aligned=all(s["align"] >= 16384 and s["congruent_16k"] for s in loads)))
    return dict(file=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest(), libraries=libs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--require-64", action="store_true")
    args = parser.parse_args()
    report = inspect(args.artifact)
    print(json.dumps(report,indent=2))
    if args.require_64:
        libs = [lib for lib in report["libraries"] if lib["name"].split("/")[1] in ("arm64-v8a","x86_64")]
        if not libs or not all(lib["aligned"] for lib in libs):
            raise SystemExit(1)
