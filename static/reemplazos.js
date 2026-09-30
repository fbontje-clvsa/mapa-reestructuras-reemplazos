/* Reemplazos GDT: para cada cliente de un vendedor ausente, propone un vendedor de la misma sucursal
   con la misma votación por cercanía del asignador. Funciona en navegador (global GDT_REEMPLAZOS) y en Node. */
(function (root) {
  const esNode = typeof module !== "undefined" && module.exports;
  const { haversineM } = esNode ? require("./asignador.js") : root.GDT;

  function cmpStr(a, b) {
    return a < b ? -1 : a > b ? 1 : 0;
  }

  // Mismo orden de vecinos que el asignador: distancia, legajo, zona.
  function cmpPar(a, b) {
    return (a.d - b.d) || cmpStr(a.c.legajo, b.c.legajo) || cmpStr(a.c.zona, b.c.zona);
  }

  const rad = (d) => (d * Math.PI) / 180;
  // Márgenes de las cuentas aproximadas: cubren de sobra su error de redondeo (y los empates en metros).
  const holgura = (a) => a * (1 + 1e-9) + 1e-18;
  const piso = (a) => a * (1 - 1e-9) - 1e-18;
  const CELDA_GRADOS = 0.05;   // ~5 km

  // El pool en arreglos planos, agrupado en celdas por legajo (una vez por cálculo), con senos y cosenos de
  // media latitud y media longitud ya calculados: la pasada por cliente no llama a funciones trigonométricas
  // por punto ni crea objetos, y salta las celdas que no pueden aportar.
  function prepararPool(pool) {
    const legajos = [...new Set(pool.map((p) => p.legajo))];
    const idx = new Map(legajos.map((l, i) => [l, i]));
    const grupos = new Map();
    for (const p of pool) {
      const clave = `${p.legajo}|${Math.floor(p.lat / CELDA_GRADOS)}|${Math.floor(p.lon / CELDA_GRADOS)}`;
      if (!grupos.has(clave)) grupos.set(clave, []);
      grupos.get(clave).push(p);
    }
    const orden = [].concat(...grupos.values());
    const n = orden.length, leg = new Int32Array(n), cos = new Float64Array(n);
    const sLat = new Float64Array(n), cLat = new Float64Array(n), sLon = new Float64Array(n), cLon = new Float64Array(n);
    orden.forEach((p, i) => {
      leg[i] = idx.get(p.legajo); cos[i] = Math.cos(rad(p.lat));
      sLat[i] = Math.sin(rad(p.lat) / 2); cLat[i] = Math.cos(rad(p.lat) / 2);
      sLon[i] = Math.sin(rad(p.lon) / 2); cLon[i] = Math.cos(rad(p.lon) / 2);
    });
    // Celdas: rango [ini, fin) en el pool, legajo, rectángulo y menor coseno de latitud.
    const nc = grupos.size, ini = new Int32Array(nc + 1), cLeg = new Int32Array(nc);
    const latMin = new Float64Array(nc).fill(Infinity), latMax = new Float64Array(nc).fill(-Infinity);
    const lonMin = new Float64Array(nc).fill(Infinity), lonMax = new Float64Array(nc).fill(-Infinity);
    const cosMin = new Float64Array(nc).fill(Infinity);
    let j = 0;
    for (const g of grupos.values()) {
      ini[j + 1] = ini[j] + g.length; cLeg[j] = leg[ini[j]];
      for (let i = ini[j]; i < ini[j + 1]; i++) {
        const p = orden[i];
        latMin[j] = Math.min(latMin[j], p.lat); latMax[j] = Math.max(latMax[j], p.lat);
        lonMin[j] = Math.min(lonMin[j], p.lon); lonMax[j] = Math.max(lonMax[j], p.lon); cosMin[j] = Math.min(cosMin[j], cos[i]);
      }
      j++;
    }
    return { pool: orden, legajos, leg, cos, sLat, cLat, sLon, cLon,
             celdas: { n: nc, ini, leg: cLeg, latMin, latMax, lonMin, lonMax, cosMin } };
  }

  // Sin ordenar el pool entero por distancia: distancia mínima por legajo y los k pares más cercanos, en el
  // mismo orden que daría ordenar todo con cmpPar. Se filtra con "a", el término de haversine, calculado
  // barato con sen(x − y) = sen x·cos y − cos x·sen y; los metros salen siempre de haversineM, y solo para
  // los puntos que, con margen, pueden mejorar el mínimo de su legajo o entrar entre los k; y se salta la
  // celda entera cuando, por su rectángulo, ninguno de sus puntos podría.
  function rankingDe(c, pp, cfg) {
    const { pool, legajos, leg, cos, sLat, cLat, sLon, cLon, celdas } = pp;
    const k = Math.min(cfg.k_vecinos, pool.length);
    const umbral = new Float64Array(legajos.length).fill(Infinity);   // holgura del menor "a" visto por legajo
    const dm = new Float64Array(legajos.length).fill(Infinity);
    const cerca = [];
    let aTope = Infinity;   // con los k completos: más allá de este "a" nadie entra
    const cosC = Math.cos(rad(c.lat));
    const sLatC = Math.sin(rad(c.lat) / 2), cLatC = Math.cos(rad(c.lat) / 2);
    const sLonC = Math.sin(rad(c.lon) / 2), cLonC = Math.cos(rad(c.lon) / 2);
    // Cota inferior de "a" para cada celda por su rectángulo (sen t >= t − t³/6, sin llamar a Math.sin).
    const { n: nc, ini, leg: cLeg, latMin, latMax, lonMin, lonMax, cosMin } = celdas;
    const cota = new Float64Array(nc), primera = new Int32Array(legajos.length).fill(-1);
    for (let j = 0; j < nc; j++) {
      const gLat = c.lat < latMin[j] ? latMin[j] - c.lat : c.lat > latMax[j] ? c.lat - latMax[j] : 0;
      const gLon = c.lon < lonMin[j] ? lonMin[j] - c.lon : c.lon > lonMax[j] ? c.lon - lonMax[j] : 0;
      const tx = rad(gLat) / 2, ty = rad(gLon) / 2;
      const x = Math.max(0, tx - (tx * tx * tx) / 6), y = Math.max(0, ty - (ty * ty * ty) / 6);
      cota[j] = piso(x * x + cosC * cosMin[j] * y * y);
      const l = cLeg[j];
      if (primera[l] < 0 || cota[j] < cota[primera[l]]) primera[l] = j;
    }
    const visitar = (j) => {
      for (let i = ini[j]; i < ini[j + 1]; i++) {
        const x = sLat[i] * cLatC - cLat[i] * sLatC, y = sLon[i] * cLonC - cLon[i] * sLonC;
        const a = x * x + cosC * cos[i] * y * y;
        const l = leg[i];
        if (a > umbral[l] && a > aTope) continue;
        if (a <= umbral[l]) { const u = holgura(a); if (u < umbral[l]) umbral[l] = u; }
        const p = pool[i], d = haversineM(c.lat, c.lon, p.lat, p.lon);
        if (d < dm[l]) dm[l] = d;
        if (k === 0 || a > aTope) continue;
        const par = { c: p, d, a };
        if (cerca.length === k && cmpPar(par, cerca[k - 1]) >= 0) continue;
        let b = 0, t = cerca.length;   // búsqueda binaria: se inserta después de los iguales
        while (b < t) { const m = (b + t) >> 1; if (cmpPar(cerca[m], par) <= 0) b = m + 1; else t = m; }
        cerca.splice(b, 0, par);
        if (cerca.length > k) cerca.pop();
        if (cerca.length === k) aTope = holgura(cerca[k - 1].a);
      }
    };
    // Primero la celda más cercana de cada legajo (deja umbrales y "aTope" ajustados); después el resto,
    // salteando las que por su cota no pueden mejorar ni el mínimo de su legajo ni los k.
    for (const j of primera) visitar(j);
    for (let j = 0; j < nc; j++) {
      const l = cLeg[j];
      if (primera[l] === j || (cota[j] > umbral[l] && cota[j] > aTope)) continue;
      visitar(j);
    }
    const dmin = new Map(legajos.map((l, j) => [l, dm[j]]));
    const puntaje = new Map(), votos = new Map();
    for (const { c: p, d } of cerca) {
      puntaje.set(p.legajo, (puntaje.get(p.legajo) || 0) + 1 / (d + cfg.suavizado_m));
      votos.set(p.legajo, (votos.get(p.legajo) || 0) + 1);
    }
    const votaron = [...puntaje.keys()].sort((a, b) =>
      (puntaje.get(b) - puntaje.get(a)) || (dmin.get(a) - dmin.get(b)) || cmpStr(a, b));
    // El resto de los candidatos, por cercanía: así nadie queda sin reemplazo mientras haya cupo.
    const resto = [...dmin.keys()].filter((l) => !puntaje.has(l))
      .sort((a, b) => (dmin.get(a) - dmin.get(b)) || cmpStr(a, b));
    return { c, ranking: votaron.concat(resto), dmin, votos, k };
  }

  function calcularReemplazos(clientes, opciones, cfg) {
    const { sucursal, ausentes } = opciones;
    const tope = opciones.tope == null ? null : opciones.tope;
    if (tope !== null && !(Number.isInteger(tope) && tope >= 1)) {
      throw new Error(`tope inválido: ${JSON.stringify(opciones.tope)} (tiene que ser un entero mayor o igual a 1)`);
    }
    const aus = new Set(ausentes);
    const deSuc = clientes.filter((c) => c.sucursal === sucursal);
    const pool = deSuc.filter((c) => !aus.has(c.legajo));
    const info = new Map();
    for (const c of pool) if (!info.has(c.legajo)) info.set(c.legajo, { vendedor: c.vendedor, tipo: c.tipo });

    const pp = prepararPool(pool);
    const casos = deSuc.filter((c) => aus.has(c.legajo)).map((c) => rankingDe(c, pp, cfg));
    // Primero los casos más claros: los más pegados a su primer candidato.
    const primera = (x) => (x.ranking.length ? x.dmin.get(x.ranking[0]) : Infinity);
    casos.sort((x, y) => {
      const dx = primera(x), dy = primera(y);
      return (dx === dy ? 0 : dx < dy ? -1 : 1) || cmpStr(x.c.cliente, y.c.cliente);
    });

    const carga = new Map();
    const lleno = (l) => tope !== null && (carga.get(l) || 0) >= tope;
    const filas = casos.map(({ c, ranking, dmin, votos, k }) => {
      const base = {
        cliente: c.cliente, nombre: c.nombre, calle: c.calle, ciudad: c.ciudad, zona: c.zona, lat: c.lat, lon: c.lon,
        legajo_titular: c.legajo, titular: c.vendedor, tipo_titular: c.tipo,
      };
      const i = ranking.findIndex((l) => !lleno(l));
      if (i < 0) {
        return Object.assign(base, {
          legajo_reemplazo: "", reemplazo: "", tipo_reemplazo: "", segundo_legajo: "", segundo_vendedor: "",
          dist_reemplazo_m: null, confianza: "SIN REEMPLAZO",
          motivo: ranking.length ? `todos los candidatos llegaron al tope (${tope})` : "sin otros vendedores en la sucursal",
        });
      }
      const leg = ranking[i];
      carga.set(leg, (carga.get(leg) || 0) + 1);
      const notas = [];
      if (i > 0) {
        const nombres = ranking.slice(0, i).map((l) => info.get(l).vendedor).join(", ");
        notas.push(`${nombres} ${i > 1 ? "completos" : "completo"} (tope ${tope}); ${i + 1}º candidato`);
      }
      notas.push(votos.has(leg) ? `${votos.get(leg)} de ${k} clientes cercanos son de este vendedor`
                                : "sin candidato cercano con cupo; vendedor con cliente más cercano");
      const seg = ranking[i + 1] || "";
      const d = dmin.get(leg);
      return Object.assign(base, {
        legajo_reemplazo: leg, reemplazo: info.get(leg).vendedor, tipo_reemplazo: info.get(leg).tipo,
        segundo_legajo: seg, segundo_vendedor: seg ? info.get(seg).vendedor : "",
        dist_reemplazo_m: Math.round(d), confianza: d > cfg.umbral_revisar_m ? "REVISAR" : "OK",
        motivo: notas.join("; "),
      });
    });
    filas.sort((a, b) => cmpStr(a.titular, b.titular) || cmpStr(a.zona, b.zona) || cmpStr(a.nombre, b.nombre)
      || cmpStr(a.cliente, b.cliente));

    const cargas = [...carga.entries()]
      .map(([legajo, n]) => ({ legajo, vendedor: info.get(legajo).vendedor, tipo: info.get(legajo).tipo, n,
                               enTope: tope !== null && n >= tope }))
      .sort((a, b) => (b.n - a.n) || cmpStr(a.legajo, b.legajo));
    const resumen = {
      cargas,
      revisar: filas.filter((f) => f.confianza === "REVISAR").length,
      sinReemplazo: filas.filter((f) => f.confianza === "SIN REEMPLAZO").length,
    };
    return { filas, resumen };
  }

  const COLUMNAS_CSV = ["cliente", "nombre", "calle", "ciudad", "zona", "legajo_titular", "titular", "tipo_titular",
    "legajo_reemplazo", "reemplazo", "tipo_reemplazo", "segundo_legajo", "segundo_vendedor", "dist_reemplazo_m",
    "confianza", "motivo"];

  // Códigos (empiezan con 0: 0300005244): van como ="..." para que Excel no les borre los ceros de adelante.
  const CODIGOS = new Set(["cliente", "zona", "legajo_titular", "legajo_reemplazo", "segundo_legajo"]);

  function celda(v) {
    let s = v == null ? "" : String(v);
    if (typeof v === "string" && /^[=+\-@]/.test(s)) s = "'" + s;   // que Excel no lo tome como fórmula
    return /[;"\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  }

  function celdaCodigo(v) {
    const s = v == null ? "" : String(v);
    return s === "" || s.includes('"') ? celda(v) : `="${s}"`;
  }

  // Mismo formato que asignar.py: ";" y UTF-8 con BOM, así Excel lo abre directo.
  function filasCSV(filas) {
    const lineas = [COLUMNAS_CSV.join(";")].concat(filas.map((f) =>
      COLUMNAS_CSV.map((c) => (CODIGOS.has(c) ? celdaCodigo(f[c]) : celda(f[c]))).join(";")));
    return "\ufeff" + lineas.join("\r\n") + "\r\n";
  }

  function nombreArchivo(sucursal, fecha) {
    const dos = (n) => String(n).padStart(2, "0");
    const dia = `${fecha.getFullYear()}-${dos(fecha.getMonth() + 1)}-${dos(fecha.getDate())}`;
    return `reemplazos_${String(sucursal).replace(/[^\p{L}\p{N}]+/gu, "_")}_${dia}.csv`;
  }

  const API = { calcularReemplazos, filasCSV, nombreArchivo, COLUMNAS_CSV };
  if (esNode) {
    module.exports = API;
    if (require.main === module) {
      const fs = require("fs");
      const e = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
      const r = calcularReemplazos(e.clientes, e.opciones, e.cfg);
      process.stdout.write(JSON.stringify(Object.assign(r, { csv: filasCSV(r.filas) })));
    }
  } else {
    root.GDT_REEMPLAZOS = API;
  }
})(typeof self !== "undefined" ? self : this);
