#!/usr/bin/env python
"""Camino B: una sola tuberia en streaming (sin PNG, sin intermedios).

  vidstabdetect (1 pasada) -> [ffmpeg P1: decode, vidstabtransform, grade PRE(+POST), split
      -> (a) escala a entrada IA -> pipe -> OpenVINO (GPU) -> pipe --\
      -> (b) fuente a resolucion completa (yuv420p10le) -> fifo -----+-> ffmpeg final:
            lanczos(b) mezclado con IA al peso w -> [grade POST] -> hevc_vaapi main10 + audio original

uso: PYTHONPATH=<enhance> run.py in.mp4 out.mp4 [--filter invierno|sobrio|none] [--stab none|suave|normal]
     [--model int8|fp16] [--w 0.5] [--size 1184x2560] [--post low|high] [--noai] [--limit N]
"""
import faulthandler; faulthandler.dump_traceback_later(900, exit=True)
import argparse, json, os, queue, re, subprocess, sys, threading, time
from pathlib import Path
import numpy as np

ENH = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ENH))
from enhancer import stabilize                      # noqa: E402
from enhancer.grading import schema, build_pre, build_post, build_graph, ffmpeg_args  # noqa: E402
from enhancer.grading import analysis               # noqa: E402

MODELS = ENH / "lab/a2-openvino/models"
WORK = ENH / "lab/work/b"
FF = "ffmpeg"

ap = argparse.ArgumentParser()
ap.add_argument("inp"); ap.add_argument("out")
ap.add_argument("--filter", default="invierno"); ap.add_argument("--stab", default="suave")
ap.add_argument("--model", default="int8", choices=["int8", "fp16"])
ap.add_argument("--w", type=float, default=0.5)
ap.add_argument("--size", default="1184x2560")
ap.add_argument("--post", default="low", choices=["low", "high"],
                help="low: todo el grade a resolucion fuente antes de dividir; high: PRE antes, POST tras la mezcla")
ap.add_argument("--noai", action="store_true", help="sin IA: solo lanczos (mide el resto)")
ap.add_argument("--vulkan", action="store_true")
ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--nreq", type=int, default=4)
ap.add_argument("--qp", default="22")
ap.add_argument("--fthreads", type=int, default=0)
ap.add_argument("--blendin", default="gbrp", help="formato de la mezcla")
ap.add_argument("--interpol", default="bicubic")
ap.add_argument("--tag", default="")
a = ap.parse_args()

inp = Path(a.inp).resolve(); out = Path(a.out).resolve()
OW, OH = map(int, a.size.split("x"))
WORK.mkdir(parents=True, exist_ok=True)
tag = a.tag or out.stem
T = {}                                              # tiempos por etapa
log = lambda *s: print(f"[{time.time()-T0:7.1f}s]", *s, flush=True)
T0 = time.time()

pr = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames" if False else "-show_entries",
                                         "stream=width,height,r_frame_rate,nb_frames", "-of", "json", inp]))["streams"][0]
SW, SH = int(pr["width"]), int(pr["height"]); FPS = pr["r_frame_rate"]
NF = int(pr["nb_frames"]) if pr.get("nb_frames", "N/A").isdigit() else 0
if a.limit: NF = min(NF, a.limit) if NF else a.limit
IH, IW = (640, 296) if SH > SW else (296, 640)      # entrada IA (media resolucion)
AIH, AIW = IH * 4, IW * 4

def sh(cmd, **kw):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)

