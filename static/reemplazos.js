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

  function rankingDe(c, pool, cfg) {
    const pares = pool.map((p) => ({ c: p, d: haversineM(c.lat, c.lon, p.lat, p.lon) })).sort(cmpPar);
    const dmin = new Map();
    for (const { c: p, d } of pares) if (!dmin.has(p.legajo)) dmin.set(p.legajo, d);
    const k = Math.min(cfg.k_vecinos, pares.length);
    const puntaje = new Map(), votos = new Map();
    for (const { c: p, d } of pares.slice(0, k)) {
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

    const casos = deSuc.filter((c) => aus.has(c.legajo)).map((c) => rankingDe(c, pool, cfg));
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

  function celda(v) {
    const s = v == null ? "" : String(v);
    return /[;"\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  }

  // Mismo formato que asignar.py: ";" y UTF-8 con BOM, así Excel lo abre directo.
  function filasCSV(filas) {
    const lineas = [COLUMNAS_CSV.join(";")].concat(filas.map((f) => COLUMNAS_CSV.map((c) => celda(f[c])).join(";")));
    return "﻿" + lineas.join("\r\n") + "\r\n";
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
