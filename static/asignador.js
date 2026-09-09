/* Regla de asignación GDT — misma lógica que gdt/asignador.py. Funciona en navegador (global GDT) y en Node. */
(function (root) {
  const R = 6371000.0;
  const rad = (d) => (d * Math.PI) / 180;

  function haversineM(lat1, lon1, lat2, lon2) {
    const dlat = rad(lat2 - lat1), dlon = rad(lon2 - lon1);
    const a = Math.sin(dlat / 2) ** 2 + Math.cos(rad(lat1)) * Math.cos(rad(lat2)) * Math.sin(dlon / 2) ** 2;
    return 2 * R * Math.asin(Math.sqrt(a));
  }

  const TIPOS_ASIGNABLES = new Set(["MINORISTA PLAZA", "MINORISTA CAMPA", "ESPECIAL"]);
  const LAT_MIN = -56.0, LAT_MAX = -21.0, LON_MIN = -74.0, LON_MAX = -53.0;

  function vacio(motivo, ciudad = "") {
    return { legajo: "", vendedor: "", tipo_vendedor: "", zona: "", sucursal: "", ciudad, dist_vecino_m: null,
             pct_ganador: null, segundo_legajo: "", segundo_vendedor: "", confianza: "SIN DATOS",
             motivo, vecinos: [] };
  }

  function cmpStr(a, b) {
    return a < b ? -1 : a > b ? 1 : 0;
  }

  function cmpVecino(a, b) {
    return (a.d - b.d) || cmpStr(a.c.legajo, b.c.legajo) || cmpStr(a.c.zona, b.c.zona);
  }

  function crearAsignador(clientes, cfg) {
    // Mismo universo que gdt/asignador.py: asignables + HORECA.
    const base = clientes.filter((c) => TIPOS_ASIGNABLES.has(c.tipo) || c.tipo === "HORECA");
    const min = base.filter((c) => TIPOS_ASIGNABLES.has(c.tipo));
    const hor = base.filter((c) => c.tipo === "HORECA");
    const ciudadesHoreca = new Set(hor.map((c) => c.ciudad || "").filter(Boolean));

    // Ciudad del punto: la más frecuente entre los k clientes más cercanos (empate → la del más cercano).
    function ciudadDe(lat, lon) {
      if (!base.length) return "";
      const pares = conDistancias(base, lat, lon).sort(cmpVecino).slice(0, Math.min(cfg.k_vecinos, base.length));
      const ciudades = pares.map((p) => p.c.ciudad || "");
      const cuenta = new Map();
      ciudades.forEach((c) => cuenta.set(c, (cuenta.get(c) || 0) + 1));
      let mejor = ciudades[0];
      for (const c of ciudades) if (cuenta.get(c) > cuenta.get(mejor)) mejor = c;
      return mejor;
    }

    function conDistancias(lista, lat, lon) {
      return lista.map((c) => ({ c, d: haversineM(lat, lon, c.lat, c.lon) }));
    }

    function votar(pares) {
      pares.sort(cmpVecino);
      const puntaje = new Map(), dmin = new Map();
      for (const { c, d } of pares) {
        puntaje.set(c.legajo, (puntaje.get(c.legajo) || 0) + 1 / (d + cfg.suavizado_m));
        if (!dmin.has(c.legajo)) dmin.set(c.legajo, d);
      }
      const ranking = [...puntaje.entries()].sort((a, b) =>
        (b[1] - a[1]) || (dmin.get(a[0]) - dmin.get(b[0])) || cmpStr(a[0], b[0]));
      const vecinos = pares.map(({ c, d }) => ({ legajo: c.legajo, vendedor: c.vendedor, zona: c.zona, dist_m: Math.round(d * 10) / 10 }));
      return { ranking, vecinos, pares };
    }

    function resultado({ ranking, vecinos, pares }, motivo, ciudad) {
      const legajo = ranking[0][0];
      const total = ranking.reduce((s, kv) => s + kv[1], 0);
      const fila = pares.find((p) => p.c.legajo === legajo).c;
      const zonasGan = pares.filter((p) => p.c.legajo === legajo).map((p) => p.c.zona);
      const cuenta = new Map();
      zonasGan.forEach((z) => cuenta.set(z, (cuenta.get(z) || 0) + 1));
      let zona = zonasGan[0];
      for (const z of zonasGan) if (cuenta.get(z) > cuenta.get(zona)) zona = z;
      const segundo = ranking.length > 1 ? ranking[1][0] : "";
      const segNombre = segundo ? pares.find((p) => p.c.legajo === segundo).c.vendedor : "";
      const dmin = pares[0].d;
      return {
        legajo, vendedor: fila.vendedor, tipo_vendedor: fila.tipo, zona, sucursal: fila.sucursal, ciudad,
        dist_vecino_m: Math.round(dmin * 10) / 10, pct_ganador: Math.round((ranking[0][1] / total) * 1000) / 1000,
        segundo_legajo: segundo, segundo_vendedor: segNombre,
        confianza: dmin > cfg.umbral_revisar_m ? "REVISAR" : "OK", motivo, vecinos,
      };
    }

    function asignar(lat, lon, esHoreca) {
      // Mismo chequeo de rango que gdt/asignador.py (tambien atrapa NaN, que falla toda comparacion).
      if (!(lat >= LAT_MIN && lat <= LAT_MAX && lon >= LON_MIN && lon <= LON_MAX)) {
        return vacio("coordenadas fuera de Argentina");
      }
      const notas = [];
      const ciudad = ciudadDe(lat, lon);
      if (esHoreca) {
        // La ciudad manda: si un HORECA tiene clientes en la ciudad del punto, el bar es suyo.
        if (ciudad && ciudadesHoreca.has(ciudad)) {
          const v = votar(conDistancias(hor.filter((c) => (c.ciudad || "") === ciudad), lat, lon));
          const nCiudad = v.pares.filter((p) => p.c.legajo === v.ranking[0][0]).length;
          return resultado(v, [`HORECA atiende ${ciudad} (${nCiudad} clientes)`, ...notas].join("; "), ciudad);
        }
        notas.push(`sin HORECA en ${ciudad || "ciudad desconocida"}`);
      }
      if (!min.length) {
        return vacio(["sin clientes de referencia", ...notas].join("; "), ciudad);
      }
      const pares = conDistancias(min, lat, lon).sort(cmpVecino).slice(0, Math.min(cfg.k_vecinos, min.length));
      const v = votar(pares);
      const nGan = pares.filter((p) => p.c.legajo === v.ranking[0][0]).length;
      return resultado(v, [...notas, `${nGan} de ${pares.length} clientes cercanos son de este vendedor`].join("; "), ciudad);
    }

    return { asignar };
  }

  const GDT = { haversineM, crearAsignador };
  if (typeof module !== "undefined" && module.exports) {
    module.exports = GDT;
    if (require.main === module) {
      const fs = require("fs");
      const datos = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
      const consultas = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
      const asg = crearAsignador(datos.clientes, datos.cfg);
      process.stdout.write(JSON.stringify(consultas.map((q) => asg.asignar(q.lat, q.lon, q.esHoreca))));
    }
  } else {
    root.GDT = GDT;
  }
})(typeof self !== "undefined" ? self : this);