# ---------------------------------------------------------------- 1. estabilizacion: analisis
stab_vf = ""
if a.stab != "none":
    st = stabilize.resolve(a.stab)
    wd = WORK / f"stab-{inp.stem}"
    t = time.time()
    def run(cmd, on_line=None, cwd=None):
        p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, cwd=cwd)
        for ln in (p.stdout + p.stderr).splitlines():
            if on_line: on_line(ln)
        if p.returncode: raise SystemExit(p.stderr[-800:])
    cached = stabilize.is_analyzed(wd, st)
    trf = stabilize.analyze(inp, wd, st, run)
    T["stab_detect"] = time.time() - t
    t = time.time()
    zoom = stabilize.probe_zoom(inp, trf, st, run)
    T["stab_zoom"] = time.time() - t
    stab_vf = stabilize.transform_filter(trf.resolve(), st, zoom=zoom).replace("interpol=bicubic", f"interpol={a.interpol}")
    log(f"estabilizacion {a.stab}: detect {T['stab_detect']:.1f}s (cache={cached}) zoom {zoom:.2f}%")

# ---------------------------------------------------------------- 2. filtro de color
pre = post = ""; hw = []
if a.filter != "none":
    fs = schema.load_filters(ENH / "filtros")
    g = fs.filters[a.filter]
    t = time.time()
    pngs = []
    for s in (10, 28, 45):
        p = WORK / f"m_{inp.stem}_{s}.png"
        if not p.exists():
            sh([FF, "-v", "error", "-y", "-ss", s, "-i", inp, "-frames:v", 1, p])
        pngs.append(p)
    meas = analysis.measure_frames(pngs)
    T["measure"] = time.time() - t
    if a.post == "low":
        gr = build_graph(g, meas, vulkan=a.vulkan); pre = gr.chain; hw, _ = ffmpeg_args(gr)
    else:
        gp = build_pre(g, meas, vulkan=a.vulkan); gq = build_post(g, meas, vulkan=a.vulkan)
        pre = gp.chain; post = gq.chain; hw, _ = ffmpeg_args(gp)
    log(f"filtro {a.filter} medido en {T['measure']:.1f}s")

# ---------------------------------------------------------------- 3. grafos
SRCFMT = "yuv420p10le"
fth = ["-filter_threads", str(a.fthreads), "-filter_complex_threads", str(a.fthreads)] if a.fthreads else []
chain = ",".join(x for x in [stab_vf, pre] if x)
head = f"[0:v]{chain + ',' if chain else ''}format={SRCFMT}[g]"
# tuberias anonimas: P1 escribe la fuente en p_src_w (fd 3); Python la reenvia al ffmpeg final por p_fin_r
import fcntl
def mkpipe():
    r, w = os.pipe()
    for fd in (r, w):
        try: fcntl.fcntl(fd, 1031, 4 * 1024 * 1024)      # F_SETPIPE_SZ
        except OSError: pass
    return r, w
p_src_r, p_src_w = mkpipe(); p_fin_r, p_fin_w = mkpipe()
fifo = f"pipe:{p_fin_r}"
lim = ["-frames:v", str(a.limit)] if a.limit else []
if a.noai:
    p1_fc = f"{head};[g]null[s]"
    p1 = [FF, "-v", "error", "-nostdin", "-y", *hw, "-i", inp, "-filter_complex", p1_fc, *fth,
          "-map", "[s]", *lim, "-f", "rawvideo", "-pix_fmt", SRCFMT, f"pipe:{p_src_w}"]
else:
    p1_fc = f"{head};[g]split[a][b];[a]scale={IW}:{IH}:flags=area,format=rgb24[ai];[b]null[s]"
    p1 = [FF, "-v", "error", "-nostdin", "-y", *hw, "-i", inp, "-filter_complex", p1_fc, *fth,
          "-map", "[ai]", *lim, "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1",
          "-map", "[s]", *lim, "-f", "rawvideo", "-pix_fmt", SRCFMT, f"pipe:{p_src_w}"]

BF = a.blendin
up = f"scale={OW}:{OH}:flags=lanczos"
# entradas del ffmpeg final: 0 = fifo fuente (se abre primero para no bloquear a P1), 1 = pipe IA, 2 = audio
if a.noai:
    fc = f"[0:v]{up}" + (f",{post}" if post else "") + ",format=p010le,hwupload[v]"
