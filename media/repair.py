#!/usr/bin/env python3
"""Copia y repara las fotos y videos de una memoria que lee mal.

  repair.py ENTRADA SALIDA              muestra el pronostico y pregunta que tanda ejecutar
  repair.py ENTRADA SALIDA --next       ejecuta la siguiente tanda
  repair.py ENTRADA SALIDA --batch 3    ejecuta la tanda 3  (--batch final: los dificiles)
  repair.py ENTRADA SALIDA --all        ejecuta todo

ENTRADA: una carpeta (con subcarpetas) o un solo video o imagen.
SALIDA:  siempre una carpeta; dentro se crea repaired/.

Ctrl+C guarda el avance; al repetir el comando continua donde quedo.
En el origen solo se lee."""
import argparse, fcntl, hashlib, itertools, json, mmap, os, pickle, re, shlex, shutil, signal
import stat, statistics, subprocess, sys, threading, time
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from rich import box
from rich.console import Console, Group
from rich.live import Live
from rich.markup import escape
from rich.table import Table
from rich.text import Text

from ui import Pantalla, resumen

VIDEO = set(".mp4 .mov .m4v .3gp .3g2 .mkv .avi .webm .mpg .mpeg .wmv .flv .mts .m2ts .vob .ogv .asf .divx".split())
FOTO = set(".jpg .jpeg .jpe .jfif .png .gif .bmp .webp .tif .tiff .heic .heif .avif .dng .cr2 .cr3 .nef .arw "
           ".orf .rw2 .raf".split())
OTROS = set(".mp3 .m4a .aac .wav .ogg .opus .flac .wma .amr .pdf .txt .doc .docx .xls .xlsx .ppt .pptx .zip "
            ".rar .7z .gz .iso .apk .exe .html .htm .css .js .json .xml .py .c .h .java .csv .svg .psd .ttf".split())
DIRS_SISTEMA = {"$recycle.bin", "system volume information", ".thumbnails", ".spotlight-v100", ".fseventsd",
                ".trashes", ".temporaryitems", "recycler", "lost+found"}
ARCHIVOS_SISTEMA = {"thumbs.db", "desktop.ini", ".ds_store", ".nomedia", "autorun.inf", "ehthumbs.db"}

BLOQUE, REGION, MEGA = 512, 16384, 2**20
NORMAL, DIFICIL = 1000, 5000     # intentos por trozo: tanda normal y tanda final
MAX_VERSIONES = 96               # versiones guardadas por trozo
MAX_ILEGIBLES = 200              # regiones con error de lectura antes de rendirse con un archivo
ACTIVOS = 4                      # archivos en reparacion a la vez
TURNO = 32                       # trozos releidos de un archivo antes de pasar al siguiente
RESERVA = 512 * MEGA
SEG_REGION = 0.9                 # segundos medios para arreglar una zona dañada
AZUL, VERDE, AMBAR, ROJO, GRIS = "cyan", "green", "yellow", "red", "grey70"
COLOR = {"SANO": VERDE, "REPARADO": AZUL, "PARCIAL": AMBAR, "FALLIDO": ROJO, "EXTRA": GRIS}
ICONO = {"SANO": "✓", "REPARADO": "◆", "PARCIAL": "▲", "FALLIDO": "✗", "EXTRA": "+"}
NOMBRES = {"SANO": "sanos", "REPARADO": "reparados", "PARCIAL": "parciales", "FALLIDO": "fallidos", "EXTRA": "extras"}

parar = threading.Event()
con = Console(highlight=False)


class Desconectado(Exception):
    pass


class SinEspacio(Exception):
    pass


# ================= que version de un trozo es la buena =================
def bits(a, b):
    return (int.from_bytes(a, "big") ^ int.from_bytes(b, "big")).bit_count()


def aislada(x, otras):
    """Una lectura corregida por la memoria queda lejos de las fallidas, que se parecen entre si."""
    fuera = statistics.median(bits(x, y) for y in otras)
    if fuera < 8:
        return 0
    return fuera if fuera >= 1.5 * statistics.median(
        bits(y, z) for y, z in itertools.combinations(otras, 2)) else 0


def corregida(c, minimo=2):
    if not c:
        return None
    orden = c.most_common()
    if len(c) == 1:
        return orden[0][0] if orden[0][1] >= minimo else None
    if len(c) == 2:
        (a, n), (_, m) = orden
        return a if n >= 3 and n >= m + 2 else None
    mejor, lejos = None, 0
    for x, n in orden:
        if n < minimo:
            break
        d = aislada(x, [y for y, _ in orden[:13] if y != x][:12])
        if d > lejos:
            mejor, lejos = x, d
    return mejor


def confirma(c, x):
    """Como corregida(), pero solo mira si la lectura recien llegada ya se confirma."""
    if c[x] < 2:
        return False
    if len(c) < 3:
        return corregida(c) is not None
    return bool(aislada(x, [y for y in itertools.islice(c, 13) if y != x][:12]))


def provisional(c, largo):
    """La mejor apuesta: la corregida si aparecio, y si no, mayoria por bit."""
    if not c:
        return bytes(largo)
    x = corregida(c) or corregida(c, 1)
    if x is not None:
        return x
    v = [(int.from_bytes(b, "big"), n) for b, n in c.items()]
    total, r = sum(n for _, n in v), 0
    for i in range(largo * 8):
        if sum(n for b, n in v if b >> i & 1) * 2 > total:
            r |= 1 << i
    return r.to_bytes(largo, "big")


def podar(c):
    """Limita la memoria: descarta lecturas fallidas sueltas, nunca una que parezca corregida."""
    if len(c) <= MAX_VERSIONES:
        return
    base = [y for y, _ in c.most_common(12)]
    for x in [x for x, n in c.items() if n == 1]:
        if len(c) <= MAX_VERSIONES // 2:
            break
        if not aislada(x, [y for y in base if y != x]):
            del c[x]


# ================= lectura del origen (siempre desde un solo hilo) =================
def leer_crudo(fd, buf, off):
    return os.preadv(fd, [buf], off)


class Origen:
    def __init__(self, raiz):
        self.raiz = raiz
        dev = os.stat(raiz).st_dev
        self.sys = f"/sys/dev/block/{os.major(dev)}:{os.minor(dev)}"
        self.sys = self.sys if os.path.exists(self.sys) else None
        self.dev = dev
        self.grande = mmap.mmap(-1, MEGA)
        self.chico = mmap.mmap(-1, REGION)

    def vivo(self):
        try:
            return os.stat(self.raiz).st_dev == self.dev and (not self.sys or os.path.exists(self.sys))
        except OSError:
            return False

    def abrir(self, rel):
        ruta = os.path.join(self.raiz, rel)
        try:
            try:
                return os.open(ruta, os.O_RDONLY | os.O_DIRECT)
            except OSError as e:
                if e.errno != 22:
                    raise
                fd = os.open(ruta, os.O_RDONLY)
                os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_RANDOM)
                return fd
        except OSError:
            if not self.vivo():
                raise Desconectado
            raise

    def leer(self, fd, off, chico=False):
        """Bytes leidos, o None si la memoria devuelve error en esa zona."""
        buf = self.chico if chico else self.grande
        try:
            os.posix_fadvise(fd, off, len(buf), os.POSIX_FADV_DONTNEED)
            return buf[:leer_crudo(fd, buf, off)]
        except OSError:
            if not self.vivo():
                raise Desconectado
            return None


