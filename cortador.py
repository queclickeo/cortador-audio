#!/usr/bin/env python3
"""Cortador de audio por silencios v2.0.0 (QueClickeo).

Mismo algoritmo y mismo manifiesto que la página (index.html), para que una IA
o una persona puedan pasarse el trabajo de un lado al otro.

Necesita: Python 3.8+ y ffmpeg. numpy es opcional (lo hace más rápido).

Uso rápido:
  python3 cortador.py cortar voz.mp3 -o cortes/            # corta en cada silencio
  python3 cortador.py cortar voz.mp3 -o cortes/ --partes 11  # exactamente 11 partes
  python3 cortador.py aplicar cortes/manifiesto.json voz.mp3 -o cortes2/   # usa cortes editados
  python3 cortador.py reemplazar cortes/manifiesto.json 3 nueva_frase.mp3  # cambia el corte 3
  python3 cortador.py armar cortes/manifiesto.json -o final.mp3 --pausa original
Todas las órdenes imprimen el manifiesto (JSON) al final, para que una IA lo lea.
"""
import argparse, datetime, json, math, os, shutil, subprocess, sys, unicodedata, re, wave, array

VERSION = "2.0.0"
FORMATO = "cortador-de-audio/1"
PASO = 0.02
FRECUENCIA = 44100
AJUSTES = {"sensibilidad": 30, "silencio_min": 0.35, "margen": 0.08, "voz_min": 0.12, "partes": 0}

try:
    import numpy as np
except Exception:  # sin numpy también anda, más lento
    np = None


def r3(v):
    return math.floor(v * 1000 + 0.5) / 1000 if v >= 0 else -math.floor(-v * 1000 + 0.5) / 1000


def ajustes(o=None):
    a = dict(AJUSTES)
    for k in AJUSTES:
        if o and o.get(k) not in (None, ""):
            a[k] = float(o[k])
    a["sensibilidad"] = min(95, max(1, a["sensibilidad"]))
    a["silencio_min"] = min(10, max(0.04, a["silencio_min"]))
    a["margen"] = min(1, max(0, a["margen"]))
    a["voz_min"] = min(5, max(0, a["voz_min"]))
    a["partes"] = max(0, int(math.floor(a["partes"] + 0.5)))
    for k in ("sensibilidad",):
        if a[k] == int(a[k]):
            a[k] = int(a[k])
    return a


