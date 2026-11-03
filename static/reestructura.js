/* Reestructura GDT: un escenario de movimientos de clientes entre vendedores de una sucursal, sin tocar la base;
   cómo queda cada cartera (antes → después), contornos de zona aproximados y CSV de ida y vuelta.
   Funciona en navegador (global GDT_REESTRUCTURA) y en Node.
   Cliente: { cliente, nombre, calle, ciudad, zona, lat, lon, legajo, vendedor, tipo, kilos_12m, frec_visita }. */
(function (root) {
  const esNode = typeof module !== "undefined" && module.exports;
  const { haversineM } = esNode ? require("./asignador.js") : root.GDT;
  const REEMP = esNode ? require("./reemplazos.js") : root.GDT_REEMPLAZOS;   // helpers de celdas CSV para Excel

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
  function moverCon(esc, por, codigos, destino, como) {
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

  const indice = (clientesSuc) => new Map(clientesSuc.map((c) => [c.cliente, c]));
  const mover = (esc, clientesSuc, codigos, destino, como) => moverCon(esc, indice(clientesSuc), codigos, destino, como);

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

  const COLUMNAS_CSV = ["cliente", "nombre", "calle", "ciudad", "zona", "kilos_ult12m", "frec_visita",
    "legajo_origen", "vendedor_origen", "legajo_destino", "vendedor_destino", "como"];
  const CODIGOS = new Set(["cliente", "zona", "legajo_origen", "legajo_destino"]);
  const COMOS = new Set(["clic", "area", "zona"]);

  // Mismo formato que el CSV de reemplazos: ";", UTF-8 con BOM, códigos como ="..." y kilos con coma decimal.
  function escenarioCSV(esc, clientesSuc, vendedores) {
    const nombre = (l) => (vendedores[l] || {}).nombre || "";
    const filas = clientesSuc.filter((c) => esc.movimientos.has(c.cliente)).map((c) => {
      const m = esc.movimientos.get(c.cliente);
      return { cliente: c.cliente, nombre: c.nombre, calle: c.calle, ciudad: c.ciudad, zona: c.zona,
               kilos_12m: c.kilos_12m, frec_visita: c.frec_visita, legajo_origen: c.legajo, vendedor_origen: nombre(c.legajo),
               legajo_destino: m.destino, vendedor_destino: nombre(m.destino), como: m.como };
    });
    filas.sort((a, b) => cmpStr(a.vendedor_origen, b.vendedor_origen) || cmpStr(a.zona, b.zona) || cmpStr(a.nombre, b.nombre)
      || cmpStr(a.cliente, b.cliente));
    const celdaDe = (f, col) => (col === "kilos_ult12m" ? REEMP.kilosCSV(f.kilos_12m)
      : col === "frec_visita" ? REEMP.enteroCSV(f.frec_visita)
      : CODIGOS.has(col) ? REEMP.celdaCodigo(f[col]) : REEMP.celda(f[col]));
    const lineas = [COLUMNAS_CSV.join(";")].concat(filas.map((f) => COLUMNAS_CSV.map((c) => celdaDe(f, c)).join(";")));
    return "\ufeff" + lineas.join("\r\n") + "\r\n";
  }

  // CSV con ";" y comillas dobles; descarta las filas vacías.
  function parsearCSV(texto) {
    const s = texto.replace(/^\ufeff/, "");
    const filas = [];
    let fila = [], campo = "", comillas = false;
    for (let i = 0; i < s.length; i++) {
      const ch = s[i];
      if (comillas) {
        if (ch !== '"') campo += ch;
        else if (s[i + 1] === '"') { campo += '"'; i++; }
        else comillas = false;
      } else if (ch === '"') comillas = true;
      else if (ch === ";") { fila.push(campo); campo = ""; }
      else if (ch === "\n" || ch === "\r") {
        if (ch === "\r" && s[i + 1] === "\n") i++;
        fila.push(campo); filas.push(fila); fila = []; campo = "";
      } else campo += ch;
    }
    if (campo !== "" || fila.length) { fila.push(campo); filas.push(fila); }
    return filas.filter((f) => f.some((x) => x.trim() !== ""));
  }

  // ="0300" -> 0300; y para comparar, sin ceros adelante (Excel suele borrarlos al guardar).
  const sinIgual = (v) => String(v == null ? "" : v).trim().replace(/^=/, "");
  const normal = (v) => sinIgual(v).replace(/^0+(?=.)/, "");

  // Valida movimientos contra la base actual: el cliente tiene que estar en la sucursal, seguir siendo del mismo
  // titular y el destino tiene que ser vendedor de la sucursal. Devuelve los códigos tal como están en la base.
  function validar(entradas, clientesSuc, sucursal) {
    const porCod = new Map(clientesSuc.map((c) => [normal(c.cliente), c]));
    const legajos = new Map(clientesSuc.map((c) => [normal(c.legajo), c.legajo]));
    const movimientos = [], avisos = [];
    for (const { cliente, origen, destino, como } of entradas) {
      const c = porCod.get(normal(cliente));
      if (!c) { avisos.push(`cliente ${sinIgual(cliente)}: no está en ${sucursal}`); continue; }
      if (normal(origen) !== normal(c.legajo)) {
        avisos.push(`cliente ${c.cliente}: cambió de titular en la base (era ${sinIgual(origen)}, hoy ${c.legajo})`);
        continue;
      }
      const dest = legajos.get(normal(destino));
      if (!dest) { avisos.push(`cliente ${c.cliente}: el vendedor ${sinIgual(destino)} no es de ${sucursal}`); continue; }
      movimientos.push([c.cliente, dest, COMOS.has(sinIgual(como)) ? sinIgual(como) : "clic"]);
    }
    return { movimientos, avisos };
  }

  function leerEscenarioCSV(texto, clientesSuc, sucursal) {
    const [cab, ...filas] = parsearCSV(texto);
    const col = new Map((cab || []).map((h, i) => [sinIgual(h).toLowerCase(), i]));
    if (!["cliente", "legajo_origen", "legajo_destino"].every((h) => col.has(h))) {
      throw new Error("el archivo no tiene las columnas cliente, legajo_origen y legajo_destino");
    }
    const de = (f, h) => (col.has(h) ? f[col.get(h)] : "");
    return validar(filas.map((f) => ({ cliente: de(f, "cliente"), origen: de(f, "legajo_origen"),
                                       destino: de(f, "legajo_destino"), como: de(f, "como") })), clientesSuc, sucursal);
  }

  function paraGuardar(esc, clientesSuc, generado) {
    const movimientos = clientesSuc.filter((c) => esc.movimientos.has(c.cliente)).map((c) => {
      const m = esc.movimientos.get(c.cliente);
      return [c.cliente, c.legajo, m.destino, m.como];
    });
    return { generado, movimientos };
  }

  function desdeGuardado(obj, clientesSuc, sucursal) {
    const lista = (Array.isArray(obj && obj.movimientos) ? obj.movimientos : []).filter(Array.isArray);
    return validar(lista.map(([cliente, origen, destino, como]) => ({ cliente, origen, destino, como })), clientesSuc, sucursal);
  }

  function aplicar(esc, clientesSuc, movimientos) {
    const por = indice(clientesSuc);   // una sola vez: son miles de movimientos sobre miles de clientes
    let n = 0;
    for (const [cliente, destino, como] of movimientos) n += moverCon(esc, por, [cliente], destino, como);
    return n;
  }

  function nombreArchivo(sucursal, fecha) {
    const dos = (n) => String(n).padStart(2, "0");
    const dia = `${fecha.getFullYear()}-${dos(fecha.getMonth() + 1)}-${dos(fecha.getDate())}`;
    return `reestructura_${String(sucursal).replace(/[^\p{L}\p{N}]+/gu, "_")}_${dia}.csv`;
  }

  const API = { nuevoEscenario, titularVigente, mover, quitar, destinos, grupos, indicadores, contornos, puntoEnPoligono,
                escenarioCSV, leerEscenarioCSV, paraGuardar, desdeGuardado, aplicar, nombreArchivo, COLUMNAS_CSV };
  if (esNode) module.exports = API;
  else root.GDT_REESTRUCTURA = API;
})(typeof self !== "undefined" ? self : this);