# ================= verificacion =================
AVISOS = ("monotonically increasing dts", "Last message repeated")


def errores(ruta, tipo, ext):
    """Numero de errores al decodificar, o None si no hay forma de comprobar ese formato."""
    try:
        if tipo == "foto":
            if ext in (".jpg", ".jpeg", ".jpe", ".jfif") and shutil.which("djpeg"):
                r = subprocess.run(["nice", "djpeg", "-fast", "-outfile", "/dev/null", ruta],
                                   capture_output=True, timeout=300)
                return len(r.stderr.splitlines()) + (1000 if r.returncode == 1 else 0)
            from PIL import Image, UnidentifiedImageError
            try:
                with Image.open(ruta) as im:
                    for i in range(min(getattr(im, "n_frames", 1), 500)):
                        im.seek(i)
                        im.load()
                return 0
            except UnidentifiedImageError:
                return None if ext not in (".png", ".gif", ".bmp") else 1000
            except (OSError, SyntaxError, ValueError, EOFError):
                return 1
            except Exception:
                return None
        r = subprocess.run(["nice", "ffmpeg", "-nostdin", "-v", "error", "-threads", "4", "-i",
                            "file:" + os.fspath(ruta), "-fps_mode", "passthrough", "-f", "null", "-"],
                           capture_output=True, timeout=max(600, os.path.getsize(ruta) / 2e5))
        lineas = r.stderr.decode(errors="replace").splitlines()
        return sum(not any(a in x for a in AVISOS) for x in lineas) + (1000 if r.returncode else 0)
    except (subprocess.TimeoutExpired, FileNotFoundError, ImportError):
        return None


# ================= utilidades =================
def guardar(ruta, datos):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name(ruta.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(datos if isinstance(datos, bytes) else datos.encode("utf-8", "replace"))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, ruta)


def ver(s):
    """Texto seguro para mostrar, aunque el nombre tenga bytes o controles raros."""
    s = os.fspath(s).encode("utf-8", "replace").decode()
    return "".join(ch if ch.isprintable() else "·" for ch in s)


def corto(s, n):
    s = ver(s)
    return s if len(s) <= n else "…" + s[-(n - 1):]


def md(s):
    return ver(s).replace("\\", "\\\\").replace("|", "\\|").replace("`", "'").replace("<", "&lt;")


def plural_e(n):
    return f"{n} error{'es' if n != 1 else ''}"


def plural(n):
    return f"{n} archivo{'s' if n != 1 else ''}"


def daño(r):
    """Trozos de 512 B que se leyeron distinto al empezar → los que siguen sin confirmar."""
    ini = r.get("ini")
    return f"{'?' if ini is None else ini}→{r.get('dud', 0)}"


def errores_txt(err):
    return "sin comprobar" if err is None else "no abre" if err >= 1000 else str(err)


def mejorable(r):
    return bool(r.get("dificil"))


def peso(b):
    for u in ("B", "KB", "MB", "GB"):
        if b < 1000 or u == "GB":
            return f"{b:.0f} {u}" if u in ("B", "KB") or b >= 100 else f"{b:.1f} {u}"
        b /= 1000


def dura(s):
    s = max(0, s)
    if s < 60:
        return f"{s:.0f} s"
    if s < 3570:
        return f"{s / 60:.0f} min"
    return f"{int(s + 30) // 3600} h {int(s + 30) % 3600 // 60:02d} min"


def rango(s, medido):
    a, b = (.8, 1.4) if medido else (.6, 2)
    if s * b < 60:
        return "< 1 min"
    return f"{max(1, round(s * a / 60))}–{round(s * b / 60)} min" if s * b < 5400 else \
        f"{s * a / 3600:.1f}–{s * b / 3600:.1f} h"


# ================= inventario =================
def tipo_contenido(raiz, rel):
    try:
        with open(os.path.join(raiz, rel), "rb") as f:
            b = f.read(400)
    except OSError:
        return "extra"
    if b[4:8] == b"ftyp":
        m = b[8:12]
        return "foto" if m in (b"heic", b"heix", b"mif1", b"avif", b"crx ") else \
            "extra" if m.startswith(b"M4A") else "video"
    if b.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n", b"GIF8")) or b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "foto"
    if b[:4] == b"RIFF" and b[8:12] == b"AVI " or b.startswith((b"\x1aE\xdf\xa3", b"\0\0\1\xba", b"FLV\1")) \
            or len(b) > 376 and b[0] == b[188] == b[376] == 0x47:
        return "video"
    return "extra"


def inventario(raiz):
    archivos, fuera = [], []

    def entrar(d):
        base = os.path.join(raiz, d) if d else raiz
        try:
            ent = sorted(os.scandir(base), key=lambda e: (e.is_dir(follow_symlinks=False), e.name.lower()))
        except OSError as e:
            if not d:
                raise Desconectado from e
            fuera.append((d + "/", f"no se pudo abrir la carpeta ({e.strerror})"))
            return
        for e in ent:
            rel, bajo = os.path.join(d, e.name), e.name.lower()
            try:
                if e.is_symlink():
                    fuera.append((rel, "enlace simbólico"))
                elif e.is_dir(follow_symlinks=False):
                    if bajo in DIRS_SISTEMA or bajo.startswith(".trash"):
                        n = sum(len(f) for _, _, f in os.walk(e.path))
                        que = "miniaturas" if "thumb" in bajo else "papelera" if "tras" in bajo or "recyc" in bajo \
                            else "carpeta del sistema"
                        fuera.append((rel + "/", f"{que} ({plural(n)})"))
                    else:
                        entrar(rel)
                elif not e.is_file(follow_symlinks=False):
                    fuera.append((rel, "no es un archivo normal"))
                elif bajo in ARCHIVOS_SISTEMA or bajo.startswith(("._", ".thumbdata")):
                    fuera.append((rel, "archivo del sistema"))
                else:
                    st = e.stat()
                    if not st.st_size:
                        fuera.append((rel, "está vacío (0 bytes)"))
                        continue
                    ext = os.path.splitext(bajo)[1]
                    t = "video" if ext in VIDEO else "foto" if ext in FOTO else "extra" if ext in OTROS \
                        else tipo_contenido(raiz, rel)
                    archivos.append({"rel": rel, "sz": st.st_size, "mt": int(st.st_mtime), "tipo": t})
            except OSError as x:
                fuera.append((rel, f"no se pudo leer ({x.strerror})"))
    entrar("")
    return archivos, fuera


