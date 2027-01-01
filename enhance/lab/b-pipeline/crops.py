"""Crops lado a lado: lanczos | IA completa ncnn | salida B. Uso: crops.py out.mp4 tag"""
import subprocess, sys
from PIL import Image
W = "/home/fer/Docs/@fer/handy/enhance/lab/work"
out, tag = sys.argv[1], sys.argv[2]
ref = sys.argv[3] if len(sys.argv) > 3 else None   # opcional: segundo video (p.ej. c2 sin filtro)
for t in (10, 28, 45):
    f = f"{W}/b/cmp/{tag}_{t}.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", out, "-frames:v", "1", f], check=True)
    ims = [Image.open(f"{W}/a1/f/lanczos_{t}.png"), Image.open(f"{W}/a1/f/realesrgan_{t}.png"), Image.open(f)]
    if ref:
        g = f"{W}/b/cmp/ref_{t}.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", ref, "-frames:v", "1", g], check=True)
        ims.insert(2, Image.open(g))
    for name, box in (("cara", (500, 300, 900, 700)), ("full", None)):
        if box is None:
            parts = [i.convert("RGB").resize((i.width // 3, i.height // 3), Image.LANCZOS) for i in ims]
        else:
            parts = [i.convert("RGB").crop(box) for i in ims]
        w = sum(p.width for p in parts); h = parts[0].height
        c = Image.new("RGB", (w, h)); x = 0
        for p in parts: c.paste(p, (x, 0)); x += p.width
        c.save(f"{W}/b/cmp/{tag}_{name}_{t}.png")
