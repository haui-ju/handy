#!/usr/bin/env python3
"""Baja el peso de fotos y videos cuidando la calidad. Mide cada archivo y decide solo.

Uso:
  optimize.py ENTRADA SALIDA                 carpeta (con subcarpetas) o un solo archivo
  optimize.py ENTRADA SALIDA --quality 97    mas calidad, algo mas de peso
  optimize.py ENTRADA SALIDA --denoise no    nunca limpiar ruido
  optimize.py ENTRADA SALIDA --min-size 5    copia tal cual los videos de menos de 5 MB

ENTRADA: una carpeta (con subcarpetas) o un solo video o imagen.
SALIDA:  siempre una carpeta; dentro se crea optimized/.

Guarda en SALIDA/optimized/ con las mismas carpetas. Nunca modifica el origen.
Copia el original si un video es muy ligero o no baja de peso, si una foto ahorra menos
del 10 %, o si no se puede comprimir bien.
Puedes cortarlo con Ctrl+C: al repetir el comando sigue donde quedo."""
import argparse, fcntl, hashlib, io, json, math, os, re, shutil, signal, statistics, struct
import subprocess, sys, tempfile, threading, time, zlib
from collections import Counter, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

try:
    from PIL import Image, JpegImagePlugin
    from rich.console import Console
    from rich.live import Live
    from rich.text import Text
    from ui import Pantalla, resumen
except ImportError as e:
    sys.exit(f"Falta un componente de Python: {e.name} (se necesitan python-rich y python-pillow)")

VERSION = 1
VIDEO = {".mp4", ".mov", ".m4v", ".3gp", ".3g2", ".mkv", ".avi", ".wmv", ".asf", ".mpg", ".mpeg", ".vob",
         ".webm", ".flv", ".f4v", ".ts", ".mts", ".m2ts", ".ogv", ".divx", ".dv", ".mod", ".tod"}
JPG = {".jpg", ".jpeg", ".jpe", ".jfif"}
FOTO_COPIA = {".heic", ".heif", ".avif", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".jxl", ".jp2", ".mpo",
              ".dng", ".cr2", ".cr3", ".nef", ".arw", ".orf", ".rw2", ".raf", ".pef", ".srw"}
FOTO = JPG | {".png"} | FOTO_COPIA
MODERNOS = {"hevc", "av1", "vp9", "vvc"}
PIX_OK = {"yuv420p", "yuvj420p", "yuv422p", "yuvj422p", "yuv411p", "yuv410p", "yuvj411p", "nv12"}
AUDIO_OK = {"aac", "mp3", "ac3", "eac3", "alac"}
SUB_TEXTO = {"subrip", "ass", "ssa", "webvtt", "mov_text", "text"}
GPU = "/dev/dri/renderD128"
RUIDO = 3          # ruido en zonas lisas: lo normal es 0-1; visible desde ~3
OSCURO = 40        # brillo medio (16-235)
SEG, MUESTRAS = 0.7, 6
MINIMO_MB = 10     # los videos mas ligeros que esto se copian tal cual
AHORRO_FOTO = 0.10 # una foto se optimiza solo si baja al menos esto
VIDEOS_A_LA_VEZ, FOTOS_A_LA_VEZ = 2, 8
Image.MAX_IMAGE_PIXELS = 400_000_000


class Cancelado(Exception):
    pass


class NoConviene(Exception):
    """El archivo se copia tal cual; el mensaje es el motivo."""


# ---------------------------------------------------------------- procesos
parar = threading.Event()
hijos, cerrojo = set(), threading.Lock()


def correr(cmd, cwd=None, entrada=None, avance=None, dur=0):
    """Ejecuta y devuelve (codigo, stdout, stderr). avance(0..1) lee -progress de ffmpeg."""
    if parar.is_set():
        raise Cancelado
    with tempfile.TemporaryFile() as err:
        p = subprocess.Popen(["nice", "-n", "10", *map(str, cmd)], cwd=cwd, stderr=err, stdout=subprocess.PIPE,
                             stdin=subprocess.PIPE if entrada is not None else subprocess.DEVNULL,
                             start_new_session=True)
        with cerrojo:
            hijos.add(p)
        try:
            if parar.is_set():
                p.kill()
            if avance:
                for linea in p.stdout:
                    if linea.startswith(b"out_time_us=") and dur > 0:
                        try:
                            avance(min(1, max(0, int(linea[12:]) / 1e6 / dur)))
                        except ValueError:
                            pass
                p.wait()
                sal = b""
            else:
                sal, _ = p.communicate(entrada)
        finally:
            with cerrojo:
                hijos.discard(p)
        if parar.is_set():
            raise Cancelado
        err.seek(0)
        return p.returncode, sal, err.read().decode(errors="replace")


def ff(*a, **k):
    pr = ["-progress", "pipe:1", "-nostats"] if k.get("avance") else []
    c, sal, err = correr(["ffmpeg", "-nostdin", "-hide_banner", "-y", "-v", "error", *pr, *a], **k)
    if c:
        lineas = [x for x in err.strip().splitlines() if x.strip()] or ["error desconocido"]
        raise RuntimeError(lineas[0][:200])
    return sal.decode(errors="replace"), err


def fallos(err):
    """Lineas que indican daño (los avisos de tiempos repetidos no lo son)."""
    malas = []
    for x in err.splitlines():
        if "monotonic" in x or not x.strip() or "Last message repeated" in x:
            continue
        malas.append(re.sub(r" @ 0x[0-9a-f]+", "", x))
    return malas


def huella(f):
    h = hashlib.sha256()
    with open(f, "rb") as a:
        while b := a.read(1 << 20):
            if parar.is_set():
                raise Cancelado
            h.update(b)
    return h.hexdigest()


# ---------------------------------------------------------------- video
def fraccion(t):
    try:
        a, b = str(t).replace("/", ":").split(":")
        return int(a) / int(b) if int(b) else 0
    except ValueError:
        return 0