# ================= plan y tandas =================
class Plan:
    """Todo lo que se recuerda de un origen: archivos, tandas y resultados."""

    def __init__(self, salida, raiz):
        self.salida, self.raiz = salida, raiz
        self.oculta = salida / ".repair"
        self.oculta.mkdir(parents=True, exist_ok=True)
        idx = self.oculta / "sources.json"
        nombres = json.loads(idx.read_text()) if idx.exists() else {}
        nombre = next((n for n, r in nombres.items() if r == raiz), None)
        if nombre is None:
            nombre = os.path.basename(raiz) or "origen"
            if nombre in nombres or nombre == "extra":
                nombre += "-" + hashlib.sha256(os.fsencode(raiz)).hexdigest()[:6]
            nombres[nombre] = raiz
            guardar(idx, json.dumps(nombres, indent=1))
        self.nombre = nombre
        self.dir = self.oculta / hashlib.sha256(os.fsencode(nombre)).hexdigest()[:16]
        self.wip = self.dir / "wip"
        self.wip.mkdir(parents=True, exist_ok=True)
        self.destino = salida / "repaired" / nombre
        self.f_plan, self.f_res = self.dir / "plan.json", self.dir / "results.jsonl"
        self.d = json.loads(self.f_plan.read_text()) if self.f_plan.exists() else {}
        self.d.setdefault("archivos", {})
        self.d.setdefault("tandas", [])
        self.d.setdefault("fuera", [])
        self.d["nombre"] = nombre
        self.res = {}
        if self.f_res.exists():
            for l in self.f_res.read_text().splitlines():
                try:
                    r = json.loads(l)
                    self.res[r["rel"]] = r
                except ValueError:
                    pass        # linea a medias por un corte

    def guardar(self):
        guardar(self.f_plan, json.dumps(self.d))

    def anotar(self, r):
        self.res[r["rel"]] = r
        with open(self.f_res, "a") as f:
            f.write(json.dumps(r) + "\n")

    def hecho(self, rel):
        a, r = self.d["archivos"].get(rel), self.res.get(rel)
        return bool(a and r and (r["sz"], r["mt"]) == (a["sz"], a["mt"]))

    def existe(self, rel):
        r = self.res[rel]
        return r["st"] == "FALLIDO" or os.path.exists(
            self.salida / "repaired" / "extra" / r["en"] if r["st"] == "EXTRA" else self.destino / rel)

    def dificiles(self):
        return [r for r in self.d["archivos"] if self.hecho(r) and self.res[r].get("dificil")]

    # ---- pronostico ----
    def factor(self):
        t = [x for x in self.d["tandas"] if x.get("lista") and x.get("real", 0) > 5]
        e = sum(x["base"] for x in t)
        return (min(10, max(.1, sum(x["real"] for x in t) / e)), True) if e else (1, False)

    def base(self, a):
        m = self.d["muestra"]
        s = a["sz"] / m["vel"] + .03
        if a["tipo"] == "extra":
            return s
        return 2 * s + (min(1, m["dens"]) and s) + m["dens"] * a["sz"] / 1e6 * SEG_REGION

    def estimado(self, t):
        falta = [self.d["archivos"][r] for r in t["rels"] if r in self.d["archivos"] and not self.hecho(r)]
        return sum(map(self.base, falta)) * self.factor()[0]

    def tope_reintento(self, rels, attempts):
        """Cada reintento insiste mas que el anterior, para que siempre pueda mejorar algo."""
        antes = max((self.res[r].get("intentos", NORMAL) for r in rels if r in self.res), default=0)
        return max(DIFICIL, attempts or 0, antes * 2)

    def estimado_final(self):
        return sum(self.res[r].get("zonas", 1) * (DIFICIL - NORMAL) * .012 for r in self.dificiles())

    def actualizar(self, archivos, fuera, minutos, forzar):
        """Incorpora lo nuevo del origen y arma tandas con lo que aun no tiene."""
        self.d["fuera"] = fuera
        nuevos = {a["rel"]: a for a in archivos}
        self.d["archivos"] = nuevos
        for rel in list(self.res):
            if rel in nuevos and (not self.hecho(rel) or not self.existe(rel)):
                del self.res[rel]            # cambio en el origen o borrado del resultado: se repite
        ts = self.d["tandas"]
        for t in ts:
            t["rels"] = [r for r in t["rels"] if r in nuevos]
            t["lista"] = bool(t["rels"]) and all(map(self.hecho, t["rels"]))
        if forzar:
            ts[:] = [t for t in ts if any(map(self.hecho, t["rels"]))]
        ts[:] = [t for t in ts if t["rels"]]
        en = {r for t in ts for r in t["rels"]}
        faltan = [a for a in archivos if a["rel"] not in en]
        f, meta = self.factor()[0], minutos * 60
        grupo, suma = [], 0

        def cerrar():
            ts.append({"rels": [a["rel"] for a in grupo], "base": sum(map(self.base, grupo)), "real": 0,
                       "lista": all(self.hecho(a["rel"]) for a in grupo)})
        for a in faltan:
            s = self.base(a) * f
            if grupo and suma + s > meta * 1.1:
                cerrar()
                grupo, suma = [], 0
            grupo.append(a)
            suma += s
        if grupo:
            cerrar()
        self.guardar()

    def abarca(self, t):
        c = Counter(os.path.dirname(r) for r in t["rels"])
        if len(c) == 1:
            d = next(iter(c))
            todos = [r for r in self.d["archivos"] if os.path.dirname(r) == d]
            nom = f"{d}/" if d else "(raíz)"
            if len(todos) > len(t["rels"]):
                i = todos.index(t["rels"][0]) + 1
                nom += f" ({i} a {i + len(t['rels']) - 1})" if len(t["rels"]) > 1 else f" (n.º {i})"
            return nom
        d = [f"{x}/" if x else "(raíz)" for x in c]
        return f"{d[0]} … {d[-1]} ({len(d)} carpetas)" if len(d) > 2 else ", ".join(d)

    def filas(self):
        medido = self.factor()[1]
        for i, t in enumerate(self.d["tandas"], 1):
            hechos = sum(map(self.hecho, t["rels"]))
            sz = sum(self.d["archivos"][r]["sz"] for r in t["rels"])
            tiempo = f"{dura(t['real'])} (real)" if t["lista"] else rango(self.estimado(t), medido)
            yield (str(i), t["lista"], self.abarca(t), len(t["rels"]), sz, tiempo, hechos)
        d = self.dificiles()
        if d:
            yield ("Final", False, "Reintentar los dañados", len(d), sum(self.res[r]["sz"] for r in d),
                   f"hasta {dura(self.estimado_final())}", 0)


def informes(salida):
    """Regenera batches.md y not_copied.md con todos los origenes conocidos."""
    idx = salida / ".repair" / "sources.json"
    b, n = ["# Tandas de reparación", ""], []
    for raiz in json.loads(idx.read_text()).values():
        p = Plan(salida, raiz)
        n += [(f"{p.nombre}/{r}", m) for r, m in p.d["fuera"]]
        n += [(f"{p.nombre}/{r}", x.get("nota", "no se pudo leer")) for r, x in p.res.items() if x["st"] == "FALLIDO"]
        if not p.d["tandas"]:
            continue
        c = Counter(x["st"] for x in p.res.values())
        b += [f"## {md(p.nombre)}", "", f"Origen: {md(raiz)}  ",
              "Resultado: " + (" · ".join(f"{k} {v}" for k, v in sorted(c.items())) or "sin empezar"), "",
              "| ✓ | Tanda | Qué abarca | Archivos | Tamaño | Tiempo |", "|---|---|---|---|---|---|"]
        for num, ok, que, k, sz, t, h in p.filas():
            b.append(f"| {'✅' if ok else '⬜'} | {num} | {md(que)} | {k if ok or not h else f'{h} de {k}'} | "
                     f"{peso(sz)} | {t} |")
        b.append("")
    guardar(salida / "repaired" / "batches.md", "\n".join(b) + "\n")
    t = ["# Archivos no copiados", ""]
    t += ["| Ruta | Motivo |", "|---|---|"] + [f"| {md(r)} | {md(m)} |" for r, m in n] if n else ["Ninguno."]
    guardar(salida / "repaired" / "not_copied.md", "\n".join(t) + "\n")


