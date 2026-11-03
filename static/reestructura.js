/* Reestructura GDT: un escenario de movimientos de clientes entre vendedores de una sucursal, sin tocar la base;
   cómo queda cada cartera (antes → después), contornos de zona aproximados y CSV de ida y vuelta.
   Funciona en navegador (global GDT_REESTRUCTURA) y en Node.
   Cliente: { cliente, nombre, calle, ciudad, zona, lat, lon, legajo, vendedor, tipo, kilos_12m, frec_visita }. */
(function (root) {
  const esNode = typeof module !== "undefined" && module.exports;
  const { haversineM } = esNode ? require("./asignador.js") : root.GDT;

  const cmpStr = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  const cmpNum = cmpStr;   // sin restar: Infinity contra Infinity empata
  const redondeo1 = (x) => Math.round(x * 10) / 10;

  function nuevoEscenario(sucursal) {
    return { sucursal, movimientos: new Map() };
  }

  function titularVigente(esc, c) {
    const m = esc.movimientos.get(c.cliente);
    return m ? m.destino : c.legajo;
  }

  // Mover al titular original borra el movimiento; los códigos que no están en la sucursal se ignoran.
  function mover(esc, clientesSuc, codigos, destino, como) {
    const por = new Map(clientesSuc.map((c) => [c.cliente, c]));
    let n = 0;
    for (const cod of codigos) {
      const c = por.get(cod);
      if (!c || titularVigente(esc, c) === destino) continue;
      if (destino === c.legajo) esc.movimientos.delete(cod);
      else esc.movimientos.set(cod, { destino, como });
      n++;
    }
    return n;
  }

  function quitar(esc, cliente) {
    return esc.movimientos.delete(cliente);
  }

  // Vendedores de la sucursal por cercanía a c (cliente más cercano de su cartera vigente).
  function destinos(c, clientesSuc, esc) {
    const dmin = new Map();
    for (const o of clientesSuc) if (!dmin.has(o.legajo)) dmin.set(o.legajo, Infinity);
    for (const o of clientesSuc) {
      const l = titularVigente(esc, o), d = haversineM(c.lat, c.lon, o.lat, o.lon);
      if (!(dmin.get(l) <= d)) dmin.set(l, d);
    }
    return [...dmin].sort((a, b) => cmpNum(a[1], b[1]) || cmpStr(a[0], b[0]))
      .map(([legajo, d]) => ({ legajo, dist_m: isFinite(d) ? Math.round(d) : null }));
  }

  // Proyección local plana (metros) alrededor de una latitud: alcanza para distancias de pocos km.
  const escala = (lat0) => ({ kx: 111320 * Math.cos((lat0 * Math.PI) / 180), ky: 110540 });

  // Componentes conexas con enlaces de eps_m o menos (como agrupar_por_cercania en Python), con celdas de eps_m.
  function grupos(puntos, eps_m) {
    if (!puntos.length) return [];
    const { kx, ky } = escala(puntos.reduce((s, p) => s + p.lat, 0) / puntos.length);
    const xy = puntos.map((p) => [p.lon * kx, p.lat * ky]);
    const padre = puntos.map((_, i) => i);
    const raiz = (i) => { while (padre[i] !== i) { padre[i] = padre[padre[i]]; i = padre[i]; } return i; };
    const celdas = new Map();
    const clave = (cx, cy) => `${cx}|${cy}`;
    xy.forEach(([x, y], i) => {
      const k = clave(Math.floor(x / eps_m), Math.floor(y / eps_m));
      if (!celdas.has(k)) celdas.set(k, []);
      celdas.get(k).push(i);
    });
    xy.forEach(([x, y], i) => {
      const cx = Math.floor(x / eps_m), cy = Math.floor(y / eps_m);
      for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) {
        for (const j of celdas.get(clave(cx + dx, cy + dy)) || []) {
          if (j <= i || Math.hypot(xy[j][0] - x, xy[j][1] - y) > eps_m) continue;
          const a = raiz(i), b = raiz(j);
          if (a !== b) padre[a] = b;
        }
      }
    });
    const por = new Map();
    puntos.forEach((p, i) => { const r = raiz(i); if (!por.has(r)) por.set(r, []); por.get(r).push(p); });
    return [...por.values()];
  }

  function cartera(lista, eps_m) {
    let kilos = 0, visitas = 0, lat = 0, lon = 0;
    for (const c of lista) { kilos += c.kilos_12m || 0; visitas += c.frec_visita || 0; lat += c.lat; lon += c.lon; }
    const n = lista.length;
    let dispersion = null;
    if (n) {
      lat /= n; lon /= n;
      dispersion = redondeo1(lista.reduce((s, c) => s + haversineM(lat, lon, c.lat, c.lon), 0) / n / 1000);
    }
    return { n, kilos: redondeo1(kilos), visitas, dispersion_km: dispersion, grupos: grupos(lista, eps_m).length };
  }

  const desvio = (v, prom) => (prom > 0 ? redondeo1((100 * (v - prom)) / prom) : null);

  function indicadores(clientesSuc, vendedores, esc, cfg) {
    const antes = new Map(), despues = new Map(), tocados = new Set();
    const agregar = (m, l, c) => { if (!m.has(l)) m.set(l, []); m.get(l).push(c); };
    let movidos = 0, kilos = 0, visitas = 0;
    for (const c of clientesSuc) {
      const t = titularVigente(esc, c);
      agregar(antes, c.legajo, c);
      agregar(despues, t, c);
      if (t !== c.legajo) { movidos++; kilos += c.kilos_12m || 0; visitas += c.frec_visita || 0; tocados.add(t); tocados.add(c.legajo); }
    }
    const legajos = [...new Set([...antes.keys(), ...despues.keys()])].sort(cmpStr);
    const por = {};
    for (const l of legajos) {
      por[l] = { antes: cartera(antes.get(l) || [], cfg.eps_agrupamiento_m),
                 despues: cartera(despues.get(l) || [], cfg.eps_agrupamiento_m) };
    }
    // Desvío contra el promedio de los vendedores del mismo tipo que tienen clientes en ese estado.
    for (const estado of ["antes", "despues"]) {
      const sumas = new Map();
      for (const l of legajos) {
        const x = por[l][estado], t = (vendedores[l] || {}).tipo || "";
        if (!x.n) continue;
        if (!sumas.has(t)) sumas.set(t, { k: 0, n: 0, kilos: 0, visitas: 0 });
        const s = sumas.get(t);
        s.k++; s.n += x.n; s.kilos += x.kilos; s.visitas += x.visitas;
      }
      for (const l of legajos) {
        const x = por[l][estado], s = sumas.get((vendedores[l] || {}).tipo || "");
        x.desvio = s ? { n: desvio(x.n, s.n / s.k), kilos: desvio(x.kilos, s.kilos / s.k), visitas: desvio(x.visitas, s.visitas / s.k) }
                     : { n: null, kilos: null, visitas: null };
      }
    }
    return { por, afectados: [...tocados].sort(cmpStr),
             totales: { movidos, kilos: redondeo1(kilos), visitas, vendedores: tocados.size } };
  }

  // Envolvente convexa (monotone chain) de puntos [x, y], en sentido antihorario y sin repetir el primero.
  function envolvente(pts) {
    const p = pts.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    const cruz = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
    const inf = [], sup = [];
    for (const q of p) {
      while (inf.length >= 2 && cruz(inf[inf.length - 2], inf[inf.length - 1], q) <= 0) inf.pop();
      inf.push(q);
    }
    for (let i = p.length - 1; i >= 0; i--) {
      const q = p[i];
      while (sup.length >= 2 && cruz(sup[sup.length - 2], sup[sup.length - 1], q) <= 0) sup.pop();
      sup.push(q);
    }
    return inf.slice(0, -1).concat(sup.slice(0, -1));
  }

  // Zona aproximada de una cartera: por cada grupo de clientes, la envolvente convexa de un octógono de margen_m
  // alrededor de cada cliente (así un grupo de 1 o 2 clientes también tiene superficie). Más simple y un poco más
  // grande que el contorno cóncavo que arma Python.
  function contornos(puntos, eps_m, margen_m = 120) {
    return grupos(puntos, eps_m).map((g) => {
      const { kx, ky } = escala(g.reduce((s, p) => s + p.lat, 0) / g.length);
      const pts = [];
      for (const p of g) {
        for (let i = 0; i < 8; i++) {
          const a = (i * Math.PI) / 4;
          pts.push([p.lon * kx + margen_m * Math.cos(a), p.lat * ky + margen_m * Math.sin(a)]);
        }
      }
      return envolvente(pts).map(([x, y]) => [y / ky, x / kx]);
    });
  }

  // Ray casting sobre [lat, lon]: lat hace de y, lon de x.
  function puntoEnPoligono(lat, lon, anillo) {
    let adentro = false;
    for (let i = 0, j = anillo.length - 1; i < anillo.length; j = i++) {
      const [yi, xi] = anillo[i], [yj, xj] = anillo[j];
      if ((yi > lat) !== (yj > lat) && lon < ((xj - xi) * (lat - yi)) / (yj - yi) + xi) adentro = !adentro;
    }
    return adentro;
  }

  const API = { nuevoEscenario, titularVigente, mover, quitar, destinos, grupos, indicadores, contornos, puntoEnPoligono };
  if (esNode) module.exports = API;
  else root.GDT_REESTRUCTURA = API;
})(typeof self !== "undefined" ? self : this);