def leer_audio(ruta, rate=FRECUENCIA):
    """Decodifica cualquier audio o video con ffmpeg a mono float32."""
    if not shutil.which("ffmpeg"):
        sys.exit("Falta ffmpeg. Instalalo y volvé a probar.")
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", ruta, "-vn", "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        sys.exit("ffmpeg no pudo leer " + ruta + ": " + p.stderr.decode(errors="replace")[-400:])
    if np is not None:
        return np.frombuffer(p.stdout, dtype="<f4").astype(np.float32)
    a = array.array("f"); a.frombytes(p.stdout[: len(p.stdout) // 4 * 4])
    if sys.byteorder != "little":
        a.byteswap()
    return a


def cuadros(x, rate):
    hop = int(rate * PASO + 0.5)
    m = len(x) // hop
    if np is not None:
        y = np.asarray(x[: m * hop], dtype=np.float64).reshape(m, hop)
        return list(10 * np.log10((y * y).sum(axis=1) / hop + 1e-12)), hop
    db = []
    for f in range(m):
        s = 0.0
        for v in x[f * hop:(f + 1) * hop]:
            s += v * v
        db.append(10 * math.log10(s / hop + 1e-12))
    return db, hop


def percentil(a, p):
    s = sorted(a)
    return s[min(len(s) - 1, int(math.floor(p * len(s))))]


def detectar(x, rate, opciones=None):
    a = ajustes(opciones)
    db, hop = cuadros(x, rate)
    if not db:
        return {"ajustes": a, "umbral_db": None, "segmentos": []}
    lo, hi = percentil(db, 0.10), percentil(db, 0.95)
    thr = lo + (a["sensibilidad"] / 100) * (hi - lo)
    voz = [f for f, v in enumerate(db) if v > thr]
    if not voz:
        return {"ajustes": a, "umbral_db": r3(thr), "segmentos": []}
    first, last = voz[0], voz[-1]
    min_gap = max(1, int(math.floor(a["silencio_min"] / PASO + 0.5)))
    gaps, s = [], -1
    for f in range(first, last + 2):
        quiet = f <= last and db[f] <= thr
        if quiet:
            if s < 0:
                s = f
        elif s >= 0:
            if f - s >= min_gap:
                gaps.append((s, f))
            s = -1
    if a["partes"] > 0:
        orden = sorted(enumerate(gaps), key=lambda t: (-(t[1][1] - t[1][0]), t[0]))
        gaps = sorted([g for _, g in orden[: a["partes"] - 1]])
    tramos, ini = [], first
    for g in gaps:
        tramos.append((ini, g[0])); ini = g[1]
    tramos.append((ini, last + 1))
    pad = int(math.floor(a["margen"] * rate + 0.5))
    segs = []
    for i, (f0, f1) in enumerate(tramos):
        if a["partes"] == 0 and (f1 - f0) * PASO < a["voz_min"]:
            continue
        i0, i1 = f0 * hop - pad, f1 * hop + pad
        if i > 0:
            i0 = max(i0, ((tramos[i - 1][1] + f0) // 2) * hop)
        if i < len(tramos) - 1:
            i1 = min(i1, ((f1 + tramos[i + 1][0]) // 2) * hop)
        i0, i1 = max(0, i0), min(len(x), i1)
        segs.append({"inicio": r3(i0 / rate), "fin": r3(i1 / rate)})
    return {"ajustes": a, "umbral_db": r3(thr), "segmentos": segs}


def tramo(x, rate, inicio, fin):
    return x[max(0, int(round(inicio * rate))): min(len(x), int(round(fin * rate)))]


def recortar_bordes(x, rate):
    r = detectar(x, rate, {"sensibilidad": 25, "silencio_min": 10, "margen": 0.05, "voz_min": 0, "partes": 1})
    if not r["segmentos"]:
        return x
    g = r["segmentos"][0]
    return tramo(x, rate, g["inicio"], g["fin"])


def nivelar(x, objetivo_db=-20.0):
    if len(x) == 0:
        return x
    if np is not None:
        x = np.asarray(x, dtype=np.float64)
        rms, pk = math.sqrt(float((x * x).mean())), float(np.abs(x).max())
    else:
        rms = math.sqrt(sum(v * v for v in x) / len(x)); pk = max(abs(v) for v in x)
    if rms == 0:
        return x
    g = 10 ** (objetivo_db / 20) / rms
    if pk * g > 0.98:
        g = 0.98 / pk
    return x * g if np is not None else array.array("f", (v * g for v in x))


def guardar_wav(ruta, x, rate):
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    if np is not None:
        y = np.clip(np.asarray(x, dtype=np.float64), -1, 1)
        pcm = np.where(y < 0, np.round(y * 32768), np.round(y * 32767)).astype("<i2").tobytes()
    else:
        a = array.array("h", (int(round(max(-1, min(1, v)) * (32768 if v < 0 else 32767))) for v in x))
        if sys.byteorder != "little":
            a.byteswap()
        pcm = a.tobytes()
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)


def guardar(ruta, x, rate):
    """Guarda en WAV, o en MP3/M4A/etc. según la extensión (con ffmpeg)."""
    if ruta.lower().endswith(".wav"):
        return guardar_wav(ruta, x, rate)
    tmp = ruta + ".tmp.wav"
    guardar_wav(tmp, x, rate)
    extra = ["-b:a", "192k"] if ruta.lower().endswith(".mp3") else []
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp] + extra + [ruta], check=True)
    os.remove(tmp)


def slug(s):
    s = unicodedata.normalize("NFD", str(s or ""))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40]


def nombre_archivo(seg, ext="wav"):
    e = slug(seg.get("etiqueta"))
    return "segmentos/%02d%s.%s" % (seg["n"], "-" + e if e else "", ext)


def hacer_manifiesto(nombre, duracion, rate, a, umbral, segmentos):
    segs = []
    for i, s in enumerate(segmentos):
        seg = {"n": i + 1, "inicio": r3(s["inicio"]), "fin": r3(s["fin"]), "duracion": r3(s["fin"] - s["inicio"]),
               "etiqueta": s.get("etiqueta") or "", "texto": s.get("texto") or ""}
        seg["archivo"] = nombre_archivo(seg)
        seg["reemplazo"] = s.get("reemplazo") or None
        segs.append(seg)
    return {"formato": FORMATO, "version": VERSION, "herramienta": "cortador.py",
            "creado": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            "audio": {"nombre": nombre, "duracion": r3(duracion), "frecuencia": rate},
            "ajustes": a, "umbral_db": umbral, "segmentos": segs}


def leer_manifiesto(ruta):
    with open(ruta, encoding="utf-8") as f:
        m = json.load(f)
    if not isinstance(m, dict) or not isinstance(m.get("segmentos"), list):
        sys.exit("El manifiesto no tiene la lista 'segmentos'.")
    for i, s in enumerate(m["segmentos"]):
        if not (float(s["fin"]) > float(s["inicio"])):
            sys.exit("El segmento %d tiene inicio y fin inválidos." % (i + 1))
    m["segmentos"].sort(key=lambda s: float(s["inicio"]))
    return m


def escribir_cortes(x, rate, carpeta, m, original=None):
    os.makedirs(os.path.join(carpeta, "segmentos"), exist_ok=True)
    for s in m["segmentos"]:
        guardar_wav(os.path.join(carpeta, s["archivo"]), tramo(x, rate, s["inicio"], s["fin"]), rate)
    if original:
        dest = os.path.join(carpeta, "original" + os.path.splitext(original)[1].lower())
        if os.path.abspath(original) != os.path.abspath(dest):
            shutil.copyfile(original, dest)
        m["audio"]["archivo"] = os.path.basename(dest)
    with open(os.path.join(carpeta, "manifiesto.json"), "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=2)
    return m


def cmd_cortar(a):
    x = leer_audio(a.audio)
    opc = {k: getattr(a, k) for k in AJUSTES if getattr(a, k, None) is not None}
    r = detectar(x, FRECUENCIA, opc)
    m = hacer_manifiesto(os.path.basename(a.audio), len(x) / FRECUENCIA, FRECUENCIA, r["ajustes"], r["umbral_db"], r["segmentos"])
    return escribir_cortes(x, FRECUENCIA, a.o, m, a.audio)


def cmd_aplicar(a):
    viejo = leer_manifiesto(a.manifiesto)
    x = leer_audio(a.audio)
    m = hacer_manifiesto(os.path.basename(a.audio), len(x) / FRECUENCIA, FRECUENCIA, ajustes(viejo.get("ajustes")),
                         viejo.get("umbral_db"), [dict(s, reemplazo=None) for s in viejo["segmentos"]])
    return escribir_cortes(x, FRECUENCIA, a.o, m, a.audio)


def cmd_reemplazar(a):
    m = leer_manifiesto(a.manifiesto)
    carpeta = os.path.dirname(os.path.abspath(a.manifiesto))
    seg = next((s for s in m["segmentos"] if int(s["n"]) == a.n), None)
    if not seg:
        sys.exit("No hay un corte número %d." % a.n)
    if a.archivo in ("ninguno", "-"):
        seg["reemplazo"] = None
    else:
        y = leer_audio(a.archivo)
        if not a.sin_recortar:
            y = recortar_bordes(y, FRECUENCIA)
        rel = "reemplazos/%02d%s.wav" % (seg["n"], "-" + slug(seg.get("etiqueta")) if slug(seg.get("etiqueta")) else "")
        guardar_wav(os.path.join(carpeta, rel), y, FRECUENCIA)
        seg["reemplazo"] = rel
    if a.texto is not None:
        seg["texto"] = a.texto
    with open(a.manifiesto, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=2)
    return m


def cmd_etiquetar(a):
    m = leer_manifiesto(a.manifiesto)
    seg = next((s for s in m["segmentos"] if int(s["n"]) == a.n), None)
    if not seg:
        sys.exit("No hay un corte número %d." % a.n)
    carpeta = os.path.dirname(os.path.abspath(a.manifiesto))
    if a.etiqueta is not None:
        seg["etiqueta"] = a.etiqueta
        nuevo = nombre_archivo(seg)
        viejo = os.path.join(carpeta, seg["archivo"])
        if nuevo != seg["archivo"] and os.path.exists(viejo):
            os.replace(viejo, os.path.join(carpeta, nuevo))
        seg["archivo"] = nuevo
    if a.texto is not None:
        seg["texto"] = a.texto
    with open(a.manifiesto, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=2)
    return m


def cmd_armar(a):
    m = leer_manifiesto(a.manifiesto)
    carpeta = os.path.dirname(os.path.abspath(a.manifiesto))
    original = None
    piezas = []
    for s in m["segmentos"]:
        if s.get("reemplazo"):
            y = leer_audio(os.path.join(carpeta, s["reemplazo"]))
        elif os.path.exists(os.path.join(carpeta, s["archivo"])):
            y = leer_audio(os.path.join(carpeta, s["archivo"]))
        else:
            if original is None:
                fuente = os.path.join(carpeta, m["audio"].get("archivo") or m["audio"]["nombre"])
                original = leer_audio(fuente)
            y = tramo(original, FRECUENCIA, s["inicio"], s["fin"])
        if a.nivelar:
            y = nivelar(y)
        piezas.append(y)
    segs = m["segmentos"]
    pausas = []
    for i in range(len(segs) - 1):
        pausas.append(max(0.0, float(segs[i + 1]["inicio"]) - float(segs[i]["fin"])) if a.pausa == "original" else max(0.0, float(a.pausa)))
    total = []
    for i, p in enumerate(piezas):
        total.append(np.asarray(p, dtype=np.float32) if np is not None else p)
        if i < len(piezas) - 1:
            z = int(round(pausas[i] * FRECUENCIA))
            total.append(np.zeros(z, dtype=np.float32) if np is not None else array.array("f", bytes(4 * z)))
    if np is not None:
        y = np.concatenate(total) if total else np.zeros(0, dtype=np.float32)
    else:
        y = array.array("f")
        for t in total:
            y.extend(t)
    guardar(a.o, y, FRECUENCIA)
    m["armado"] = {"archivo": os.path.abspath(a.o), "duracion": r3(len(y) / FRECUENCIA), "pausa": a.pausa if a.pausa == "original" else float(a.pausa), "nivelado": bool(a.nivelar)}
    return m


def main(argv=None):
    p = argparse.ArgumentParser(description="Cortador de audio por silencios v" + VERSION + " (QueClickeo)")
    sub = p.add_subparsers(dest="orden", required=True)

    def ajustes_args(q):
        q.add_argument("--sensibilidad", type=float, help="1-95. Más alto = corta en silencios menos profundos (por defecto 30)")
        q.add_argument("--silencio-min", dest="silencio_min", type=float, help="segundos de silencio para cortar (por defecto 0.35)")
        q.add_argument("--margen", type=float, help="segundos que se dejan antes y después de cada corte (por defecto 0.08)")
        q.add_argument("--voz-min", dest="voz_min", type=float, help="descarta ruiditos más cortos que esto (por defecto 0.12)")
        q.add_argument("--partes", type=int, help="cortar en exactamente N partes (en los N-1 silencios más largos)")

    q = sub.add_parser("cortar", help="corta un audio o video en cada silencio")
    q.add_argument("audio"); q.add_argument("-o", required=True, help="carpeta de salida"); ajustes_args(q)
    q.set_defaults(f=cmd_cortar)
    q = sub.add_parser("aplicar", help="corta un audio con los tiempos de un manifiesto (por ejemplo, editado en la página)")
    q.add_argument("manifiesto"); q.add_argument("audio"); q.add_argument("-o", required=True); q.set_defaults(f=cmd_aplicar)
    q = sub.add_parser("reemplazar", help="pone otro audio (ElevenLabs, tu voz...) en lugar de un corte; 'ninguno' lo quita")
    q.add_argument("manifiesto"); q.add_argument("n", type=int); q.add_argument("archivo")
    q.add_argument("--texto"); q.add_argument("--sin-recortar", action="store_true", help="no recortar silencios del borde")
    q.set_defaults(f=cmd_reemplazar)
    q = sub.add_parser("etiquetar", help="pone nombre y/o texto a un corte")
    q.add_argument("manifiesto"); q.add_argument("n", type=int); q.add_argument("--etiqueta"); q.add_argument("--texto")
    q.set_defaults(f=cmd_etiquetar)
    q = sub.add_parser("armar", help="une los cortes (con sus reemplazos) en un solo audio")
    q.add_argument("manifiesto"); q.add_argument("-o", required=True, help="archivo de salida (.wav, .mp3, .m4a...)")
    q.add_argument("--pausa", default="original", help="'original' (respeta los silencios) o segundos fijos, ej. 1.0")
    q.add_argument("--nivelar", action="store_true", help="empareja el volumen de cada corte")
    q.set_defaults(f=cmd_armar)
    a = p.parse_args(argv)
    if a.orden == "armar" and a.pausa != "original":
        try:
            float(a.pausa)
        except ValueError:
            p.error("--pausa tiene que ser 'original' o un número de segundos")
    m = a.f(a)
    print(json.dumps(m, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