else:
    aiscale = f"scale={OW}:{OH}:flags=lanczos," if (OW, OH) != (AIW, AIH) else ""
    fc = f"[0:v]{up},format={BF}[s];[1:v]{aiscale}format={BF}[ai];"
    fc += f"[s][ai]blend=all_mode=normal:all_opacity={a.w}"
    fc += (f",{post}" if post else "") + ",format=p010le,hwupload[v]"
enc = ["-map", "[v]", "-map", "2:a?", "-c:a", "copy", "-c:v", "hevc_vaapi", "-profile:v", "main10", "-rc_mode", "CQP",
       "-qp", a.qp, "-compression_level", "1", "-tag:v", "hvc1", "-movflags", "+faststart"]
pf = [FF, "-v", "error", "-nostdin", "-y", "-vaapi_device", "/dev/dri/renderD128",
      "-f", "rawvideo", "-pix_fmt", SRCFMT, "-s", f"{SW}x{SH}", "-r", FPS, "-i", fifo,
      "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{AIW}x{AIH}", "-r", FPS, "-i", "pipe:0",
      "-i", inp, "-filter_complex", fc, *fth, *enc, out]
if a.noai:   # sin pipe IA: entradas 0 = fifo, 1 = audio
    pf = [FF, "-v", "error", "-nostdin", "-y", "-vaapi_device", "/dev/dri/renderD128",
          "-f", "rawvideo", "-pix_fmt", SRCFMT, "-s", f"{SW}x{SH}", "-r", FPS, "-i", fifo,
          "-i", inp, "-filter_complex", fc, *fth, *[("1:a?" if x == "2:a?" else x) for x in enc], out]
log("P1:", " ".join(map(str, p1))[:600]); log("FINAL:", " ".join(map(str, pf))[:900])

# ---------------------------------------------------------------- 4. ejecucion
t_main = time.time()
out.unlink(missing_ok=True)
errs = {}
P1 = subprocess.Popen([str(c) for c in p1], stdout=subprocess.PIPE if not a.noai else None, stderr=subprocess.PIPE,
                      bufsize=IW * IH * 3 * 4 if not a.noai else -1, pass_fds=(p_src_w,))
PF = subprocess.Popen([str(c) for c in pf], stdin=subprocess.PIPE if not a.noai else None, stderr=subprocess.PIPE,
                      bufsize=AIW * AIH * 3 * 4 if not a.noai else -1, pass_fds=(p_fin_r,))
os.close(p_src_w); os.close(p_fin_r)
SFR = SW * SH * 3
srcq = queue.Queue(48)
def src_reader():
    f = os.fdopen(p_src_r, "rb", buffering=0)
    while True:
        buf = bytearray(SFR); mv = memoryview(buf); got = 0
        while got < SFR:
            k = f.readinto(mv[got:])
            if not k: break
            got += k
        if got < SFR: srcq.put(None); return
        srcq.put(buf)
def src_writer():
    f = os.fdopen(p_fin_w, "wb", buffering=0)
    while True:
        b = srcq.get()
        if b is None: break
        try: f.write(b)
        except BrokenPipeError: break
    try: f.close()
    except Exception: pass
threading.Thread(target=src_reader, daemon=True).start()
tsw = threading.Thread(target=src_writer); tsw.start()
def watchdog():
    while PF.poll() is None and P1.poll() is None: time.sleep(0.5)
    time.sleep(1)
    for p in (P1, PF):
        if p.poll() is None and (PF.poll() not in (None, 0) or P1.poll() not in (None, 0)): p.kill()
threading.Thread(target=watchdog, daemon=True).start()
for nm, pp in (("p1", P1), ("final", PF)):
    threading.Thread(target=lambda n=nm, p=pp: errs.__setitem__(n, p.stderr.read().decode()), daemon=True).start()