def datos(f):
    c, sal, err = correr(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", f])
    if c:
        raise NoConviene("no se puede abrir como video")
    j = json.loads(sal)
    st = j.get("streams", [])
    vs = [s for s in st if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")]
    if not vs:
        raise NoConviene("no contiene imagen de video")
    s = vs[0]
    giro = next((int(float(x["rotation"])) for x in s.get("side_data_list", []) if "rotation" in x), 0)
    w, h = s.get("width", 0), s.get("height", 0)
    dar = (w / h if h else 0) * (fraccion(s.get("sample_aspect_ratio", "1:1")) or 1)
    c, sal, _ = correr(["ffprobe", "-v", "error", "-select_streams", s["index"], "-show_entries",
                        "packet=pts_time,flags", "-of", "csv=p=0", f])
    pts, n = [], 0
    for x in sal.decode(errors="replace").splitlines():
        p = x.split(",")
        if len(p) > 1 and "D" in p[1]:
            continue
        n += 1
        try:
            pts.append(float(p[0]))
        except ValueError:
            pass
    pts.sort()
    dur = float(j["format"].get("duration") or 0) or (pts[-1] - pts[0] if pts else 0)
    return {"s": s, "i": s["index"], "nv": len(vs), "dur": dur, "n": n, "pts": pts, "w": w, "h": h, "giro": giro,
            "dar": 1 / dar if dar and giro % 180 else dar, "pix": s.get("pix_fmt"), "codec": s["codec_name"],
            "vista": (h, w) if giro % 180 else (w, h),
            "audio": [x for x in st if x["codec_type"] == "audio"],
            "subs": [x for x in st if x["codec_type"] == "subtitle"],
            "otros": sum(x["codec_type"] in ("data", "attachment") for x in st),
            "tags": {k.lower(): v for k, v in j["format"].get("tags", {}).items()},
            "entrelazado": s.get("field_order") in ("tt", "bb", "tb", "bt"),
            "hdr": s.get("color_transfer") in ("smpte2084", "arib-std-b67")}


def hay_gpu():
    try:
        ff("-vaapi_device", GPU, "-f", "lavfi", "-i", "color=s=640x360:d=0.2", "-vf", "format=nv12,hwupload",
           "-c:v", "hevc_vaapi", "-qp", 24, "-f", "null", "-")
        return True
    except RuntimeError:
        return False


class Video:
    def __init__(self, src, tmp, gpu, a, etapa):
        self.src, self.tmp, self.a, self.etapa = src, tmp, a, etapa
        self.d = d = datos(src)
        if d["hdr"]:
            raise NoConviene("color HDR, comprimirlo asi podria dañarlo")
        if d["codec"] in MODERNOS:
            raise NoConviene(f"ya usa un formato moderno ({d['codec']})")
        if d["pix"] not in PIX_OK:
            raise NoConviene(f"formato de color especial ({d['pix']})")
        if d["nv"] > 1:
            raise NoConviene("tiene varias pistas de video")
        if any(x["codec_name"] not in SUB_TEXTO for x in d["subs"]):
            raise NoConviene("tiene subtitulos que MP4 no admite")
        if not d["n"] or d["dur"] <= 0:
            raise NoConviene("no tiene fotogramas legibles")
        self.base = []                      # filtros obligatorios, tambien en la referencia
        if d["entrelazado"]:
            self.base.append("bwdif=mode=send_field:deint=all")
        if d["w"] % 2 or d["h"] % 2:
            self.base.append("scale=ceil(iw/2)*2:ceil(ih/2)*2:flags=lanczos,setsar=" +
                             (d["s"].get("sample_aspect_ratio", "1:1").replace(":", "/")
                              if fraccion(d["s"].get("sample_aspect_ratio", "1:1")) else "1"))
        # caminos: gpu completa -> gpu con decodificacion normal -> procesador
        self.caminos = ["cpu"]
        if gpu:
            self.caminos.insert(0, "sw")
            if d["codec"] == "h264" and d["pix"] in ("yuv420p", "nv12") and not self.base:
                self.caminos.insert(0, "hw")
        self.limpiar = ""

    def filtros(self):
        return self.base + ([self.limpiar] if self.limpiar else [])

    def codificar(self, dst, q, corte=(), final=False, avance=None):
        while True:
            m = self.caminos[0]
            try:
                return self._codificar(m, dst, q, corte, final, avance)
            except RuntimeError:
                if len(self.caminos) == 1:
                    raise
                self.caminos.pop(0)

    def _codificar(self, m, dst, q, corte, final, avance):
        d, f = self.d, self.filtros()
        ent = [*corte, "-i", self.src]
        if m == "hw" and not f:
            ent = ["-hwaccel", "vaapi", "-hwaccel_device", GPU, "-hwaccel_output_format", "vaapi"] + ent
        elif m != "cpu":
            ent = ["-vaapi_device", GPU] + ent
            f = f + ["scale=out_range=tv", "format=nv12", "hwupload"]
        else:
            f = f + ["scale=out_range=tv", "format=yuv420p"]
        cod = ["-c:v", "libx265", "-preset", "fast", "-crf", q, "-x265-params", "log-level=error:pools=6"] \
            if m == "cpu" else ["-c:v", "hevc_vaapi", "-rc_mode", "CQP", "-qp", q]
        pistas = ["-map", f"0:{d['i']}"]
        if final:
            for k, x in enumerate(d["audio"]):
                pistas += ["-map", f"0:{x['index']}"]
                if x["codec_name"] in AUDIO_OK:
                    pistas += [f"-c:a:{k}", "copy"]
                else:
                    ch = int(x.get("channels") or 2)
                    tasa = int(x.get("sample_rate") or 48000)
                    kb = min(96 * ch if ch > 1 else 128, max(24, tasa * 5 * ch // 1000))
                    pistas += [f"-c:a:{k}", "aac", f"-b:a:{k}", f"{kb}k"]
            for x in d["subs"]:
                pistas += ["-map", f"0:{x['index']}"]
            pistas += ["-c:s", "mov_text", "-map_metadata", 0, "-map_chapters", 0]
        _, err = ff(*ent, *pistas, *(["-vf", ",".join(f)] if f else []), *cod, "-tag:v", "hvc1",
                    "-fps_mode", "passthrough", "-enc_time_base:v", "1:90000", "-video_track_timescale", 90000,
                    "-movflags", "+faststart+use_metadata_tags", "-f", "mp4", dst, avance=avance, dur=d["dur"])
        return err

    def nota(self, nuevo, corte=(), salto=3, final=False, avance=None):
        """VMAF: parecido con el original (ya limpio, si se limpia) segun el ojo. (nota, errores)"""
        n = "settb=AVTB,setpts=N/30/TB"
        reg = f"{Path(nuevo).stem}.json"
        # si se entrelazo/escalo, la referencia pasa por los mismos filtros
        ref = ",".join(self.filtros() + ["scale=out_range=tv", "format=yuv420p", n])
        graf = f"[0:v]{n},format=yuv420p[a];[1:{self.d['i']}]{ref}[b];" \
               f"[a][b]libvmaf=n_threads=6:n_subsample={salto}:log_fmt=json:log_path={reg}[o]"
        extra = ["-map", "1:a?", "-f", "null", "-"] if final and self.d["audio"] else []
        _, err = ff("-i", nuevo, *corte, "-i", self.src, "-filter_complex", graf, "-map", "[o]", "-fps_mode",
                    "passthrough", "-f", "null", "-", *extra, cwd=self.tmp, avance=avance, dur=self.d["n"] / 30)
        j = json.loads((self.tmp / reg).read_text())
        (self.tmp / reg).unlink()
        return j["pooled_metrics"]["vmaf"]["mean"], fallos(err)

    def mirar(self, cortes):
        def medir(c):
            return ff(*c[:2], "-i", self.src, "-map", f"0:{self.d['i']}", "-frames:v", 2, "-vf", MEDIR,
                      "-f", "null", "-")[0]
        with ThreadPoolExecutor(3) as ex:
            return luz_ruido("".join(ex.map(medir, cortes)))

    def hacer(self, dst):
        d, a = self.d, self.a
        self.etapa("analizando", 0)
        if d["dur"] < SEG * MUESTRAS * 1.5:
            cortes = [()]
            luz, ruido = self.mirar([("-ss", f"{d['dur'] * p:.2f}") for p in (0, .3, .6)])
        else:
            cortes = [("-ss", f"{d['dur'] * (i + .5) / MUESTRAS - SEG / 2:.2f}", "-t", str(SEG))
                      for i in range(MUESTRAS)]
            luz, ruido = self.mirar(cortes[::2])
        self.limpiar = filtro_ruido(a, ruido)
        if self.limpiar and self.caminos[0] == "hw":
            self.caminos.pop(0)
        meta = min(98, a.quality + (2 if luz < OSCURO else 0))
        qa, qb = (17, 23)
        hechas = [0]
        pesos = {}

        def muestra(x):
            q, i = x
            m = self.tmp / f"m{q}_{i}.mp4"
            self.codificar(m, q, cortes[i])
            v = self.nota(m, cortes[i], 3 if cortes[i] else 6)[0]
            pesos[x] = m.stat().st_size
            m.unlink()
            hechas[0] += 1
            self.etapa("probando calidad", .3 * hechas[0] / (2 * len(cortes)))
            return v

        with ThreadPoolExecutor(4) as ex:
            v = list(ex.map(muestra, [(q, i) for q in (qa, qb) for i in range(len(cortes))]))
        k = len(cortes)
        va, vb = statistics.mean(v[:k]), statistics.mean(v[k:])
        pend = max(.3, (va - vb) / (qb - qa))
        q = min(30, max(10, int(qa + (va - meta) / pend)))
        # si las muestras ya dicen que pesara mucho mas que el original, no perder tiempo
        seg = d["dur"] if not cortes[0] else SEG * k
        pa, pb = (sum(pesos[q_, i] for i in range(k)) for q_ in (qa, qb))
        previsto = pa * (pb / pa) ** ((q - qa) / (qb - qa)) / seg * d["dur"]
        if previsto > self.src.stat().st_size * 1.5:
            raise NoConviene("ya esta muy comprimido")

        parcial = self.tmp / "final.mp4"
        for vuelta in range(4):
            otra = f" ({vuelta + 1}a vez)" if vuelta else ""
            err = self.codificar(parcial, q, final=True, avance=lambda x: self.etapa("comprimiendo" + otra, .3 + .35 * x))
            nota, malas = self.nota(parcial, salto=8 if d["n"] > 200 else 2, final=True,
                                    avance=lambda x: self.etapa("verificando" + otra, .65 + .35 * x))
            malas += fallos(err)
            if malas:
                raise NoConviene(f"el original tiene {len(malas)} errores de lectura", malas[:5])
            if nota >= meta - .5 or q <= 10:
                break
            q = max(10, q - min(3 + 2 * vuelta, max(1, round((meta - nota) / pend))))
        if d["tags"].get("location"):
            poner_ubicacion(parcial, d["tags"]["location"])
        self.verificar(parcial, nota, meta)
        info = [f"nota {nota:.1f}", f"q{q}", {"hw": "grafica", "sw": "grafica", "cpu": "procesador"}[self.caminos[0]]]
        info += [f"ruido {ruido:.0f}, limpiado"] if self.limpiar else []
        info += ["desentrelazado"] if d["entrelazado"] else []
        info += [f"{d['otros']} pista(s) de datos no incluidas"] if d["otros"] else []
        os.replace(parcial, dst)
        return ", ".join(info), bool(self.limpiar)

    def verificar(self, f, nota, meta):
        d, n = self.d, datos(f)
        doble = 2 if d["entrelazado"] else 1
        mal = []
        if abs(n["n"] - d["n"] * doble) > (1 if doble == 2 else 0):
            mal.append(f"fotogramas {n['n']} en vez de {d['n'] * doble}")
        elif doble == 1 and len(d["pts"]) == len(n["pts"]) and d["pts"]:
            desvio = max(abs((x - d["pts"][0]) - (y - n["pts"][0])) for x, y in zip(d["pts"], n["pts"]))
            if desvio > .012:
                mal.append(f"los tiempos cambian {desvio * 1000:.0f} ms")
        if abs(n["dur"] - d["dur"]) > .25:
            mal.append("cambia la duracion")
        if tuple(x + x % 2 for x in d["vista"]) != n["vista"] or abs(n["dar"] - d["dar"]) > .02 * max(d["dar"], .1):
            mal.append("cambia el tamaño u orientacion")
        if len(n["audio"]) != len(d["audio"]) or len(n["subs"]) != len(d["subs"]):
            mal.append("faltan pistas de audio o subtitulos")
        if nota < meta - .5:
            mal.append(f"no alcanza la calidad ({nota:.1f} de {meta:g})")
        if mal:
            raise NoConviene("; ".join(mal))


def poner_ubicacion(f, lugar):
    """Agrega la ubicacion como la guardan los celulares (moov/udta/©xyz)."""
    lugar = lugar.encode("ascii", "ignore")
    caja = struct.pack(">I4sHH", 12 + len(lugar), b"\xa9xyz", len(lugar), 0x15C7) + lugar
    b = Path(f)
    with open(b, "rb") as a:
        pos, fin = 0, b.stat().st_size
        while pos < fin:
            a.seek(pos)
            cab = a.read(16)
            t, tipo = struct.unpack(">I4s", cab[:8])
            if t == 1:
                t = struct.unpack(">Q", cab[8:])[0]
            if t < 8:
                return
            if tipo == b"moov":
                break
            if tipo == b"mdat":
                return                       # moov al final: no es lo que genera ffmpeg aqui
            pos += t
        else:
            return
        a.seek(pos)
        moov = bytearray(a.read(t))

    def cajas(i, j):
        while i + 8 <= j:
            n = struct.unpack(">I", moov[i:i + 4])[0]
            if n < 8:
                return
            yield i, n, bytes(moov[i + 4:i + 8])
            i += n
    udta = next(((i, n) for i, n, x in cajas(8, len(moov)) if x == b"udta"), None)
    delta = len(caja) + (0 if udta else 8)

    def mover(i, j):
        for p, n, x in cajas(i, j):
            if x in (b"trak", b"mdia", b"minf", b"stbl"):
                mover(p + 8, p + n)
            elif x in (b"stco", b"co64"):
                k = struct.unpack(">I", moov[p + 12:p + 16])[0]
                fmt = f">{k}{'I' if x == b'stco' else 'Q'}"
                v = struct.unpack_from(fmt, moov, p + 16)
                struct.pack_into(fmt, moov, p + 16, *(y + delta for y in v))
    mover(8, len(moov))
    if udta:
        i, n = udta
        if b"\xa9xyz" in moov[i:i + n]:
            return
        moov[i:i + 4] = struct.pack(">I", n + len(caja))
        moov[i + n:i + n] = caja
    else:
        moov += struct.pack(">I4s", 8 + len(caja), b"udta") + caja
    moov[:4] = struct.pack(">I", len(moov))
    nuevo = b.with_name("ubic.mp4")
    with open(b, "rb") as a, open(nuevo, "wb") as s:
        s.write(a.read(pos))
        s.write(moov)
        a.seek(pos + t)
        shutil.copyfileobj(a, s, 1 << 20)
    os.replace(nuevo, b)


# ---------------------------------------------------------------- medicion comun
MEDIR = ("signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-,format=gray,crop=iw/2:ih/2,"
         "convolution=0m='1 -2 1 -2 4 -2 1 -2 1':0rdiv=1:0bias=0,scale=max(8\\,iw/16):max(8\\,ih/16):flags=area,"
         "signalstats,metadata=print:key=lavfi.signalstats.YLOW:file=-")


def luz_ruido(t):
    luz = [float(x) for x in re.findall(r"YAVG=([\d.]+)", t)]
    ruido = [float(x) for x in re.findall(r"YLOW=([\d.]+)", t)]
    if not luz or not ruido:
        return 128, 0
    return statistics.mean(luz), statistics.mean(ruido)


def filtro_ruido(a, ruido):
    if a.denoise == "si" or (a.denoise == "auto" and ruido >= RUIDO):
        return f"fftdnoiz=sigma={min(10, max(4, ruido)):.1f}"
    return ""


# ---------------------------------------------------------------- fotos
def partes_jpg(b):
    """Separa un JPG en (segmentos de datos, fin de la imagen). Los datos adjuntos van despues."""
    if b[:2] != b"\xff\xd8":
        raise NoConviene("no es un JPG de verdad")
    i, seg = 2, []
    while True:
        while b[i:i + 1] == b"\xff" and b[i + 1:i + 2] == b"\xff":
            i += 1
        if i + 4 > len(b) or b[i] != 0xFF:
            raise NoConviene("el JPG esta dañado")
        m, n = b[i + 1], struct.unpack(">H", b[i + 2:i + 4])[0]
        if m == 0xD9:
            return seg, i + 2
        if 0xE0 <= m <= 0xEF or m == 0xFE:
            seg.append((m, b[i:i + 2 + n]))
        i += 2 + n
        if m == 0xDA:                          # datos de imagen: buscar el siguiente marcador
            while True:
                i = b.find(b"\xff", i)
                if i < 0 or i + 1 >= len(b):
                    raise NoConviene("el JPG esta incompleto")
                if b[i + 1] == 0 or 0xD0 <= b[i + 1] <= 0xD7:
                    i += 2
                elif b[i + 1] == 0xFF:
                    i += 1
                else:
                    break
            if b[i + 1] == 0xD9:
                return seg, i + 2


def mosaico(im):
    """Seis recortes repartidos por la foto, alineados con los bloques del JPG: se comprimen
    igual que la foto completa y permiten medir la calidad mucho mas rapido."""
    w, h = im.size
    if w <= 1920 and h <= 1280:
        return im.crop((0, 0, w // 2 * 2, h // 2 * 2))
    tw, th = min(640, w // 3 // 16 * 16), min(640, h // 2 // 16 * 16)
    m = Image.new(im.mode, (tw * 3, th * 2))
    for y in range(2):
        for x in range(3):
            a, b = (w - tw) * x // 2 // 16 * 16, (h - th) * (1 + 2 * y) // 4 // 16 * 16
            m.paste(im.crop((a, b, a + tw, b + th)), (x * tw, y * th))
    return m


def nota_foto(ref, x, tmp):
    """VMAF entre dos imagenes. Sin movimiento el maximo es 97.43, asi que se lleva a 100."""
    w, h = ref.size
    ff("-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{w}x{h * 2}", "-i", "pipe:0", "-filter_complex",
       f"[0:v]split[p][q];[p]crop={w}:{h}:0:0,format=yuv420p[b];[q]crop={w}:{h}:0:{h},format=yuv420p[a];"
       "[a][b]libvmaf=n_threads=2:log_fmt=json:log_path=foto.json", "-f", "null", "-", cwd=tmp,
       entrada=ref.convert("L").tobytes() + x.convert("L").tobytes())
    return min(100, json.loads((tmp / "foto.json").read_text())["pooled_metrics"]["vmaf"]["mean"] / .97428)


def hacer_jpg(src, dst, tmp, a, etapa):
    etapa("analizando", 0)
    b = src.read_bytes()
    seg, fin = partes_jpg(b)
    if any(m == 0xE2 and s[4:8] == b"MPF\0" for m, s in seg) or any(b"hdrgm:" in s for m, s in seg if m == 0xE1):
        raise NoConviene("lleva datos HDR o varias imagenes dentro")
    im = Image.open(io.BytesIO(b))
    if im.format != "JPEG" or im.mode not in ("RGB", "L"):
        raise NoConviene(f"formato de color especial ({im.mode})")
    c, _, err = correr(["djpeg", "-strict", "-grayscale", "-outfile", "/dev/null", src])
    if c:
        raise NoConviene("el original tiene errores de lectura", err.strip().splitlines()[:2])
    muestreo = JpegImagePlugin.get_sampling(im)
    im.load()
    w, h = im.size
    if min(w, h) < 64:
        raise NoConviene("es muy pequeña")
    muestra = mosaico(im)
    luz, ruido = luz_ruido(ff("-f", "rawvideo", "-pix_fmt", "gray", "-s", "{}x{}".format(*muestra.size), "-i", "pipe:0",
                              "-vf", MEDIR, "-f", "null", "-", entrada=muestra.convert("L").tobytes())[0])
    limpiar = filtro_ruido(a, ruido)
    if limpiar:
        etapa("limpiando ruido", .2)
        ff("-noautorotate", "-f", "jpeg_pipe", "-i", src, "-vf", limpiar + ",format=" +
           ("gray" if im.mode == "L" else "rgb24"), "-c:v", "pgm" if im.mode == "L" else "ppm",
           "-f", "image2pipe", tmp / "limpia.ppm")
        im = Image.open(tmp / "limpia.ppm")
        im.load()
        (tmp / "limpia.ppm").unlink()
        if im.size != (w, h):
            raise NoConviene("la limpieza cambio el tamaño")
        muestra = mosaico(im)
    meta = min(98, a.quality + (2 if luz < OSCURO else 0))
    etapa("probando calidad", .3)
    im.info.clear()
    muestra.info.clear()

    def guardar(x, q, **k):
        s = io.BytesIO()
        x.save(s, "JPEG", quality=q, subsampling=max(0, muestreo), **k)
        return s.getvalue()

    bajo, alto, elegido = 85, 96, None        # la calidad mas baja que cumple la nota
    while bajo <= alto:
        q = (bajo + alto) // 2
        if nota_foto(muestra, Image.open(io.BytesIO(guardar(muestra, q))), tmp) >= meta:
            elegido, alto = q, q - 1
        else:
            bajo = q + 1
        etapa("probando calidad", min(.8, .8 - (alto - bajo) * .03))
    if elegido is None:
        raise NoConviene("no se puede aligerar sin perder calidad")
    etapa("guardando", .9)
    x = guardar(im, elegido, optimize=True, progressive=True)
    # datos originales byte por byte (EXIF, GPS, perfil de color, XMP...) y adjuntos al final
    propios = [s for m, s in seg if m != 0xEE]
    i = 2
    while x[i] == 0xFF and (0xE0 <= x[i + 1] <= 0xEF or x[i + 1] == 0xFE):
        i += 2 + struct.unpack(">H", x[i + 2:i + 4])[0]
    y = x[:2] + b"".join(propios) + x[i:] + b[fin:]
    dst.write_bytes(y)
    n = Image.open(dst)                        # comprobar el archivo ya escrito
    n.load()
    final = nota_foto(muestra, mosaico(n), tmp)
    if n.size != (w, h) or n.mode != im.mode or final < meta - .5 or partes_jpg(y)[0] != [(s[1], s) for s in propios]:
        raise NoConviene("la verificacion no coincide")
    if correr(["djpeg", "-strict", "-grayscale", "-outfile", "/dev/null", dst])[0]:
        raise NoConviene("la verificacion no coincide")
    info = f"nota {final:.1f}, calidad {elegido}" + (f", ruido {ruido:.0f}, limpiado" if limpiar else "")
    return info + (", con datos adjuntos" if len(b) - fin > 16 else ""), bool(limpiar)


def hacer_png(src, dst, tmp, a, etapa):
    etapa("comprimiendo sin perdida", .1)
    b = src.read_bytes()
    if b[:8] != b"\x89PNG\r\n\x1a\n":
        raise NoConviene("no es un PNG de verdad")
    i, tr = 8, []
    while i < len(b):
        if i + 12 > len(b):
            raise NoConviene("el PNG esta incompleto")
        n, t = struct.unpack(">I4s", b[i:i + 8])
        c = b[i + 8:i + 8 + n]
        if len(c) != n or struct.unpack(">I", b[i + 8 + n:i + 12 + n] or b"\0" * 4)[0] != zlib.crc32(t + c):
            raise NoConviene("el PNG esta dañado")
        tr.append((t, c))
        i += 12 + n
        if t == b"IEND":
            break
    cola = b[i:]
    if any(t == b"acTL" for t, _ in tr):
        raise NoConviene("es un PNG animado")
    if tr[-1][0] != b"IEND":
        raise NoConviene("el PNG esta incompleto")
    try:
        crudo = zlib.decompress(b"".join(c for t, c in tr if t == b"IDAT"))
        im = Image.open(io.BytesIO(b))
        im.load()
    except (zlib.error, OSError, SyntaxError):
        raise NoConviene("el PNG esta dañado")

    def comprimir(datos_, est, nivel=6):
        z, r = zlib.compressobj(nivel, zlib.DEFLATED, 15, 9, est), []
        for k in range(0, len(datos_), 1 << 20):
            if parar.is_set():
                raise Cancelado
            r.append(z.compress(datos_[k:k + (1 << 20)]))
        return b"".join(r) + z.flush()
    # pruebas rapidas; al final se repite a fondo solo la mejor
    ideas = [(crudo, zlib.Z_DEFAULT_STRATEGY), (crudo, zlib.Z_FILTERED)]
    etapa("comprimiendo sin perdida", .5)
    ihdr = tr[0][1]
    ancho, alto, prof, color, _, _, entre = struct.unpack(">IIBBBBB", ihdr)
    canales = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color]
    if not entre and prof == 8:                # probar otros filtros sobre los mismos pixeles
        try:
            s = io.BytesIO()
            if color == 3:                     # paleta: indices sin filtrar
                pix = im.tobytes()
                if len(pix) == ancho * alto:
                    ideas.append((b"".join(b"\0" + pix[k * ancho:(k + 1) * ancho] for k in range(alto)), 0))
            elif im.mode in ("RGB", "RGBA", "L", "LA") and len(im.getbands()) == canales:
                im.save(s, "PNG", compress_level=1)
                z, i, ih = s.getvalue(), 8, None
                id_ = b""
                while i < len(z):
                    n, t = struct.unpack(">I4s", z[i:i + 8])
                    if t == b"IHDR":
                        ih = z[i + 8:i + 8 + n]
                    elif t == b"IDAT":
                        id_ += z[i + 8:i + 8 + n]
                    i += 12 + n
                if ih == ihdr:
                    ideas.append((zlib.decompress(id_), zlib.Z_DEFAULT_STRATEGY))
        except OSError:
            pass
    def trozo(x):                              # tres muestras de 1 MB
        n = len(x)
        return x if n <= 3 << 20 else b"".join(x[n * k // 4:(n * k // 4) + (1 << 20)] for k in (1, 2, 3))
    mejor = min(ideas, key=lambda x: len(comprimir(trozo(x[0]), x[1])))
    etapa("comprimiendo sin perdida", .7)
    mejor = comprimir(*mejor, 9 if len(crudo) < 4 << 20 else 7)   # mas nivel tarda muchisimo y casi no gana
    sal, puesto = [b[:8]], False
    for t, c in tr:                            # todo lo demas se conserva igual
        if t == b"IDAT":
            if puesto:
                continue
            c, puesto = mejor, True
        sal.append(struct.pack(">I4s", len(c), t) + c + struct.pack(">I", zlib.crc32(t + c)))
    y = b"".join(sal) + cola
    etapa("verificando", .9)
    n = Image.open(io.BytesIO(y))
    n.load()
    if n.mode != im.mode or n.size != im.size or n.tobytes() != im.tobytes():
        raise NoConviene("la verificacion no coincide")
    dst.write_bytes(y)
    return "sin perdida", False


# ---------------------------------------------------------------- plan de trabajo
def tipo_de(p):
    e = p.suffix.lower()
    if e in FOTO:
        return "foto"
    if e in VIDEO:
        if e in (".ts", ".mod"):               # tambien son codigo o musica: mirar el contenido
            try:
                with open(p, "rb") as f:
                    c = f.read(4)
                if c[:1] != b"\x47" and c != b"\0\0\x01\xba":
                    return None
            except OSError:
                return None
        return "video"
    return None


def buscar(raiz):
    if raiz.is_file():
        return ([raiz] if tipo_de(raiz) else []), 0 if tipo_de(raiz) else 1, []
    salen, ignorados, errores = [], 0, []
    for d, subs, fs in os.walk(raiz, onerror=lambda e: errores.append(str(e))):
        ocultas = [s for s in subs if s.startswith(".")]
        ignorados += len(ocultas)
        subs[:] = sorted(s for s in subs if not s.startswith("."))
        for f in sorted(fs):
            p = Path(d) / f
            if f.startswith(".") or p.is_symlink() or not p.is_file() or not tipo_de(p):
                ignorados += 1
            else:
                salen.append(p)
    return salen, ignorados, errores


def nombres(archivos, base):
    """Destino optimizado de cada archivo, sin que dos choquen."""
    naturales = {str(p.relative_to(base)) for p in archivos}
    usados, sal = set(naturales), {}
    for p in archivos:
        rel = p.relative_to(base)
        if tipo_de(p) != "video" or rel.suffix.lower() == ".mp4":
            sal[p] = rel
            continue
        x = rel.with_suffix(".mp4")
        if str(x) in usados:
            x = rel.with_name(rel.name + ".mp4")
        if str(x) in usados:
            x = rel.with_name(f"{rel.name}.{hashlib.sha256(str(rel).encode()).hexdigest()[:6]}.mp4")
        usados.add(str(x))
        sal[p] = x
    return sal


class Registro:
    def __init__(self, f):
        self.f, self.d = f, {}
        if f.exists():
            for x in f.read_text(errors="replace").splitlines():
                try:
                    j = json.loads(x)
                    self.d[j["origen"]] = j
                except (ValueError, KeyError):
                    pass

    def poner(self, j):
        with cerrojo:
            self.d[j["origen"]] = j
            with open(self.f, "a") as a:
                a.write(json.dumps(j, ensure_ascii=True) + "\n")


def marca(st):
    return [st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_ino]


# ---------------------------------------------------------------- consola
def mb(n):
    return f"{n / 1e9:.2f} GB" if abs(n) >= 1e9 else f"{n / 1e6:.1f} MB" if abs(n) >= 1e6 or not n else f"{n / 1e3:.0f} KB"


def rato(s):
    s = int(s)
    return f"{s // 3600} h {s % 3600 // 60:02d} min" if s >= 3600 else f"{s // 60} min {s % 60:02d} s" if s >= 60 else f"{s} s"


def visible(t):
    return "".join(c if c.isprintable() else "?" for c in str(t))


def corto(t, n):
    t = visible(t)
    return t if len(t) <= n else "…" + t[-(n - 1):]


class Panel_:
    def __init__(self, con, titulo, trabajos, listos):
        self.con, self.titulo, self.t0 = con, titulo, time.time()
        self.total, self.hechos = len(trabajos) + listos, listos
        self.listos = listos
        self.falta = Counter()
        for t in trabajos:
            self.falta[t["tipo"]] += t["peso"]
        self.bytes, self.todo = 0, sum(self.falta.values())
        self.activos, self.n = {}, Counter()
        self.antes = self.ahora = 0
        self.vel = {"foto": 12e6, "video": 2.8e6}   # bytes/s; se corrige con lo real
        self.marcas = {}
        self.pantalla, self.fin = Pantalla(con), deque(maxlen=50)

    def etapa(self, k, texto, x):
        with cerrojo:
            if k in self.activos:
                self.activos[k][1:] = [texto, x]

    def empezar(self, k, t):
        with cerrojo:
            self.activos[k] = [t, "abriendo", 0]
            self.marcas.setdefault(t["tipo"], [time.time(), 0])

    def acabar(self, k, t, estado, antes, ahora, motivo=""):
        with cerrojo:
            self.activos.pop(k, None)
            self.falta[t["tipo"]] -= t["peso"]
            self.bytes += t["peso"]
            self.hechos += 1
            self.n[estado] += 1
            self.antes += antes
            self.ahora += ahora
            icono, color, texto = {
                "OPTIMIZADO": ("✓", "green", f"{mb(antes)} → {mb(ahora)}  -{1 - ahora / max(1, antes):.0%}"),
                "COPIADO": ("=", "yellow", f"copiado · {visible(motivo)}"),
                "FALLIDO": ("✗", "red", visible(motivo) or "fallido")}.get(estado, ("✓", "green", "ya estaba hecho"))
            self.fin.appendleft((icono, color, visible(t["rel"]), texto))
            m = self.marcas[t["tipo"]]
            m[1] += t["peso"]
            pasado = time.time() - m[0]
            if pasado > 5:
                self.vel[t["tipo"]] = max(1e4, m[1] / pasado)

    def resta(self):
        s = 0
        for tipo, f in self.falta.items():
            avance = sum(v[2] * v[0]["peso"] for v in self.activos.values() if v[0]["tipo"] == tipo)
            s += max(0, f - avance) / self.vel[tipo]
        return s

    def __rich__(self):
        with cerrojo:
            act = [list(v) for v in self.activos.values()]
            hecho = self.bytes + sum(v[2] * v[0]["peso"] for v in act)
            resta = self.resta()
            n, antes, ahora, fin = Counter(self.n), self.antes, self.ahora, list(self.fin)
        c = [("✓", "optimizados", n["OPTIMIZADO"], "green"), ("=", "copiados", n["COPIADO"], "yellow"),
             ("✗", "fallidos", n["FALLIDO"], "red" if n["FALLIDO"] else "grey70"),
             ("", "ahorrados", mb(antes - ahora), "green")]
        return self.pantalla.dibujar(
            "OPTIMIZE", visible(self.titulo), hecho / self.todo if self.todo else 1, self.hechos, self.total,
            resta if time.time() - self.t0 > 3 else None, c,
            [(visible(x["rel"]), etapa, q) for x, etapa, q in act], fin,
            "Deteniendo y guardando el avance…" if parar.is_set() else "Ctrl+C para pausar",
            FOTOS_A_LA_VEZ if self.falta["foto"] > 0 else VIDEOS_A_LA_VEZ)


# ---------------------------------------------------------------- principal
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("entrada", type=Path, help="carpeta, video o imagen")
    p.add_argument("salida", type=Path, help="carpeta donde se crea optimized/")
    p.add_argument("--quality", type=float, default=95, help="parecido con el original, de 70 a 98 (95)")
    p.add_argument("--denoise", choices=["auto", "si", "no"], default="auto",
                   help="limpiar ruido: solo si lo detecta (auto), siempre o nunca")
    p.add_argument("--min-size", type=float, default=MINIMO_MB, metavar="MB",
                   help=f"copia tal cual los videos que pesen menos de estos MB; 0 los optimiza todos ({MINIMO_MB})")
    a = p.parse_args()
    con = Console(highlight=False)

    def salir(t):
        con.print(Text(t, "red"))
        sys.exit(1)
    if not 70 <= a.quality <= 98:
        salir("--quality debe estar entre 70 y 98")
    if not 0 <= a.min_size < math.inf:
        salir("--min-size debe ser 0 o más")
    minimo = a.min_size * 1e6
    for x in ("ffmpeg", "ffprobe", "djpeg"):
        if not shutil.which(x):
            salir(f"Falta el programa {x}")
    ruta = a.entrada.expanduser()
    if not ruta.exists():
        salir(f"No existe: {ruta}")
    ruta, salida = ruta.resolve(), a.salida.expanduser().resolve()
    if salida.exists() and not salida.is_dir():
        salir("La salida debe ser una carpeta, no un archivo")
    opt, rep = salida / "optimized", salida / "repaired"
    carpeta = ruta if ruta.is_dir() else ruta.parent
    if ruta.is_dir() and (opt.is_relative_to(ruta) or ruta.is_relative_to(opt)) or ruta.is_relative_to(opt):
        salir("El origen y la carpeta de resultados no pueden estar uno dentro del otro.\n"
              f"Origen: {ruta}\nResultados: {opt}")
    try:
        opt.mkdir(parents=True, exist_ok=True)
        candado = open(opt / ".optimize.lock", "w")
    except OSError as e:
        salir(f"No puedo escribir en {opt}: {e.strerror}")
    try:
        fcntl.flock(candado, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        salir("Ya hay otro optimize.py trabajando en esa carpeta")

    # a donde va: dentro de repaired se respeta su estructura; si no, una carpeta por origen
    if carpeta.is_relative_to(rep):
        base, prefijo = rep, Path()
    elif carpeta.name == "repaired":
        base, prefijo = carpeta, Path()
    else:
        base, nombre = carpeta, carpeta.name or "origen"
        fo = opt / ".origenes.json"
        try:
            orig = json.loads(fo.read_text())
        except (OSError, ValueError):
            orig = {}
        if orig.get(nombre, str(carpeta)) != str(carpeta):
            nombre += "_" + hashlib.sha256(os.fsencode(str(carpeta))).hexdigest()[:6]
        if nombre not in orig:
            orig[nombre] = str(carpeta)
            fo.write_text(json.dumps(orig, indent=1))
        prefijo = Path(nombre)

    # restos de una ejecucion interrumpida de golpe (carpeta propia)
    raiz_tmp = opt / ".tmp"
    shutil.rmtree(raiz_tmp, ignore_errors=True)
    raiz_tmp.mkdir()
    reg = Registro(opt / ".optimize.jsonl")
    with con.status("Buscando fotos y videos…") if con.is_terminal else open(os.devnull):
        archivos, ignorados, errores = buscar(ruta)
        # los nombres se calculan con toda la carpeta, para que un archivo suelto coincida con la tanda completa
        vecinos = archivos if ruta.is_dir() else sorted(
            x for x in carpeta.iterdir() if x.is_file() and not x.name.startswith(".") and tipo_de(x))
        destino = nombres(vecinos, base)
    conf = f"v{VERSION}|{a.quality:g}|{a.denoise}"
    trabajos, listos = [], 0
    for f in archivos:
        rel = f.relative_to(base)
        t = {"src": f, "rel": str(rel), "tipo": tipo_de(f), "peso": 1, "tam": 1, "conf": conf, "previo": reg.d.get(str(prefijo / rel)),
             "clave": str(prefijo / rel), "opt": opt / prefijo / destino[f], "igual": opt / prefijo / rel}
        try:
            st = f.stat()
            t["tam"] = max(1, st.st_size)
            es_foto = t["tipo"] == "foto"
            ligero = not es_foto and 0 < st.st_size < minimo
            t["peso"] = max(1, st.st_size // 50) if ligero else t["tam"]    # copiar es casi inmediato
            t["conf"] = conf + ("" if es_foto else "|ligero" if ligero else "|mb")
            v = t["previo"]
            igual = v and (v["conf"] == t["conf"] or not ligero and v["conf"] == conf and v["estado"] == "OPTIMIZADO")
            if igual and v["estado"] != "FALLIDO":
                d = opt / v["destino"]
                if d.is_file() and d.stat().st_size == v["ahora"]:
                    if v["marca"] == marca(st):
                        listos += 1
                        continue
                    t["comparar"] = True
        except OSError:
            pass
        trabajos.append(t)
    nf = sum(tipo_de(x) == "foto" for x in archivos)
    con.print(Text.assemble(("Origen   ", "dim"), visible(ruta)))
    con.print(Text.assemble(("Destino  ", "dim"), visible(opt / prefijo)))
    con.print(Text.assemble(("Hay      ", "dim"), f"{nf} fotos y {len(archivos) - nf} videos",
                            f" · {listos} ya hechos" if listos else "",
                            (f" · {ignorados} ignorados (no son foto ni video)" if ignorados else "", "dim")))
    for e in errores[:5]:
        con.print(Text(f"No pude abrir una carpeta: {visible(e)}", "yellow"))
    if not trabajos:
        con.print(Text("No hay nada pendiente." if archivos else "No encontre fotos ni videos.", "green" if archivos else "yellow"))
        shutil.rmtree(raiz_tmp, ignore_errors=True)
        return 0
    necesario = sum(t["tam"] for t in trabajos)
    if shutil.disk_usage(opt).free < necesario * 1.05 + 5e8:
        con.print(Text(f"Aviso: podria faltar espacio (hay {mb(shutil.disk_usage(opt).free)}, "
                       f"como maximo hacen falta {mb(necesario)})", "yellow"))
    gpu = hay_gpu() if any(t["tipo"] == "video" for t in trabajos) else False
    if any(t["tipo"] == "video" for t in trabajos):
        con.print(Text.assemble(("Usando   ", "dim"), "tarjeta grafica" if gpu else "procesador (sera mas lento)"))
    log = open(opt / "optimize.log", "a", errors="backslashreplace")

    def anotar(t):
        with cerrojo:
            log.write(f"{time.strftime('%F %T')} {t}\n")
            log.flush()
    anotar(f"##### INICIO {visible(ruta)} | {len(trabajos)} pendientes, {listos} hechos, {ignorados} ignorados | "
           f"calidad {a.quality:g}, limpieza {a.denoise}, minimo {a.min_size:g} MB, {'grafica' if gpu else 'procesador'}")
    panel = Panel_(con, str(ruta), trabajos, listos)

    def copiar(src, dst):
        dst.parent.mkdir(parents=True, exist_ok=True)
        x = dst.with_name(f".parcial_{hashlib.sha256(os.fsencode(dst.name)).hexdigest()[:12]}")
        try:
            shutil.copyfile(src, x)
            shutil.copystat(src, x)
            os.replace(x, dst)
        finally:
            x.unlink(missing_ok=True)

    def uno(k, t):
        if parar.is_set():
            return
        src, ini = t["src"], time.time()
        panel.empezar(k, t)
        tmp = Path(tempfile.mkdtemp(dir=raiz_tmp))
        estado, motivo, detalle, antes, ahora, dst, sha, m = "FALLIDO", "", [], 0, 0, None, None, None
        try:
            st = src.stat()
            m, antes = marca(st), st.st_size
            sha = huella(src)
            if t.get("comparar") and t["previo"]["sha"] == sha:      # mismo contenido, solo cambio la fecha
                v = t["previo"]
                reg.poner({**v, "marca": m})
                panel.acabar(k, t, "YA", 0, 0)
                return
            if shutil.disk_usage(opt).free < antes * 2.2 + 2e8:
                raise OSError(28, "no hay espacio suficiente")
            nuevo = tmp / "listo"
            try:
                if not antes:
                    raise NoConviene("esta vacio")
                if t["tipo"] == "video" and antes < minimo:
                    raise NoConviene(f"pesa menos de {a.min_size:g} MB")
                etapa = lambda x, q: panel.etapa(k, x, q)
                e = src.suffix.lower()
                if t["tipo"] == "video":
                    motivo, limpio = Video(src, tmp, gpu, a, etapa).hacer(nuevo)
                elif e in JPG:
                    motivo, limpio = hacer_jpg(src, nuevo, tmp, a, etapa)
                elif e == ".png":
                    motivo, limpio = hacer_png(src, nuevo, tmp, a, etapa)
                else:
                    raise NoConviene(f"formato {e[1:].upper()}, se deja igual")
                if t["tipo"] == "foto" and not limpio and nuevo.stat().st_size > antes * (1 - AHORRO_FOTO):
                    raise NoConviene(f"ahorra menos del {AHORRO_FOTO:.0%}")
                if nuevo.stat().st_size >= antes:
                    raise NoConviene("no baja de peso")
                if marca(src.stat()) != m:
                    raise OSError(5, "el original cambio mientras se procesaba")
                shutil.copystat(src, nuevo)
                dst = t["opt"]
                dst.parent.mkdir(parents=True, exist_ok=True)
                os.replace(nuevo, dst)
                estado = "OPTIMIZADO"
            except (Cancelado, OSError):
                raise
            except Exception as e:                 # cualquier problema: queda el original
                motivo = str(e.args[0]) if isinstance(e, NoConviene) else f"no se pudo comprimir: {type(e).__name__} {e}"
                detalle = e.args[1] if isinstance(e, NoConviene) and len(e.args) > 1 else []
                panel.etapa(k, "copiando", .95)
                dst = t["igual"]
                copiar(src, dst)
                estado = "COPIADO"
            ahora = dst.stat().st_size
        except Cancelado:
            with cerrojo:
                panel.activos.pop(k, None)
            return
        except Exception as e:
            estado, dst, ahora, antes = "FALLIDO", None, 0, 0
            motivo = getattr(e, "strerror", None) or f"{type(e).__name__}: {e}"
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        if estado != "FALLIDO":
            v = t["previo"]
            rd = str(dst.relative_to(opt))
            if v and v.get("destino") and v["destino"] != rd:      # version anterior con otra extension
                viejo = opt / v["destino"]
                if viejo.is_file() and viejo.stat().st_size == v["ahora"] and viejo not in propios - {t["opt"], t["igual"]}:
                    viejo.unlink()
            reg.poner({"origen": t["clave"], "sha": sha, "marca": m, "conf": t["conf"], "estado": estado,
                       "destino": rd, "antes": antes, "ahora": ahora})
        panel.acabar(k, t, estado, antes, ahora, motivo)
        cifras = f"{mb(antes)} -> {mb(ahora)} (-{1 - ahora / antes:.0%})" if estado == "OPTIMIZADO" else mb(antes)
        anotar(f"{estado:<10} {visible(t['rel'])} | {cifras} | {motivo} | {time.time() - ini:.1f} s")
        for x in detalle:
            anotar(f"             {visible(x)}")
        if estado == "FALLIDO":
            con.print(Text(f"✗ {visible(t['rel'])}: {visible(motivo)}", "red"))
        elif not con.is_terminal:
            con.print(Text(f"[{panel.hechos}/{panel.total}] {estado} {visible(t['rel'])} · {cifras} · {motivo}"), soft_wrap=True)

    propios = {x for t in trabajos for x in (t["opt"], t["igual"])} - {None}
    veces = [0]

    def cortar(*_):
        veces[0] += 1
        parar.set()
        for h in list(hijos):
            try:
                h.kill()
            except OSError:
                pass
        if veces[0] > 2:
            os._exit(130)
    signal.signal(signal.SIGINT, cortar)
    signal.signal(signal.SIGTERM, cortar)
    despierta = None
    if shutil.which("systemd-inhibit"):
        try:
            despierta = subprocess.Popen(
                ["systemd-inhibit", "--no-ask-password", "--what=sleep:idle", "--who=optimize.py",
                 "--why=Optimizando fotos y videos", "tail", f"--pid={os.getpid()}", "-f", "/dev/null"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            pass
    vivo = Live(panel, console=con, refresh_per_second=8, transient=True) if con.is_terminal else open(os.devnull)
    try:
        with vivo:
            for tipo, n in (("foto", FOTOS_A_LA_VEZ), ("video", VIDEOS_A_LA_VEZ)):
                grupo = [t for t in trabajos if t["tipo"] == tipo]
                if tipo == "video":            # los largos primero: aprovecha mejor los dos turnos
                    grupo.sort(key=lambda t: -t["peso"])
                with ThreadPoolExecutor(n) as ex:
                    for r in as_completed([ex.submit(uno, (tipo, i), t) for i, t in enumerate(grupo)]):
                        r.result()
    finally:
        if despierta:
            try:
                os.killpg(despierta.pid, signal.SIGTERM)
            except OSError:
                pass
        shutil.rmtree(raiz_tmp, ignore_errors=True)

    n = panel.n
    r = [("✓", "green", "Optimizados", n["OPTIMIZADO"]),
         ("=", "yellow", "Copiados", f"{n['COPIADO']}  (motivo en el log)" if n["COPIADO"] else "0"),
         ("✗", "red" if n["FALLIDO"] else "grey70", "Fallidos", n["FALLIDO"])]
    if listos + n["YA"]:
        r.append(("", "white", "Ya hechos", listos + n["YA"]))
    if panel.antes:
        r.append(("", "green", "Peso", f"{mb(panel.antes)} → {mb(panel.ahora)}  (-{1 - panel.ahora / panel.antes:.0%})"))
    r += [("", "white", "Tiempo", rato(time.time() - panel.t0)), ("", "grey70", "Log", visible(opt / "optimize.log"))]
    quedan = panel.total - panel.hechos
    titulo = f"PAUSADO · faltan {quedan}" if parar.is_set() else "TERMINADO"
    resumen(con, titulo, "yellow" if parar.is_set() or n["FALLIDO"] else "green", r)
    if parar.is_set():
        con.print("Repite el mismo comando para continuar.")
    anotar(f"##### {titulo} | optimizados {n['OPTIMIZADO']}, copiados {n['COPIADO']}, fallidos {n['FALLIDO']} | "
           f"{mb(panel.antes)} -> {mb(panel.ahora)} | {rato(time.time() - panel.t0)}")
    return 130 if parar.is_set() else 1 if n["FALLIDO"] else 0


if __name__ == "__main__":
    sys.exit(main())
