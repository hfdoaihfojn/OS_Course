"""Reconstruct the three model inputs from the K90 procedural drawing and its recorded detection."""
import gzip
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"tools/m2"))
sys.path.insert(0, str(ROOT/"tools/m4"))
from contracts import prepare
from exact_alignment_reference import align


def images():
    raw = gzip.decompress((ROOT/"app/src/androidTestCameraLab/assets/m5c/pattern.rgb.gz").read_bytes())
    archive = json.loads((ROOT/"docs/evidence/m6/e1-paired-results/paired.json").read_bytes())
    samples = [r for r in archive["rows"] if r["arm"] == "NO_OPT" and r["id"] == "m5c-drawing"]
    sample = samples[0]
    if len(samples) != 3 or any(r["rgb_sha256"] != hashlib.sha256(raw).hexdigest() for r in samples):
        raise ValueError("Drawing differs from the K90 input")
    rgb = np.frombuffer(raw, np.uint8).reshape(240, 320, 3)
    face, = sample["faces"]
    canvas = prepare("scrfd_500m_kps", rgb)[0].transpose(1, 2, 0) * 128 + 127.5
    detected = Image.fromarray(rgb).resize((640, 480), Image.Resampling.NEAREST)
    marks = ImageDraw.Draw(detected)
    marks.rectangle(tuple(2*v for v in face["box"]), outline="#37f1bc", width=4)
    points = np.array(face["points"]).reshape(5, 2)
    for x,y in 2*points:
        marks.ellipse((x-5,y-5,x+5,y+5), fill="#ffd060", outline="#263333", width=1)
    left,top,right,bottom = np.array(face["box"]).astype(int).clip([0,0,0,0],[319,239,319,239])
    pad_tensor = prepare("minifas_v2", rgb, (left,top,right-left,bottom-top))
    # Present the BGR tensor in display RGB.
    pad = pad_tensor[0].transpose(1, 2, 0)[:,:,::-1].astype(np.uint8)
    aligned = align(rgb, points)
    return [
        ("SCRFD 输入", "640 × 640 · RGB", Image.fromarray(canvas.astype(np.uint8)), "等比例放大至 640 × 480，在下方补黑。"),
        ("检测结果", "320 × 240 · 原图坐标", detected, f'K90 检出 1 张脸，置信度 {face["confidence"]:.3f}。'),
        ("MiniFASNetV2 输入", "80 × 80 · BGR", Image.fromarray(pad), f'由框扩展裁剪，K90 单帧真人分数 {sample["pad"]:.5f}。'),
        ("EdgeFace 输入", "112 × 112 · RGB", Image.fromarray(aligned), "由五点相似变换对齐，用于提取 512 维特征。"),
    ]


def main():
    def font(size, bold=False):
        for name in (("msyhbd.ttc" if bold else "msyh.ttc"), "NotoSansCJK-Regular.ttc"):
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                pass
        raise RuntimeError("Install Microsoft YaHei or Noto Sans CJK")
    sheet = Image.new("RGB", (1120, 852), "#f3f6f6")
    draw = ImageDraw.Draw(sheet)
    draw.text((42,24), "同一张合成图如何进入三个模型", font=font(36,True), fill="#172f34")
    draw.text((44,84), "由 K90 存档的框和关键点在电脑重建输入像素；分数取自原机记录。", font=font(21), fill="#465c61")
    for index,(title, dims, image, caption) in enumerate(images()):
        x, y = 34 + 538*(index%2), 137 + 350*(index//2)
        draw.rounded_rectangle((x,y,x+518,y+328), radius=18, fill="white")
        draw.text((x+18,y+12), title, font=font(25,True), fill="#19383d")
        draw.text((x+18,y+50), dims, font=font(18), fill="#45595c")
        scale = min(480/image.width, 192/image.height)
        preview = image.resize((round(scale*image.width), round(scale*image.height)), Image.Resampling.NEAREST)
        sheet.paste(preview, (x+(518-preview.width)//2,y+84))
        draw.text((x+18,y+290), caption, font=font(18), fill="#263f43")
    sheet.save(ROOT/"docs/reports/course-model-inputs.png")


if __name__ == "__main__":
    main()
