/* Cortador de audio por silencios · núcleo v2.0.0 (QueClickeo)
   Mismo algoritmo que cortador.py. Sin dependencias: corre en el navegador y en Node.
   Este archivo se copia tal cual dentro de index.html (bloque <script id="nucleo">). */
const Nucleo = (() => {
  const VERSION = "2.0.0";
  const FORMATO = "cortador-de-audio/1";
  const PASO = 0.02; // cuadros de 20 ms
  const AJUSTES = { sensibilidad: 30, silencio_min: 0.35, margen: 0.08, voz_min: 0.12, partes: 0 };

  const r3 = v => Math.round(v * 1000) / 1000;

  function ajustes(o) {
    const a = Object.assign({}, AJUSTES);
    for (const k of Object.keys(AJUSTES)) if (o && o[k] != null && o[k] !== "" && isFinite(+o[k])) a[k] = +o[k];
    a.sensibilidad = Math.min(95, Math.max(1, a.sensibilidad));
    a.silencio_min = Math.min(10, Math.max(0.04, a.silencio_min));
    a.margen = Math.min(1, Math.max(0, a.margen));
    a.voz_min = Math.min(5, Math.max(0, a.voz_min));
    a.partes = Math.max(0, Math.round(a.partes));
    return a;
  }

  /* --- WAV propio (PCM 8/16/24/32, float 32/64, mu-law, A-law); null si no es WAV --- */
  function leerWav(buf) {
    const v = new DataView(buf);
    if (buf.byteLength < 44 || v.getUint32(0) !== 0x52494646 || v.getUint32(8) !== 0x57415645) return null;
    let p = 12, fmt = null;
    while (p + 8 <= buf.byteLength) {
      const id = String.fromCharCode(v.getUint8(p), v.getUint8(p + 1), v.getUint8(p + 2), v.getUint8(p + 3));
      let len = v.getUint32(p + 4, true);
      if (id === "fmt ") {
        let tag = v.getUint16(p + 8, true);
        const ch = v.getUint16(p + 10, true), rate = v.getUint32(p + 12, true), bits = v.getUint16(p + 22, true);
        if (tag === 0xFFFE && len >= 40) tag = v.getUint16(p + 32, true);
        fmt = { tag, ch, rate, bits };
      } else if (id === "data" && fmt) {
        len = Math.min(len, buf.byteLength - p - 8);
        const { tag, ch, rate, bits } = fmt, bps = bits / 8, n = Math.floor(len / (bps * ch)), out = new Float32Array(n);
        let o = p + 8;
        const leer = () => {
          let x;
          if (tag === 3) x = bits === 64 ? v.getFloat64(o, true) : v.getFloat32(o, true);
          else if (tag === 7 || tag === 6) {
            const b = v.getUint8(o);
            if (tag === 7) { const u = ~b & 255, e = (u >> 4) & 7, m = u & 15; const s = (((m << 3) + 132) << e) - 132; x = (u & 0x80 ? -s : s) / 32768; }
            else { let a = b ^ 0x55, t = (a & 15) << 4; const seg = (a & 0x70) >> 4; t = seg === 0 ? t + 8 : seg === 1 ? t + 0x108 : (t + 0x108) << (seg - 1); x = (a & 0x80 ? t : -t) / 32768; }
          }
          else if (bits === 8) x = (v.getUint8(o) - 128) / 128;
          else if (bits === 16) x = v.getInt16(o, true) / 32768;
          else if (bits === 24) { let s = v.getUint8(o) | (v.getUint8(o + 1) << 8) | (v.getUint8(o + 2) << 16); if (s & 0x800000) s -= 0x1000000; x = s / 8388608; }
          else if (bits === 32) x = v.getInt32(o, true) / 2147483648;
          else throw new Error("WAV de " + bits + " bits no soportado");
          o += bps; return x;
        };
        if (![1, 3, 6, 7].includes(tag)) return null;
        for (let i = 0; i < n; i++) { let s = 0; for (let c = 0; c < ch; c++) s += leer(); out[i] = s / ch; }
        return { datos: out, frecuencia: rate };
      }
      p += 8 + len + (len & 1);
    }
    return null;
  }

  function escribirWav(x, rate) {
    const n = x.length, b = new ArrayBuffer(44 + n * 2), v = new DataView(b);
    const w = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
    w(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); w(8, "WAVE"); w(12, "fmt "); v.setUint32(16, 16, true);
    v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true);
    v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, "data"); v.setUint32(40, n * 2, true);
    for (let i = 0; i < n; i++) { const s = Math.max(-1, Math.min(1, x[i])); v.setInt16(44 + i * 2, s < 0 ? Math.round(s * 32768) : Math.round(s * 32767), true); }
    return b;
  }

  /* --- energía por cuadro, en dB --- */
  function cuadros(x, rate) {
    const hop = Math.floor(rate * PASO + 0.5), m = Math.floor(x.length / hop), db = new Float64Array(m);
    for (let f = 0; f < m; f++) { let s = 0; for (let i = f * hop; i < (f + 1) * hop; i++) s += x[i] * x[i]; db[f] = 10 * Math.log10(s / hop + 1e-12); }
    return { db, hop };
  }
  function percentil(a, p) { const s = Array.from(a).sort((x, y) => x - y); return s[Math.min(s.length - 1, Math.floor(p * s.length))]; }

  /* --- el corte: devuelve segmentos en segundos --- */
  function detectar(x, rate, opciones) {
    const a = ajustes(opciones), { db, hop } = cuadros(x, rate);
    const vacio = { ajustes: a, umbral_db: null, segmentos: [] };
    if (!db.length) return vacio;
    const lo = percentil(db, 0.10), hi = percentil(db, 0.95), thr = lo + (a.sensibilidad / 100) * (hi - lo);
    let first = -1; for (let f = 0; f < db.length; f++) if (db[f] > thr) { first = f; break; }
    if (first < 0) return Object.assign(vacio, { umbral_db: r3(thr) });
    let last = db.length - 1; while (db[last] <= thr) last--;
    const minGap = Math.max(1, Math.round(a.silencio_min / PASO));
    let gaps = []; let s = -1;
    for (let f = first; f <= last + 1; f++) {
      const quiet = f <= last && db[f] <= thr;
      if (quiet) { if (s < 0) s = f; } else if (s >= 0) { if (f - s >= minGap) gaps.push([s, f]); s = -1; }
    }
    if (a.partes > 0) {
      gaps = gaps.map((g, i) => [g[0], g[1], i]).sort((p, q) => (q[1] - q[0]) - (p[1] - p[0]) || p[2] - q[2])
        .slice(0, a.partes - 1).sort((p, q) => p[0] - q[0]).map(g => [g[0], g[1]]);
    }
    const tramos = []; let ini = first;
    for (const g of gaps) { tramos.push([ini, g[0]]); ini = g[1]; }
    tramos.push([ini, last + 1]);
    const pad = Math.round(a.margen * rate), segs = [];
    for (let i = 0; i < tramos.length; i++) {
      const [f0, f1] = tramos[i];
      if (a.partes === 0 && (f1 - f0) * PASO < a.voz_min) continue;
      let i0 = f0 * hop - pad, i1 = f1 * hop + pad;
      if (i > 0) i0 = Math.max(i0, Math.floor((tramos[i - 1][1] + f0) / 2) * hop);
      if (i < tramos.length - 1) i1 = Math.min(i1, Math.floor((f1 + tramos[i + 1][0]) / 2) * hop);
      i0 = Math.max(0, i0); i1 = Math.min(x.length, i1);
      segs.push({ inicio: r3(i0 / rate), fin: r3(i1 / rate) });
    }
    return { ajustes: a, umbral_db: r3(thr), segmentos: segs };
  }

  /* recorta silencio al principio y al final (para reemplazos y tomas regrabadas) */
  function recortarBordes(x, rate) {
    const r = detectar(x, rate, { sensibilidad: 25, silencio_min: 10, margen: 0.05, voz_min: 0, partes: 1 });
    if (!r.segmentos.length) return x;
    const g = r.segmentos[0];
    return x.slice(Math.round(g.inicio * rate), Math.round(g.fin * rate));
  }

  function tramo(x, rate, inicio, fin) { return x.slice(Math.max(0, Math.round(inicio * rate)), Math.min(x.length, Math.round(fin * rate))); }

  function nivelar(x, objetivoDb) {
    let s = 0, pk = 0; for (let i = 0; i < x.length; i++) { s += x[i] * x[i]; const a = Math.abs(x[i]); if (a > pk) pk = a; }
    if (!x.length || s === 0) return x;
    const rms = Math.sqrt(s / x.length); let g = Math.pow(10, (objetivoDb == null ? -20 : objetivoDb) / 20) / rms;
    if (pk * g > 0.98) g = 0.98 / pk;
    const y = new Float32Array(x.length); for (let i = 0; i < x.length; i++) y[i] = x[i] * g; return y;
  }

  function remuestrear(x, de, a) {
    if (de === a) return x;
    const n = Math.round(x.length * a / de), y = new Float32Array(n), k = de / a;
    for (let i = 0; i < n; i++) { const t = i * k, j = Math.floor(t), f = t - j; y[i] = (x[j] || 0) * (1 - f) + (x[j + 1] || 0) * f; }
    return y;
  }

  /* une los segmentos (con reemplazos) en un solo audio.
     piezas: [{datos:Float32Array}], pausas: array de segundos entre pieza i e i+1 */
  function unir(piezas, pausas, rate) {
    let n = 0; piezas.forEach((p, i) => { n += p.length + (i < piezas.length - 1 ? Math.round(Math.max(0, pausas[i] || 0) * rate) : 0); });
    const y = new Float32Array(n); let o = 0;
    piezas.forEach((p, i) => { y.set(p, o); o += p.length; if (i < piezas.length - 1) o += Math.round(Math.max(0, pausas[i] || 0) * rate); });
    return y;
  }

  function slug(s) {
    return String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40);
  }
  function nombreArchivo(seg, ext) {
    const n = String(seg.n).padStart(2, "0"), e = slug(seg.etiqueta);
    return "segmentos/" + n + (e ? "-" + e : "") + "." + (ext || "wav");
  }

  function manifiesto(info) {
    // info: {nombre, duracion, frecuencia, ajustes, umbral_db, segmentos:[{inicio,fin,etiqueta,texto,reemplazo}], herramienta}
    const segs = (info.segmentos || []).map((s, i) => {
      const seg = { n: i + 1, inicio: r3(s.inicio), fin: r3(s.fin), duracion: r3(s.fin - s.inicio), etiqueta: s.etiqueta || "", texto: s.texto || "" };
      seg.archivo = nombreArchivo(seg, "wav");
      seg.reemplazo = s.reemplazo || null;
      return seg;
    });
    return {
      formato: FORMATO, version: VERSION, herramienta: info.herramienta || "pagina",
      creado: new Date().toISOString(),
      audio: { nombre: info.nombre || "audio", duracion: r3(info.duracion || 0), frecuencia: info.frecuencia || 44100 },
      ajustes: ajustes(info.ajustes), umbral_db: info.umbral_db == null ? null : info.umbral_db,
      segmentos: segs
    };
  }

  function validarManifiesto(m) {
    if (!m || typeof m !== "object") throw new Error("El manifiesto no es un objeto JSON.");
    if (!Array.isArray(m.segmentos)) throw new Error("Al manifiesto le falta la lista 'segmentos'.");
    return m.segmentos.map((s, i) => {
      const a = +s.inicio, b = +s.fin;
      if (!isFinite(a) || !isFinite(b) || b <= a) throw new Error("El segmento " + (i + 1) + " tiene inicio y fin inválidos.");
      return { inicio: a, fin: b, etiqueta: String(s.etiqueta || ""), texto: String(s.texto || ""), reemplazo: s.reemplazo || null };
    }).sort((p, q) => p.inicio - q.inicio);
  }

  /* --- ZIP sin compresión (para bajar todos los cortes juntos) --- */
  const CRC = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
  function crc32(d) { let c = 0xFFFFFFFF; for (let i = 0; i < d.length; i++) c = CRC[(c ^ d[i]) & 255] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; }
  function zip(archivos) {
    const enc = new TextEncoder(), partes = [], central = []; let off = 0;
    for (const f of archivos) {
      const nom = enc.encode(f.nombre), d = f.datos instanceof Uint8Array ? f.datos : new Uint8Array(f.datos), c = crc32(d);
      const h = new DataView(new ArrayBuffer(30));
      h.setUint32(0, 0x04034b50, true); h.setUint16(4, 20, true); h.setUint16(6, 0x0800, true); h.setUint16(8, 0, true);
      h.setUint16(10, 0, true); h.setUint16(12, 0x21, true); h.setUint32(14, c, true); h.setUint32(18, d.length, true); h.setUint32(22, d.length, true);
      h.setUint16(26, nom.length, true); h.setUint16(28, 0, true);
      partes.push(new Uint8Array(h.buffer), nom, d);
      const ce = new DataView(new ArrayBuffer(46));
      ce.setUint32(0, 0x02014b50, true); ce.setUint16(4, 20, true); ce.setUint16(6, 20, true); ce.setUint16(8, 0x0800, true); ce.setUint16(10, 0, true);
      ce.setUint16(12, 0, true); ce.setUint16(14, 0x21, true); ce.setUint32(16, c, true); ce.setUint32(20, d.length, true); ce.setUint32(24, d.length, true);
      ce.setUint16(28, nom.length, true); ce.setUint32(42, off, true);
      central.push(new Uint8Array(ce.buffer), nom);
      off += 30 + nom.length + d.length;
    }
    const tam = central.reduce((s, p) => s + p.length, 0), fin = new DataView(new ArrayBuffer(22));
    fin.setUint32(0, 0x06054b50, true); fin.setUint16(8, archivos.length, true); fin.setUint16(10, archivos.length, true);
    fin.setUint32(12, tam, true); fin.setUint32(16, off, true);
    const todo = partes.concat(central, [new Uint8Array(fin.buffer)]), out = new Uint8Array(todo.reduce((s, p) => s + p.length, 0));
    let o = 0; for (const p of todo) { out.set(p, o); o += p.length; } return out;
  }

  return { VERSION, FORMATO, AJUSTES, ajustes, leerWav, escribirWav, cuadros, detectar, recortarBordes, tramo, nivelar, remuestrear, unir, slug, nombreArchivo, manifiesto, validarManifiesto, zip, crc32 };
})();
if (typeof module !== "undefined" && module.exports) module.exports = Nucleo;