n = 0
S = dict(read=0.0, wait=0.0, write=0.0, infer_n=0)
if not a.noai:
    import openvino as ov
    xml = MODELS / ("anime-x4-640x296-int8.xml" if a.model == "int8" else "realesr-animevideov3-x4-640x296.xml")
    core = ov.Core()
    m = core.read_model(str(xml))
    ppp = ov.preprocess.PrePostProcessor(m)
    ppp.input().tensor().set_element_type(ov.Type.u8).set_layout(ov.Layout("NHWC"))
    ppp.input().model().set_layout(ov.Layout("NCHW"))
    ppp.input().preprocess().convert_element_type(ov.Type.f32).scale(255.0)
    ppp.output().model().set_layout(ov.Layout("NCHW"))
    ppp.output().postprocess().custom(
        lambda node: ov.opset13.add(ov.opset13.multiply(ov.opset13.clamp(node, 0.0, 1.0), ov.opset13.constant(np.array(255.0, np.float32))), ov.opset13.constant(np.array(0.5, np.float32))).output(0))
    ppp.output().postprocess().convert_element_type(ov.Type.u8)
    ppp.output().postprocess().convert_layout(ov.Layout("NHWC"))
    m = ppp.build()
    cm = core.compile_model(m, "GPU", {"PERFORMANCE_HINT": "THROUGHPUT", "INFERENCE_PRECISION_HINT": "f16"})
    log(f"modelo {xml.name} compilado")
    N = a.nreq
    reqs = [cm.create_infer_request() for _ in range(N)]
    outq = queue.Queue(N * 2); inq = queue.Queue(N * 2)
    fsz = IW * IH * 3

    def reader():
        while True:
            t = time.time(); b = P1.stdout.read(fsz); S["read"] += time.time() - t
            if len(b) < fsz: inq.put(None); return
            inq.put(np.frombuffer(b, np.uint8).reshape(1, IH, IW, 3))
    def writer():
        while True:
            o = outq.get()
            if o is None: break
            t = time.time()
            try: PF.stdin.write(o.tobytes())
            except BrokenPipeError: break
            S["write"] += time.time() - t
        try: PF.stdin.close()
        except Exception: pass
    tr = threading.Thread(target=reader); tw = threading.Thread(target=writer); tr.start(); tw.start()
    pend = []
    def drain(k):
        while len(pend) > k:
            r = pend.pop(0); t = time.time(); r.wait(); S["wait"] += time.time() - t
            outq.put(r.get_output_tensor(0).data.copy())
    t_ai = time.time()
    while True:
        x = inq.get()
        if x is None: break
        while len(pend) >= N: drain(N - 1)
        r = reqs[n % N]; r.start_async({0: x}, share_inputs=False); pend.append(r); n += 1
        if n % 200 == 0: log(f"IA {n} cuadros, {n/(time.time()-t_ai):.2f} fps")
    drain(0); outq.put(None); tw.join(); tr.join()
    T["ai_loop"] = time.time() - t_ai
PF.wait(); P1.wait(); tsw.join(timeout=5)
T["main"] = time.time() - t_main
T["total"] = time.time() - T0
for k, v in errs.items():
    if v.strip(): log(f"stderr {k}: {v.strip()[-500:]}")

# ---------------------------------------------------------------- 5. resumen
pj = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-count_frames", "-show_entries",
    "stream=codec_name,profile,pix_fmt,width,height,nb_read_frames,duration,codec_type", "-of", "json", out]))
nfo = pj["streams"]
frames = next((int(s["nb_read_frames"]) for s in nfo if s["codec_type"] == "video"), 0)
res = dict(tag=tag, filter=a.filter, stab=a.stab, model=a.model, w=a.w, size=a.size, post=a.post, noai=a.noai,
           frames=frames, fps_main=round(frames / T["main"], 2), **{k: round(v, 1) for k, v in T.items()},
           read_wait=round(S["read"], 1), gpu_wait=round(S["wait"], 1), write_block=round(S["write"], 1),
           streams=[{k: s.get(k) for k in ("codec_type", "codec_name", "pix_fmt", "width", "height")} for s in nfo],
           out_bytes=out.stat().st_size)
log("RESULT", json.dumps(res))
with open(ENH / "lab/b-pipeline/results.jsonl", "a") as f: f.write(json.dumps(res) + "\n")