def muestrear(origen, archivos, avisar):
    """Lee dos veces unos trozos repartidos: velocidad y zonas dañadas por MB."""
    m = [a for a in archivos if a["tipo"] != "extra"] or archivos
    grandes = sorted(m, key=lambda a: -a["sz"])[:max(12, len(m) // 2)]
    elegidos = [grandes[i * len(grandes) // 12] for i in range(12)] if len(grandes) > 12 else grandes
    total = zonas = dañados = 0
    t = 0.0
    for k, a in enumerate(elegidos):
        if parar.is_set():
            break
        avisar(k, len(elegidos))
        try:
            fd = origen.abrir(a["rel"])
        except OSError:
            continue
        ini = max(0, (a["sz"] - 8 * MEGA)) * (k % 3) // 2 // MEGA * MEGA
        vistas, malas = [], 0
        try:
            for _ in range(2):
                t0 = time.time()
                v = [origen.leer(fd, o) or b"" for o in range(ini, min(a["sz"], ini + 8 * MEGA), MEGA)]
                t += time.time() - t0
                total += sum(map(len, v))
                vistas.append(b"".join(v))
        finally:
            os.close(fd)
        for i in range(0, max(map(len, vistas)), REGION):
            malas += vistas[0][i:i + REGION] != vistas[1][i:i + REGION]
        zonas += malas
        dañados += malas > 0
    return {"vel": max(1e5, total / t if t else 2e7), "dens": zonas / max(1, total / 2e6),
            "frac": dañados / max(1, len(elegidos)), "n": len(elegidos)}


# ================= un archivo en proceso =================
class Trabajo:
    def __init__(self, plan, a, tope):
        self.p, self.a, self.tope = plan, a, tope
        self.rel, self.tam, self.tipo = a["rel"], a["sz"], a["tipo"]
        self.ext = os.path.splitext(self.rel)[1].lower()
        clave = hashlib.sha256(os.fsencode(self.rel)).hexdigest()[:24]
        self.copia, self.estado = plan.wip / (clave + ".part"), plan.wip / (clave + ".pkl")
        self.trozos, self.intentos, self.malos = {}, 0, {}
        self.pasadas = self.ilegibles = 0
        self.fd = self.w = None
        self.t0, self.total = time.time(), 1
        self.fallo = None
        self.avance = 0.0            # 0 a 1, para la barra
        self.err = self.previo = None

    def abrir(self, origen):
        self.fd = origen.abrir(self.rel)
        if os.fstat(self.fd).st_size != self.tam:
            raise OSError("cambió durante la copia")

    def cerrar(self):
        for f in (self.fd, self.w):
            if f is not None:
                os.close(f)
        self.fd = self.w = None

    def recuperar(self):
        """Retoma una reparacion cortada, o un archivo dificil de una tanda anterior."""
        try:
            e = pickle.loads(self.estado.read_bytes())
            if (e["sz"], e["mt"]) != (self.tam, self.a["mt"]):
                raise ValueError
            r = self.p.res.get(self.rel)
            if not self.copia.exists():
                if not r or not r.get("dificil"):
                    raise ValueError
                tmp = self.copia.with_suffix(".tmp")
                shutil.copyfile(self.p.destino / self.rel, tmp)
                os.replace(tmp, self.copia)
            if self.copia.stat().st_size != self.tam:
                raise ValueError
            self.previo = r["err"] if r and r.get("dificil") else None
        except (OSError, ValueError, KeyError, EOFError, pickle.UnpicklingError):
            self.copia.unlink(missing_ok=True)
            self.estado.unlink(missing_ok=True)
            return False
        self.trozos, self.intentos, self.pasadas = e["trozos"], e["intentos"], e["pasadas"]
        self.w = os.open(self.copia, os.O_RDWR)
        self.clasificar()
        return True

    def guardar(self):
        guardar(self.estado, pickle.dumps({"trozos": self.trozos, "intentos": self.intentos, "sz": self.tam,
                                           "mt": self.a["mt"], "pasadas": self.pasadas}))

    def largo(self, o):
        return min(BLOQUE, self.tam - o)

    def pasada(self, origen):
        """Lectura completa: la primera crea la copia y las demas se comparan con ella."""
        n = self.pasadas + 1
        if n == 1:
            self.w = os.open(self.copia, os.O_RDWR | os.O_CREAT | os.O_TRUNC, 0o644)
        con_trozos = {o // MEGA for o in self.trozos}
        for off in range(0, self.tam, MEGA):
            if parar.is_set():
                return False
            quiere = min(MEGA, self.tam - off)
            b = origen.leer(self.fd, off)
            if b is not None and len(b) >= quiere:
                self.integrar(off, b[:quiere], n, off // MEGA in con_trozos)
            else:                       # zona con error de lectura: se intenta por partes
                for r in range(off, off + quiere, REGION):
                    q = min(REGION, self.tam - r)
                    b = origen.leer(self.fd, r, True)
                    if b is not None and len(b) >= q:
                        self.integrar(r, b[:q], n, True)
                        continue
                    self.ilegibles += 1
                    if n == 1:
                        os.pwrite(self.w, bytes(q), r)
                        for o in range(r, r + q, BLOQUE):
                            self.trozos[o] = Counter()
                    if self.ilegibles > MAX_ILEGIBLES:
                        raise OSError("demasiados errores de lectura")
            self.avance = (n - 1 + (off + quiere) / self.tam) / 3 * .6
        self.pasadas = n
        return True

    def integrar(self, off, b, n, mirar):
        if n == 1:
            os.pwrite(self.w, b, off)
            return
        base = os.pread(self.w, len(b), off)
        if base == b and not mirar:
            return
        for i in range(0, len(b), BLOQUE):
            o, x, y = off + i, b[i:i + BLOQUE], base[i:i + BLOQUE]
            c = self.trozos.get(o)
            if c is not None:
                c[x] += 1
            elif x != y:
                self.trozos[o] = Counter({y: n - 1, x: 1})

    def clasificar(self):
        self.malos = {}
        for o, c in self.trozos.items():
            if corregida(c) is None:
                self.malos.setdefault(o // REGION * REGION, set()).add(o)
        self.total = max(1, len(self.malos), self.total)
        self.cola = deque(sorted(self.malos))
        self.ronda = self.intentos

    def releer(self, origen):
        """Relee un turno de zonas dudosas. Cada vuelta completa cuenta como un intento."""
        for _ in range(min(TURNO, len(self.cola))):
            if parar.is_set():
                return
            r = self.cola.popleft()
            b = origen.leer(self.fd, r, True)
            if b is not None:
                q = min(REGION, self.tam - r)
                base = os.pread(self.w, q, r)
                for i in range(0, min(q, len(b)), BLOQUE):
                    o, x = r + i, b[i:i + self.largo(r + i)]
                    if len(x) < self.largo(o):
                        break
                    c = self.trozos.get(o)
                    if c is None:
                        if x != base[i:i + BLOQUE]:      # daño que no se habia visto
                            self.trozos[o] = Counter({base[i:i + BLOQUE]: self.pasadas, x: 1})
                            self.malos[r].add(o)
                    elif o in self.malos[r]:
                        c[x] += 1
                        if confirma(c, x):
                            self.malos[r].discard(o)
                        else:
                            podar(c)
            if not self.malos[r]:
                del self.malos[r]
        if not self.cola:
            self.intentos += 1
            self.cola = deque(sorted(self.malos))
        self.avance = .6 + .35 * max(1 - len(self.malos) / self.total, self.intentos / self.tope)

    def dudosos(self):
        return sum(map(len, self.malos.values()))

    def verificar(self):
        """En otro hilo: escribe los trozos elegidos y cuenta errores."""
        for o, c in self.trozos.items():
            os.pwrite(self.w, provisional(c, self.largo(o)), o)
        os.fsync(self.w)
        self.err = errores(self.copia, self.tipo, self.ext)
        return self


# ================= ejecucion =================
class Ejecutor:
    def __init__(self, plan, origen, rels, tope, titulo):
        self.p, self.o, self.tope, self.titulo = plan, origen, tope, titulo
        self.arch = plan.d["archivos"]
        self.porhacer = deque(rels)
        self.n, self.hechos, self.cuenta = len(rels), 0, Counter()
        self.pesos = {r: plan.base(self.arch[r]) for r in rels}
        self.sumapesos = sum(self.pesos.values()) or 1
        self.listo_peso = 0
        self.activos, self.verif, self.actual = [], [], None
        self.problemas = []
        self.t0, self.previo, self.leidos, self.relect = time.time(), sum(self.pesos.values()) * plan.factor()[0], 0, 0
        self.fin = None
        self.pantalla, self.listos = Pantalla(con), deque(maxlen=50)
        self.pool = ThreadPoolExecutor(2)
        self.log = open(plan.salida / "repaired" / "repair.log", "a", encoding="utf-8", errors="replace")
        f = plan.oculta / "extra.json"
        self.f_extra, self.extra = f, json.loads(f.read_text()) if f.exists() else {}

    def anota(self, t):
        self.log.write(f"{time.strftime('%F %T')}  {t}\n")
        self.log.flush()

    # ---- pantalla ----
    def fraccion(self):
        en = {id(j): j for j in [*self.activos, *(j for j, _ in self.verif), *([self.actual] if self.actual else [])]}
        return min(1, (self.listo_peso + sum(self.pesos[j.rel] * j.avance for j in list(en.values()))) / self.sumapesos)

    def resta(self):
        f, t = self.fraccion(), time.time() - self.t0
        if f >= 1:
            return 0
        medido = t * (1 - f) / f if f > 0 else 0
        w = min(1, f * 5)                       # al principio pesa mas el pronostico
        return w * medido + (1 - w) * max(0, self.previo * (1 - f))

    def __rich__(self):
        a, act = self.actual, []
        if a:
            act.append((ver(a.rel), f"leyendo · pasada {a.pasadas + 1}", None))
        act += [(ver(j.rel), f"reparando · daño {len(j.trozos)}→{j.dudosos()} · intento {j.intentos}", None)
                for j in list(self.activos)[:ACTIVOS] if j is not a]
        act += [(ver(j.rel), "verificando", None) for j, _ in list(self.verif)[:2] if j is not a]
        c = [(ICONO[k], NOMBRES[k], self.cuenta[k], COLOR[k] if self.cuenta[k] else GRIS) for k in ICONO]
        return self.pantalla.dibujar("REPAIR", ver(self.titulo), self.fraccion(), self.hechos, self.n, self.resta(), c,
                                     act[:5], self.listos,
                                     "guardando el avance…" if parar.is_set() else "Ctrl+C guarda y sale", 5)

    # ---- final de cada archivo ----
    def cerrar(self, rel, st, nota="", **mas):
        a = self.arch[rel]
        self.p.anotar({"rel": rel, "st": st, "sz": a["sz"], "mt": a["mt"], "nota": nota, **mas})
        self.cuenta[st] += 1
        self.hechos += 1
        if st in ("PARCIAL", "FALLIDO"):
            self.problemas.append(rel)
        estado = {
            "SANO": "sano", "REPARADO": "reparado", "EXTRA": "copiado en extra",
            "PARCIAL": f"parcial · {plural_e(mas['err'])}" if mas.get("err") else "parcial · sin confirmar",
            "FALLIDO": "no se pudo leer"}[st]
        fila = Text()
        if mas.get("ini"):
            fila.append(f"daño {daño(mas)}  ", COLOR["PARCIAL"] if mas.get("dud") else COLOR["REPARADO"])
        elif st == "PARCIAL":
            fila.append("daño fijo  ", GRIS)
        fila.append(estado, COLOR[st])
        self.listos.appendleft((ICONO[st], COLOR[st], ver(rel), fila))
        self.listo_peso += self.pesos[rel]
        self.anota(f"{st:<9} {ver(rel)}" + (f"  daño {daño(mas)}" if "ini" in mas else "") +
                   (f"  ({nota})" if nota else ""))
        if not con.is_terminal and st in ("REPARADO", "PARCIAL", "FALLIDO"):
            print(f"  {st:<9} {ver(rel)}  {nota}", flush=True)

    def fallido(self, j, motivo):
        j.cerrar()
        j.copia.unlink(missing_ok=True)
        j.estado.unlink(missing_ok=True)
        self.cerrar(j.rel, "FALLIDO", f"no se pudo leer: {motivo}", dificil=self.tope < DIFICIL)

    def publicar(self, j):
        """Tras verificar: decide el estado y deja el archivo en su sitio."""
        dud, tocado = j.dudosos(), bool(j.trozos)
        if j.err and not tocado and j.pasadas < 3:
            self.actual = j                      # dos lecturas iguales pero con errores: una mas
            if not j.pasada(self.o):
                return False
            self.actual = None
            j.clasificar()
            if j.trozos:
                self.activos.append(j)
                return True
        vacios = sum(not c for c in j.trozos.values())
        if vacios * BLOQUE * 2 > j.tam:
            self.fallido(j, "más de la mitad del archivo es ilegible")
            return True
        dst = self.p.destino / j.rel
        j.cerrar()
        dificil = dud > 0                        # mas intentos todavia pueden mejorarlo
        if j.previo is not None and j.err is not None and j.err > j.previo:
            j.copia.unlink()                     # la version anterior era mejor
            j.err = j.previo
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            src = os.path.join(self.p.raiz, j.rel)
            try:
                s = os.stat(src)
                os.utime(j.copia, ns=(s.st_atime_ns, s.st_mtime_ns))
            except OSError:
                os.utime(j.copia, (j.a["mt"], j.a["mt"]))
            os.replace(j.copia, dst)
        det = [f"{len(j.trozos)} trozos distintos, {j.intentos} intentos"] if tocado else []
        if j.err:
            det.append(f"{j.err} errores al abrirlo" if j.err < 1000 else "no se puede abrir")
        if j.err is None:
            det.append("formato que no se puede comprobar, lecturas iguales" if not tocado else "formato sin comprobar")
        if dud:
            det.append(f"{dud} trozos sin confirmar")
        if j.err and not dud:
            det.append("el daño ya es fijo o viene del archivo")
        st = "PARCIAL" if dud or j.err else "REPARADO" if tocado else "SANO"
        if dificil:
            j.guardar()
        else:
            j.estado.unlink(missing_ok=True)
        self.cerrar(j.rel, st, "; ".join(det), err=j.err, dud=dud, zonas=len(j.malos), dificil=dificil,
                    ini=len(j.trozos), intentos=j.intentos)
        return True

    def verificar(self, j):
        j.avance = .97
        self.verif.append((j, self.pool.submit(j.verificar)))

    def recoger(self, esperar=False):
        for x in list(self.verif):
            j, f = x
            if esperar or f.done():
                try:
                    f.result()
                    if self.publicar(j):
                        self.verif.remove(x)
                    else:
                        return
                except OSError as e:
                    if e.errno == 28:
                        raise SinEspacio
                    self.verif.remove(x)
                    self.actual = None
                    self.fallido(j, e)

    # ---- extras ----
    def copiar_extra(self, rel):
        a = self.arch[rel]
        fd, h = self.o.abrir(rel), hashlib.sha256()
        tmp = self.p.wip / "extra.part"
        try:
            with open(tmp, "wb") as f:
                for off in range(0, a["sz"], MEGA):
                    if parar.is_set():
                        return
                    for _ in range(3):
                        b = self.o.leer(fd, off)
                        if b:
                            break
                    else:
                        raise OSError("error de lectura")
                    b = b[:a["sz"] - off]
                    h.update(b)
                    f.write(b)
                if f.tell() != a["sz"]:
                    raise OSError("lectura incompleta")
            sha, carpeta = h.hexdigest(), self.p.salida / "repaired" / "extra"
            ya = self.extra.get(sha)
            if ya and (carpeta / ya).exists():
                return self.cerrar(rel, "EXTRA", f"idéntico a extra/{ver(ya)}", en=ya)
            carpeta.mkdir(exist_ok=True)
            nom = os.path.basename(rel)
            if os.path.lexists(carpeta / nom):
                r, e = os.path.splitext(nom)
                nom = os.fsdecode(os.fsencode(r)[:200]) + f"-{sha[:8]}{e}"
            os.utime(tmp, (a["mt"], a["mt"]))
            os.replace(tmp, carpeta / nom)
            self.extra[sha] = nom
            self.cerrar(rel, "EXTRA", f"en extra/{ver(nom)}", en=nom)
        finally:
            os.close(fd)
            tmp.unlink(missing_ok=True)

    # ---- bucle principal: el unico que toca la memoria ----
    def grupo(self):
        """Varios archivos chicos juntos, para que la 2a lectura no siga inmediatamente a la 1a."""
        g, s = [], 0
        while self.porhacer and (not g or s < 32 * MEGA) and len(g) < 24:
            rel = self.porhacer[0]
            sz = self.arch[rel]["sz"]
            if g and s + sz > 48 * MEGA:
                break
            self.porhacer.popleft()
            s += sz
            if shutil.disk_usage(self.p.salida).free < s + RESERVA:
                raise SinEspacio
            if self.arch[rel]["tipo"] == "extra":
                try:
                    self.copiar_extra(rel)
                except OSError as e:
                    if e.errno == 28:
                        raise SinEspacio
                    self.cerrar(rel, "FALLIDO", f"no se pudo leer: {e.strerror or e}",
                                dificil=self.tope < DIFICIL)
                if parar.is_set():
                    break
            else:
                g.append(Trabajo(self.p, self.arch[rel], self.tope))
        return g

    def leer_grupo(self):
        g, vivos = self.grupo(), []
        self.enmano = g
        for j in g:
            try:
                self.actual = j
                retomado = j.recuperar()
                j.abrir(self.o)
                if retomado:
                    if j.malos and j.intentos < self.tope:
                        self.activos.append(j)
                    else:
                        self.verificar(j)
                elif j.pasada(self.o):
                    vivos.append(j)
            except OSError as e:
                self.pasa(j, e)
            if parar.is_set():
                break
        for j in vivos:
            if parar.is_set():
                break
            try:
                self.actual = j
                if not j.pasada(self.o) or j.trozos and not j.pasada(self.o):
                    break
                j.clasificar()
                if j.malos:
                    self.activos.append(j)
                else:
                    self.verificar(j)
            except OSError as e:
                self.pasa(j, e)
        self.actual = None

    def pasa(self, j, e):
        if e.errno == 28:
            raise SinEspacio
        self.fallido(j, e.strerror or e)

    def correr(self):
        """Devuelve None si termino, o el motivo por el que paro."""
        self.anota(f"--- {ver(self.titulo)}: {plural(self.n)}, hasta {self.tope} intentos por trozo")
        motivo, ult_guardado, ult_linea = None, time.time(), time.time()
        self.enmano = []
        try:
            while (self.porhacer or self.activos or self.verif) and not parar.is_set():
                if self.porhacer and len(self.activos) < ACTIVOS and len(self.verif) < 24:
                    self.leer_grupo()
                for j in list(self.activos):
                    if parar.is_set():
                        break
                    j.releer(self.o)
                    if not j.malos or j.intentos >= self.tope:
                        self.activos.remove(j)
                        self.verificar(j)
                self.recoger()
                if not self.activos and self.verif and (not self.porhacer or len(self.verif) >= 24):
                    time.sleep(.03)
                if time.time() - ult_guardado > 60:
                    for j in self.activos:
                        j.guardar()
                    ult_guardado = time.time()
                if not con.is_terminal and time.time() - ult_linea > 30:
                    print(f"  {self.fraccion():.0%}  {self.hechos}/{self.n}  faltan ~{dura(self.resta())}", flush=True)
                    ult_linea = time.time()
            if parar.is_set():
                motivo = "cortado"
        except Desconectado:
            motivo = "desconectado"
        except SinEspacio:
            motivo = "sin espacio"
        parar_antes = parar.is_set()
        self.actual = None
        # guardar lo que esta a medias
        self.pool.shutdown(wait=True)
        for j in self.activos:
            j.guardar()
            j.cerrar()
        for j, f in self.verif:
            if not f.exception() and (j.trozos or not j.err):
                try:
                    self.publicar(j)
                    continue
                except (OSError, Desconectado):
                    pass
            j.cerrar()
            if not j.estado.exists():
                j.copia.unlink(missing_ok=True)
        hechos = {id(j) for j in self.activos}
        for j in self.enmano:
            if id(j) not in hechos:
                j.cerrar()
                if not j.estado.exists():
                    j.copia.unlink(missing_ok=True)
        if parar_antes:
            parar.set()
        guardar(self.f_extra, json.dumps(self.extra))
        self.fin = time.time() - self.t0
        self.anota(f"--- {motivo or 'terminado'} en {dura(self.fin)}: " +
                   ", ".join(f"{k} {v}" for k, v in self.cuenta.items()))
        self.log.close()
        return motivo


# ================= programa =================
def tabla_plan(p):
    m = p.d["muestra"]
    a = p.d["archivos"].values()
    c = Counter(x["tipo"] for x in a)
    tot = sum(x["sz"] for x in a)
    falta = sum(p.estimado(t) for t in p.d["tandas"] if not t["lista"])
    con.print()
    con.print(f"[bold]REPAIR[/]  [{GRIS}]{escape(corto(p.raiz, con.width - 12))}[/]")
    con.print(f"{c['video']} videos · {c['foto']} fotos · {c['extra']} extras · [bold]{peso(tot)}[/]")
    con.print(f"[{GRIS}]Muestra de {m['n']} archivos: lee a {m['vel'] / 1e6:.0f} MB/s, "
              f"{m['frac']:.0%} con daño[/]")
    if falta:
        con.print(f"Tiempo pendiente: [bold]{rango(falta, p.factor()[1])}[/]"
                  + ("" if p.factor()[1] else f"  [{GRIS}](aproximado; se ajusta tras la primera tanda)[/]"))
    t = Table(box=box.SIMPLE_HEAD, header_style="bold", pad_edge=False, width=min(con.width, 100))
    t.add_column("", width=1)
    t.add_column("Tanda", no_wrap=True)
    t.add_column("Qué abarca", ratio=1, no_wrap=True, overflow="ellipsis")
    for x in ("Archivos", "Tamaño", "Tiempo"):
        t.add_column(x, justify="right", no_wrap=True)
    for num, ok, que, k, sz, tiempo, h in p.filas():
        t.add_row(Text("✓", style=VERDE) if ok else Text("·", style=GRIS), num, Text(ver(que)),
                  str(k) if ok or not h else f"{h}/{k}", peso(sz), tiempo, style=GRIS if ok else "")
    con.print(t)


def tabla_problemas(p, rels, maximo=40):
    """Parciales y fallidos con su daño inicial → final, para ver que tan cerca quedaron."""
    rs = [p.res[r] for r in rels if r in p.res]
    if not rs:
        return
    rs.sort(key=lambda r: (not mejorable(r), r["st"] != "PARCIAL", -r.get("dud", 0)))
    t = Table(box=box.SIMPLE_HEAD, header_style="bold", pad_edge=False, width=min(con.width, 100),
              title="Parciales y fallidos", title_justify="left", title_style="bold")
    t.add_column("", width=1)
    t.add_column("Archivo", ratio=1, no_wrap=True, overflow="ellipsis")
    t.add_column("Daño", justify="right", no_wrap=True)
    t.add_column("Errores", justify="right", no_wrap=True)
    t.add_column("Más intentos", no_wrap=True)
    for r in rs[:maximo]:
        c = COLOR[r["st"]]
        t.add_row(Text(ICONO[r["st"]], f"bold {c}"), Text(corto(r["rel"], 60)),
                  "-" if r["st"] == "FALLIDO" else daño(r), errores_txt(r.get("err")),
                  Text("sí", VERDE) if mejorable(r) else
                  Text("no, daño fijo" if r["st"] == "PARCIAL" else "no", GRIS))
    con.print(t)
    if len(rs) > maximo:
        con.print(f"[{GRIS}]… y {len(rs) - maximo} más en repaired/repair.log[/]")
    con.print(f"[{GRIS}]Daño: trozos de 512 B que se leyeron distinto al empezar → los que siguen sin confirmar.[/]")


def sugerir(p, entrada, salida, uno):
    """El comando para insistir solo con los que todavia pueden mejorar."""
    d = [r for r in (p.d["archivos"] if not uno else [Path(entrada).name]) if r in p.res and mejorable(p.res[r])]
    if not d:
        return
    cmd = f"python3 repair.py {shlex.quote(str(entrada))} {shlex.quote(str(salida))}" + ("" if uno else " --batch final")
    tope = p.tope_reintento(d, None)
    con.print()
    con.print(f"[{AMBAR}]{plural(len(d)).capitalize()} todavía {'puede' if len(d) == 1 else 'pueden'} mejorar.[/] "
              f"[{GRIS}]Para intentarlo (hasta {tope} intentos por trozo):[/]")
    con.print(f"  [bold]{escape(cmd)}[/]", soft_wrap=True)


def inhibir():
    try:
        return subprocess.Popen(["systemd-inhibit", "--what=sleep:idle", "--who=repair.py", "--why=Reparando archivos",
                                 "--mode=block", "cat"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        return None


def ejecutar(p, origen, rels, tope, titulo, tanda=None):
    e = Ejecutor(p, origen, rels, tope, titulo)
    if con.is_terminal:
        with Live(e, console=con, refresh_per_second=8, transient=True):
            motivo = e.correr()
    else:
        print(f"{ver(titulo)}: {plural(len(rels))}", flush=True)
        motivo = e.correr()
    if tanda is not None:
        tanda["real"] = tanda.get("real", 0) + e.fin
        tanda["lista"] = all(map(p.hecho, tanda["rels"]))
    p.guardar()
    informes(p.salida)
    filas = [(ICONO[k], COLOR[k], NOMBRES[k].capitalize(), e.cuenta[k]) for k in ICONO if e.cuenta[k]]
    resumen(con, f"{ver(titulo)} · " + ("en pausa" if motivo else "terminado"), AMBAR if motivo else VERDE,
            [*filas, ("", "white", "Tiempo", dura(e.fin))])
    tabla_problemas(p, e.problemas)
    if motivo == "cortado":
        con.print(f"[{AMBAR}]Avance guardado.[/] Repite el comando para continuar.")
    elif motivo == "desconectado":
        con.print(f"[{ROJO}]El origen dejó de responder.[/] Avance guardado: reconéctalo y repite el comando.")
    elif motivo == "sin espacio":
        con.print(f"[{ROJO}]No queda espacio en {escape(ver(p.salida))}.[/] Libera espacio y repite el comando.")
    return motivo


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("entrada", help="carpeta, video o imagen")
    ap.add_argument("salida", help="carpeta donde se crea repaired/")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--batch", metavar="N", help="numero de tanda, o 'final'")
    g.add_argument("--next", action="store_true", help="la siguiente tanda pendiente")
    g.add_argument("--all", action="store_true", help="todas las tandas")
    ap.add_argument("--minutes", type=float, help="duracion aproximada de cada tanda (30)")
    ap.add_argument("--attempts", type=int, help=f"intentos por trozo ({NORMAL}; tanda final {DIFICIL})")
    a = ap.parse_args()
    if (a.minutes is not None and a.minutes <= 0) or (a.attempts is not None and a.attempts <= 0):
        ap.error("--minutes y --attempts deben ser mayores que 0")
    ruta = Path(a.entrada).expanduser().resolve()
    salida = Path(a.salida).expanduser().resolve()
    if not ruta.exists():
        sys.exit(f"No existe: {ver(ruta)}")
    uno = ruta.is_file()
    raiz = ruta.parent if uno else ruta
    if salida.exists() and not salida.is_dir():
        sys.exit("La salida debe ser una carpeta, no un archivo")
    dentro = any(raiz.is_relative_to(salida / x) for x in ("repaired", ".repair"))
    if dentro or not uno and (salida.is_relative_to(raiz) or raiz.is_relative_to(salida)):
        sys.exit("El origen y la carpeta de resultados no pueden estar uno dentro del otro")
    if uno and (a.batch or a.next or a.all):
        ap.error("las tandas son para carpetas")
    if not shutil.which("ffmpeg"):
        sys.exit("Falta ffmpeg")
    try:
        (salida / "repaired").mkdir(parents=True, exist_ok=True)
        (salida / ".repair").mkdir(exist_ok=True)
        cerrojo = open(salida / ".repair" / "lock", "w")
    except OSError as e:
        sys.exit(f"No puedo escribir en {ver(salida)}: {e.strerror}")
    try:
        fcntl.flock(cerrojo, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("repair.py ya está trabajando en esa carpeta de resultados")

    def senal(*_):
        if parar.is_set():
            os._exit(130)
        parar.set()
    signal.signal(signal.SIGINT, senal)
    signal.signal(signal.SIGTERM, senal)

    p = Plan(salida, str(raiz))
    for f in p.wip.iterdir():        # restos de un corte brusco
        if f.suffix != ".pkl" and not (f.suffix == ".part" and f.with_suffix(".pkl").exists()):
            f.unlink()
    vela = None
    try:
        origen = Origen(str(raiz))
        if uno:
            s = ruta.stat()
            rel = ruta.name
            ext = ruta.suffix.lower()
            if not s.st_size:
                sys.exit("El archivo está vacío")
            t = "video" if ext in VIDEO else "foto" if ext in FOTO else "extra" if ext in OTROS \
                else tipo_contenido(str(raiz), rel)
            p.d["archivos"][rel] = {"rel": rel, "sz": s.st_size, "mt": int(s.st_mtime), "tipo": t}
            p.d.setdefault("muestra", {"vel": 2e7, "dens": .5, "frac": 0, "n": 0})
            if p.hecho(rel) and p.existe(rel) and not p.res[rel].get("dificil"):
                r = p.res[rel]
                return con.print(f"Ya estaba hecho: [{COLOR[r['st']]}]{r['st']}[/] {escape(r['nota'])}")
            tope = p.tope_reintento([rel], a.attempts) if p.hecho(rel) else a.attempts or DIFICIL
            vela = inhibir()
            motivo = ejecutar(p, origen, [rel], tope, ver(rel))
            r = p.res.get(rel)
            if r and not motivo:
                con.print(f"[{COLOR[r['st']]}]{r['st']}[/]  {escape(r['nota'])}")
                donde = salida / "repaired" / "extra" / r["en"] if r["st"] == "EXTRA" else p.destino / rel
                if r["st"] != "FALLIDO":
                    con.print(f"[{GRIS}]{escape(ver(donde))}[/]", soft_wrap=True)
                sugerir(p, ruta, salida, True)
            return 1 if motivo else 0

        with con.status("Revisando el origen…", spinner_style=AZUL) as st:
            archivos, fuera = inventario(str(raiz))
            if archivos and "muestra" not in p.d or p.d.get("muestra", {}).get("n") == 0 and archivos:
                p.d["muestra"] = muestrear(origen, archivos, lambda i, n: st.update(
                    f"Midiendo la memoria para el pronóstico… {i + 1}/{n}"))
        if parar.is_set():
            return con.print("Cancelado.") or 1
        if not archivos:
            p.d.update(fuera=fuera, archivos={}, tandas=[])
            p.guardar()
            informes(salida)
            return con.print("No hay archivos para copiar.")
        minutos = a.minutes or p.d.get("minutos", 30)
        p.actualizar(archivos, fuera, minutos, bool(a.minutes) and a.minutes != p.d.get("minutos"))
        p.d["minutos"] = minutos
        p.guardar()
        informes(salida)
        tabla_plan(p)
        ts = p.d["tandas"]
        falta = sum(x["sz"] for r, x in p.d["archivos"].items() if not p.hecho(r))
        libre = shutil.disk_usage(salida).free
        if falta + RESERVA > libre:
            con.print(f"[{AMBAR}]Atención:[/] faltan {peso(falta)} por copiar y hay {peso(libre)} libres.")

        pend = [str(i) for i, t in enumerate(ts, 1) if not t["lista"]] + (["final"] if p.dificiles() else [])
        if not pend:
            return con.print(f"[{VERDE}]✓ Todo está listo.[/]  [{GRIS}]{escape(ver(p.destino))}[/]", soft_wrap=True)
        todas = a.all
        if a.all:
            cola = pend
        elif a.next:
            cola = pend[:1]
        elif a.batch:
            cola = [a.batch.lower()]
        elif sys.stdin.isatty() and con.is_terminal:
            signal.signal(signal.SIGINT, signal.default_int_handler)
            try:
                r = con.input(f"¿Qué tanda ejecuto? [{GRIS}]Enter = {pend[0]}, número, 'final', 'todas' o 's' "
                              "para salir:[/] ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                return con.print() or 0
            signal.signal(signal.SIGINT, senal)
            if r in ("s", "salir", "n", "no", "q"):
                return 0
            todas = r in ("todas", "all")
            cola = pend if todas else [r or pend[0]]
        else:
            con.print("Usa --next, --batch N o --all para ejecutar.")
            return 0
        vela, i = inhibir(), 0
        while i < len(cola):
            q = cola[i]
            i += 1
            if q == "final":
                d = p.dificiles()
                if not d:
                    con.print("No hay archivos difíciles pendientes.")
                    continue
                tope = p.tope_reintento(d, a.attempts)
                m = ejecutar(p, origen, d, tope, "Tanda final · reintentar dañados")
            else:
                if not q.isdigit() or not 1 <= int(q) <= len(ts):
                    con.print(f"[{ROJO}]No existe la tanda {escape(q)}.[/]")
                    return 2
                t = ts[int(q) - 1]
                rels = [r for r in t["rels"] if not p.hecho(r)]
                if not rels:
                    con.print(f"La tanda {q} ya está completa.")
                    continue
                m = ejecutar(p, origen, rels, min(a.attempts or NORMAL, DIFICIL), f"Tanda {q} de {len(ts)}", t)
            if m:
                return 1
            if todas and i == len(cola) and "final" not in cola and p.dificiles():
                cola.append("final")
        c = Counter(r["st"] for k, r in p.res.items() if k in p.d["archivos"])
        con.print(f"[{GRIS}]Total: {sum(c.values())} de {len(p.d['archivos'])} archivos · {escape(ver(p.destino))}[/]",
                  soft_wrap=True)
        if c["PARCIAL"] or c["FALLIDO"]:
            con.print(f"[{GRIS}]Detalles de parciales y fallidos: repaired/repair.log y not_copied.md[/]")
        sugerir(p, ruta, salida, False)
        return 0
    except Desconectado:
        con.print(f"[{ROJO}]El origen dejó de responder.[/] Reconéctalo y repite el comando.")
        return 1
    finally:
        if vela:
            vela.stdin.close()
            vela.wait()


if __name__ == "__main__":
    sys.exit(main() or 0)
