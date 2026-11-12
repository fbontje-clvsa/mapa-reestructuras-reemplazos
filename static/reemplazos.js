/* Reemplazos GDT: para cada cliente de un vendedor ausente, propone un vendedor compatible de la misma sucursal
   (minorista por minorista; HORECA por HORECA de su ciudad o, si no hay, minorista). Funciona en navegador
   (global GDT_REEMPLAZOS) y en Node. */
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
  const TIPOS_MIN = new Set(["MINORISTA PLAZA", "MINORISTA CAMPA", "ESPECIAL"]);
  const TIPO_HORECA = "HORECA";
  const redondeo1 = (x) => Math.round(x * 10) / 10;
  const cmpNum = (a, b) => (a < b ? -1 : a > b ? 1 : 0);   // sin restar: Infinity contra Infinity empata
  const CRITERIOS = { cercania: "Cercanía", parejo_clientes: "Parejo en clientes", parejo_kilos: "Parejo en kilos",
                      parejo_visitas: "Parejo en visitas", mismo_pct: "Mismo % de aumento", nivelar: "Nivelar carteras",
                      ruta_dia: "Ruta pareja por día" };
  const MEDIDAS = new Set(["clientes", "kilos", "visitas"]);
  // Criterios que pueden desempatar (criterio 2): los que tienen un atraso propio o la cercanía.
  const CRITERIOS_2 = new Set(["cercania", "parejo_clientes", "parejo_kilos", "parejo_visitas", "ruta_dia"]);
  // Medida de un criterio de reparto: la del nombre en los "parejo"; ruta_dia reparte por visitas por semana;
  // en "mismo %" y "nivelar" la elegida.
  const medidaDe = (clave, medidaOp) => (clave === "cercania" ? null : clave.startsWith("parejo_") ? clave.slice("parejo_".length)
    : clave === "ruta_dia" ? "visitas" : medidaOp);
  const DIAS = ["Lu", "Ma", "Mi", "Ju", "Vi", "Sá"];
  const redondeo2 = (x) => Math.round(x * 100) / 100;
  // Visitas por semana: con plan, días / intervalo; sin plan, 1 / frec_visita (que en realidad es el intervalo en
  // semanas); sin nada, 0. Un cliente sintético o agregado (campaña) puede traerlas ya calculadas en visitas_sem.
  function visitasSem(c) {
    if (c.visitas_sem != null) return c.visitas_sem;
    const dias = c.dias || [], iv = c.intervalo || 0;
    if (dias.length > 0 && iv >= 1) return dias.length / iv;
    const f = c.frec_visita || 0;
    return f >= 1 ? 1 / f : 0;
  }
  // Carga por día (lunes a sábado): 1 / intervalo en cada día de su plan; sin plan, todo 0.
  function cargaDia(c) {
    if (c.carga_dia) return c.carga_dia;
    const out = [0, 0, 0, 0, 0, 0], iv = c.intervalo || 0;
    if (iv >= 1) for (const d of c.dias || []) if (d >= 1 && d <= 6) out[d - 1] = 1 / iv;
    return out;
  }
  // Peso de un cliente en la medida del criterio.
  const pesoDe = (c, m) => (m === "clientes" ? 1 : m === "kilos" ? c.kilos_12m || 0 : visitasSem(c));
  const fmtEs = (x, dec) => Number(x).toLocaleString("es-AR", { minimumFractionDigits: dec, maximumFractionDigits: dec });
  const fmtKm = (m) => Number(m / 1000).toLocaleString("es-AR", { maximumFractionDigits: 1 });
  const fmtMedida = (x, m) => (m === "kilos" ? `${fmtEs(x, 1)} kg` : `${fmtEs(x, 0)} ${m}`);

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

  // Cartera de hoy de cada vendedor de la sucursal (clientes, kilos 12m y visitas), por legajo.
  function carteraPropia(clientesSucursal) {
    const propia = new Map();
    for (const c of clientesSucursal) {
      if (!propia.has(c.legajo)) propia.set(c.legajo, { n: 0, kilos: 0, visitas: 0, dia: [0, 0, 0, 0, 0, 0] });
      const g = propia.get(c.legajo);
      g.n++; g.kilos += c.kilos_12m || 0; g.visitas += visitasSem(c);
      cargaDia(c).forEach((x, d) => { g.dia[d] += x; });
    }
    for (const g of propia.values()) { g.kilos = redondeo1(g.kilos); g.visitas = redondeo2(g.visitas); }
    return propia;
  }

  // Resumen del resultado vigente (lo usan el cálculo y los cambios manuales). "propias" (legajo -> cartera
  // de hoy) agrega a cada reemplazante lo propio, cómo queda y el aumento en kilos (null si hoy no tiene kilos).
  function resumir(filas, tope, propias) {
    const t = tope == null ? null : tope;
    const cargas = new Map();
    for (const f of filas) {
      if (!f.legajo_reemplazo) continue;
      if (!cargas.has(f.legajo_reemplazo)) {
        cargas.set(f.legajo_reemplazo, { legajo: f.legajo_reemplazo, vendedor: f.reemplazo, tipo: f.tipo_reemplazo,
                                         n: 0, kilos: 0, visitas: 0, dia: [0, 0, 0, 0, 0, 0] });
      }
      const g = cargas.get(f.legajo_reemplazo);
      g.n++; g.kilos += f.kilos_12m || 0; g.visitas += visitasSem(f);
      cargaDia(f).forEach((x, d) => { g.dia[d] += x; });
    }
    const lista = [...cargas.values()]
      .map((g) => Object.assign(g, { kilos: redondeo1(g.kilos), visitas: redondeo2(g.visitas), enTope: t !== null && g.n >= t, superaTope: t !== null && g.n > t }))
      .map((g) => {
        const p = (propias && propias.get(g.legajo)) || { n: 0, kilos: 0, visitas: 0 };
        // Ruta por día (lunes a sábado): la carga propia más lo que recibe.
        const ruta = g.dia.map((x, d) => redondeo2(x + ((p.dia && p.dia[d]) || 0)));
        delete g.dia;
        return Object.assign(g, {
          propio: { n: p.n, kilos: p.kilos, visitas: p.visitas },
          queda: { n: p.n + g.n, kilos: redondeo1(p.kilos + g.kilos), visitas: redondeo2(p.visitas + g.visitas) },
          ruta_dia: ruta,
          pct_kilos: p.kilos > 0 ? redondeo1((100 * g.kilos) / p.kilos) : null,
        });
      })
      .sort((a, b) => (b.n - a.n) || cmpStr(a.legajo, b.legajo));
    return {
      cargas: lista,
      revisar: filas.filter((f) => f.confianza === "REVISAR").length,
      sinReemplazo: filas.filter((f) => f.confianza === "SIN REEMPLAZO").length,
      manuales: filas.filter((f) => f.manual).length,
      total: { n: filas.length, kilos: redondeo1(filas.reduce((s, f) => s + (f.kilos_12m || 0), 0)),
               visitas: redondeo2(filas.reduce((s, f) => s + visitasSem(f), 0)) },
    };
  }

  function calcularReemplazos(clientes, opciones, cfg) {
    const { sucursal, ausentes } = opciones;
    const tope = opciones.tope == null ? null : opciones.tope;
    if (tope !== null && !(Number.isInteger(tope) && tope >= 1)) {
      throw new Error(`tope inválido: ${JSON.stringify(opciones.tope)} (tiene que ser un entero mayor o igual a 1)`);
    }
    const criterio = opciones.criterio == null ? "cercania" : opciones.criterio;
    if (!Object.prototype.hasOwnProperty.call(CRITERIOS, criterio)) {
      throw new Error(`criterio inválido: ${JSON.stringify(opciones.criterio)} (opciones: ${Object.keys(CRITERIOS).join(", ")})`);
    }
    const medidaOp = opciones.medida == null ? "kilos" : opciones.medida;
    if (!MEDIDAS.has(medidaOp)) throw new Error(`medida inválida: ${JSON.stringify(opciones.medida)} (clientes, kilos o visitas)`);
    // El radio solo cuenta si el criterio lo usa; cercanía no lo mira, así que ahí no se valida ni se toma el de la config.
    // Con otro criterio y sin radio_m rige cfg.umbral_revisar_m, que tiene que ser entero (no se redondea).
    const radio = criterio === "cercania" ? null : opciones.radio_m == null ? cfg.umbral_revisar_m : opciones.radio_m;
    if (criterio !== "cercania" && !(Number.isInteger(radio) && radio >= 1)) {
      throw new Error(`radio inválido: ${JSON.stringify(opciones.radio_m)} (tiene que ser un entero de metros mayor o igual a 1)`);
    }
    // Medida en la que se empareja: la del nombre en los "parejo", la elegida en "mismo %" y "nivelar".
    const m = medidaDe(criterio, medidaOp);
    const etiqueta1 = criterio === "mismo_pct" || criterio === "nivelar" ? `${CRITERIOS[criterio]} (${m})` : CRITERIOS[criterio];
    // Criterio 2 (desempate): solo con un criterio 1 de reparto; con cercanía se ignora y no se valida.
    const criterio2 = criterio !== "cercania" && opciones.criterio2 != null ? opciones.criterio2 : null;
    let margen = 10;
    if (criterio2 !== null) {
      if (!CRITERIOS_2.has(criterio2)) {
        throw new Error(`criterio 2 inválido: ${JSON.stringify(opciones.criterio2)} (opciones: ${[...CRITERIOS_2].join(", ")})`);
      }
      if (criterio2 === criterio) throw new Error(`el criterio 2 no puede ser igual al criterio 1 (${criterio})`);
      margen = opciones.margen_pct == null ? 10 : opciones.margen_pct;
      if (typeof margen !== "number" || !isFinite(margen) || margen < 0 || margen > 100) {
        throw new Error(`margen inválido: ${JSON.stringify(opciones.margen_pct)} (tiene que ser un número entre 0 y 100)`);
      }
    }
    const etiqueta = criterio2 === null ? etiqueta1 : `${etiqueta1} → ${CRITERIOS[criterio2]} (margen ${fmtEs(margen, margen % 1 ? 1 : 0)} %)`;
    const aus = new Set(ausentes);
    // reemplazantes: legajos habilitados para recibir clientes (null o ausente = todos los de la sucursal).
    const hab = opciones.reemplazantes == null ? null : new Set(opciones.reemplazantes);
    const deSuc = clientes.filter((c) => c.sucursal === sucursal);
    const pool = deSuc.filter((c) => !aus.has(c.legajo) && (hab === null || hab.has(c.legajo)));
    const pMin = pool.filter((c) => TIPOS_MIN.has(c.tipo)), pHor = pool.filter((c) => c.tipo === TIPO_HORECA);
    const info = new Map();
    for (const c of pool) if (!info.has(c.legajo)) info.set(c.legajo, { vendedor: c.vendedor, tipo: c.tipo });
    const ppMin = prepararPool(pMin), ppHor = prepararPool(pHor);
    const horPorCiudad = new Map();
    for (const c of pHor) {
      if (!c.ciudad) continue;
      if (!horPorCiudad.has(c.ciudad)) horPorCiudad.set(c.ciudad, []);
      horPorCiudad.get(c.ciudad).push(c);
    }
    const porDist = (m) => [...m.keys()].sort((a, b) => (m.get(a) - m.get(b)) || cmpStr(a, b));

    // Minorista: solo minoristas. HORECA: primero los HORECA de su ciudad (votan todos, como en el asignador),
    // después los minoristas.
    function casoDe(c) {
      const rMin = rankingDe(c, ppMin, cfg);
      const caso = { c, ranking: rMin.ranking, dmin: rMin.dmin, votos: rMin.votos, k: rMin.k,
                     esTitularHoreca: c.tipo === TIPO_HORECA, ciudad: c.ciudad || "", horeca: [], cuentaHor: new Map() };
      const deCiudad = caso.esTitularHoreca && caso.ciudad ? horPorCiudad.get(caso.ciudad) || [] : [];
      if (deCiudad.length) {
        // k_vecinos: 0 hace que rankingDe no arme el top-k (aTope queda en Infinity) y solo calcule, por
        // fuerza bruta, la distancia mínima a cada vendedor HORECA de toda la sucursal (dHor). A los tamaños
        // actuales no pesa: ≤51 ms en Buenos Aires, la sucursal con más HORECA.
        const dHor = rankingDe(c, ppHor, Object.assign({}, cfg, { k_vecinos: 0 })).dmin;   // más cercano en todo Phor
        const puntaje = new Map(), dCiu = new Map();
        for (const p of deCiudad) {
          const d = haversineM(c.lat, c.lon, p.lat, p.lon);
          puntaje.set(p.legajo, (puntaje.get(p.legajo) || 0) + 1 / (d + cfg.suavizado_m));
          caso.cuentaHor.set(p.legajo, (caso.cuentaHor.get(p.legajo) || 0) + 1);
          if (!dCiu.has(p.legajo) || d < dCiu.get(p.legajo)) dCiu.set(p.legajo, d);
        }
        caso.horeca = [...puntaje.keys()].sort((a, b) =>
          (puntaje.get(b) - puntaje.get(a)) || (dCiu.get(a) - dCiu.get(b)) || cmpStr(a, b));
        caso.ranking = caso.horeca.concat(rMin.ranking);
        caso.dmin = new Map([...rMin.dmin, ...caso.horeca.map((l) => [l, dHor.get(l)])]);
      }
      const horDist = new Map(caso.horeca.map((l) => [l, caso.dmin.get(l)]));
      caso.candidatos = porDist(horDist).concat(porDist(rMin.dmin)).map((l) =>
        ({ legajo: l, vendedor: info.get(l).vendedor, tipo: info.get(l).tipo, dist_m: Math.round(caso.dmin.get(l)) }));
      return caso;
    }

    const casos = deSuc.filter((c) => aus.has(c.legajo)).map(casoDe);
    if (criterio === "cercania") {
      // Primero los casos más claros: los más pegados a su primer candidato.
      const primera = (x) => (x.ranking.length ? x.dmin.get(x.ranking[0]) : Infinity);
      casos.sort((x, y) => cmpNum(primera(x), primera(y)) || cmpStr(x.c.cliente, y.c.cliente));
    } else {
      // Primero los más pesados: repartir lo grande al principio deja el resultado más parejo.
      const cercano = (x) => x.ranking.reduce((min, l) => Math.min(min, x.dmin.get(l)), Infinity);
      casos.sort((x, y) => cmpNum(pesoDe(y.c, m), pesoDe(x.c, m)) || cmpNum(cercano(x), cercano(y))
        || cmpStr(x.c.cliente, y.c.cliente));
    }

    const carga = new Map();
    const lleno = (l) => tope !== null && (carga.get(l) || 0) >= tope;
    const propias = carteraPropia(pool);
    const propioDe = (l) => { const p = propias.get(l); return !p ? 0 : m === "clientes" ? p.n : m === "kilos" ? p.kilos : p.visitas; };
    // Un medidor por criterio de reparto (el 1 y, si hay, el 2): su medida y lo que cada legajo recibió según ella.
    // Con ruta_dia también llevan lo recibido por día (recibidoDia: legajo -> 6 cargas).
    const nuevoMed = (clave, medida) => ({ clave, m: medida, recibido: new Map(), recibidoDia: new Map() });
    const med1 = nuevoMed(criterio, m);
    const med2 = criterio2 !== null && criterio2 !== "cercania" ? nuevoMed(criterio2, medidaDe(criterio2, medidaOp)) : null;
    const ceros = [0, 0, 0, 0, 0, 0];
    // Ruta del vendedor por día: su cartera de hoy en la sucursal (todo el pool, no solo lo que cae dentro del radio)
    // más lo que recibió en este cálculo.
    const rutaDia = (md, l) => {
      const p = propias.get(l), r = md.recibidoDia.get(l) || ceros;
      return ceros.map((_, d) => ((p && p.dia[d]) || 0) + r[d]);
    };
    // Atraso de un candidato para el cliente del caso: el menor gana. Solo el criterio 1 puede ser mismo_pct o nivelar.
    function atrasoDe(md, l, caso) {
      const r = md.recibido.get(l) || 0;
      if (md.clave === "mismo_pct") { const p = propioDe(l); return p > 0 ? (r + pesoDe(caso.c, md.m)) / p : Infinity; }
      if (md.clave === "nivelar") return propioDe(l) + r;
      if (md.clave === "ruta_dia") {
        // Con plan, la carga más alta entre los días del cliente; sin plan, la ruta semanal total.
        const ruta = rutaDia(md, l), cd = cargaDia(caso.c);
        return cd.some((x) => x > 0) ? Math.max(...ruta.filter((_, d) => cd[d] > 0)) : ruta.reduce((a, b) => a + b, 0);
      }
      return r;
    }

    function sinReemplazo(caso) {
      return {
        legajo_reemplazo: "", reemplazo: "", tipo_reemplazo: "", segundo_legajo: "", segundo_vendedor: "",
        dist_reemplazo_m: null, confianza: "SIN REEMPLAZO",
        motivo: caso.ranking.length ? `todos los candidatos llegaron al tope (${tope})`
          : hab !== null ? "ningún reemplazante habilitado es compatible" : "sin otros vendedores compatibles en la sucursal",
      };
    }
    function asignado(leg, seg, d, confianza, notas) {
      carga.set(leg, (carga.get(leg) || 0) + 1);
      return {
        legajo_reemplazo: leg, reemplazo: info.get(leg).vendedor, tipo_reemplazo: info.get(leg).tipo,
        segundo_legajo: seg || "", segundo_vendedor: seg ? info.get(seg).vendedor : "",
        dist_reemplazo_m: Math.round(d), confianza, motivo: notas.join("; "),
      };
    }
    function notaHoreca(caso, esHor) {
      if (!caso.esTitularHoreca || esHor) return [];
      return [caso.horeca.length ? `HORECA de ${caso.ciudad} sin cupo` : `sin HORECA en ${caso.ciudad || "ciudad desconocida"}`];
    }

    function porCercania(caso) {
      const { ranking, dmin, votos, k } = caso;
      const i = ranking.findIndex((l) => !lleno(l));
      if (i < 0) return sinReemplazo(caso);
      const leg = ranking[i];
      const esHor = caso.horeca.includes(leg);
      const notas = notaHoreca(caso, esHor);
      if (i > 0) {
        const nombres = ranking.slice(0, i).map((l) => info.get(l).vendedor).join(", ");
        notas.push(`${nombres} ${i > 1 ? "completos" : "completo"} (tope ${tope}); ${i + 1}º candidato`);
      }
      if (esHor) notas.push(`HORECA atiende ${caso.ciudad} (${caso.cuentaHor.get(leg)} clientes)`);
      else notas.push(votos.has(leg) ? `${votos.get(leg)} de ${k} clientes cercanos son de este vendedor`
                                     : "sin candidato cercano con cupo; vendedor con cliente más cercano");
      const d = dmin.get(leg);
      return asignado(leg, ranking[i + 1], d, d > cfg.umbral_revisar_m ? "REVISAR" : "OK", notas);
    }

    // Criterios parejos: entre los elegibles con cupo gana el más atrasado; empata el más cercano y después el legajo.
    // Con criterio 2, el 1 arma la lista de casi empatados (atraso dentro del margen % del mejor) y el 2 elige entre ellos.
    // Elegibles: los HORECA de la ciudad (sin radio, la regla HORECA es por ciudad); si no hay con cupo, los minoristas
    // con un cliente dentro del radio; si tampoco, el compatible con cupo más cercano (fallback, siempre REVISAR).
    function porReparto(caso) {
      const peso = pesoDe(caso.c, m);
      let casi = 0;   // cuántos quedaron casi empatados en el criterio 1 (los desempató el criterio 2)
      // Los candidatos con cupo, del que va primero al último.
      const ordenar = (con) => {
        const a1 = new Map(con.map((l) => [l, atrasoDe(med1, l, caso)]));
        const base = con.sort((a, b) => cmpNum(a1.get(a), a1.get(b)) || porDist(a, b));
        if (criterio2 === null) return base;
        const mejor = a1.get(base[0]);
        // Sin excepción: con mejor = Infinity solo empatan los Infinity; con mejor = 0, solo los 0.
        const empatados = base.filter((l) => (mejor === Infinity ? a1.get(l) === Infinity : a1.get(l) <= mejor * (1 + margen / 100)));
        const a2 = new Map(empatados.map((l) => [l, med2 ? atrasoDe(med2, l, caso) : 0]));
        casi = empatados.length;
        empatados.sort((a, b) => cmpNum(a2.get(a), a2.get(b)) || porDist(a, b));
        return empatados.concat(base.filter((l) => !empatados.includes(l)));
      };
      const porDist = (a, b) => cmpNum(caso.dmin.get(a), caso.dmin.get(b)) || cmpStr(a, b);
      const minoristas = caso.ranking.filter((l) => !caso.horeca.includes(l));
      const grupos = [{ esHor: true, ls: caso.horeca },
                      { esHor: false, ls: minoristas.filter((l) => caso.dmin.get(l) <= radio) }];
      let orden = null, esHor = false, fallback = false;
      for (const g of grupos) {
        const con = g.ls.filter((l) => !lleno(l));
        if (con.length) { orden = ordenar(con); esHor = g.esHor; break; }
      }
      if (!orden) {
        orden = caso.ranking.filter((l) => !lleno(l)).sort(porDist);
        if (!orden.length) return sinReemplazo(caso);
        fallback = true;
      }
      const leg = orden[0];
      const r = med1.recibido.get(leg) || 0, p = propioDe(leg);
      const notas = notaHoreca(caso, esHor);
      const donde = esHor ? `entre los HORECA de ${caso.ciudad}` : `dentro de ${fmtKm(radio)} km`;
      if (fallback) notas.push(`nadie con cupo dentro de ${fmtKm(radio)} km; vendedor con cliente más cercano`);
      else if (criterio === "mismo_pct") {
        notas.push(p > 0 ? `mismo % de aumento en ${m}: queda +${fmtEs((100 * (r + peso)) / p, 1)} %`
                         : `mismo % de aumento en ${m}: sin cartera hoy`);
      } else if (criterio === "nivelar") notas.push(`nivelar en ${m}: cartera más chica ${donde} (${fmtMedida(p + r, m)})`);
      else if (criterio === "ruta_dia") {
        const ruta = rutaDia(med1, leg), cd = cargaDia(caso.c);
        if (cd.some((x) => x > 0)) {
          // El día del cliente que queda con la carga más alta (a igual carga, el primero de la semana).
          let dMax = -1;
          cd.forEach((x, d) => { if (x > 0 && (dMax < 0 || ruta[d] + x > ruta[dMax] + cd[dMax])) dMax = d; });
          notas.push(`ruta pareja por día: ${DIAS[dMax]} queda en ${fmtEs(ruta[dMax] + cd[dMax], 1)} visitas/sem ${donde}`);
        } else {
          notas.push(`ruta pareja por día (cliente sin plan): ruta semanal más liviana ${donde} (${fmtEs(ruta.reduce((a, b) => a + b, 0), 1)} visitas/sem)`);
        }
      } else notas.push(`parejo en ${m}: el que menos había recibido ${donde} (${fmtMedida(r, m)})`);
      if (!fallback && casi >= 2) {
        notas.push(`desempate por ${CRITERIOS[criterio2].toLowerCase()} entre ${casi} dentro del ${fmtEs(margen, margen % 1 ? 1 : 0)} %`);
      }
      for (const md of [med1, med2]) {
        if (!md) continue;
        md.recibido.set(leg, (md.recibido.get(leg) || 0) + pesoDe(caso.c, md.m));
        if (md.clave === "ruta_dia") {
          const cd = cargaDia(caso.c), ant = md.recibidoDia.get(leg) || ceros;
          md.recibidoDia.set(leg, ant.map((x, d) => x + cd[d]));
        }
      }
      const d = caso.dmin.get(leg);
      return asignado(leg, orden[1], d, fallback || d > cfg.umbral_revisar_m ? "REVISAR" : "OK", notas);
    }

    const filas = casos.map((caso) => {
      const { c } = caso;
      const fila = Object.assign({
        cliente: c.cliente, nombre: c.nombre, calle: c.calle, ciudad: c.ciudad, zona: c.zona, lat: c.lat, lon: c.lon,
        kilos_12m: c.kilos_12m || 0, frec_visita: c.frec_visita || 0,
        dias: c.dias || [], intervalo: c.intervalo || 0, visitas_sem: visitasSem(c), carga_dia: cargaDia(c),
        legajo_titular: c.legajo, titular: c.vendedor, tipo_titular: c.tipo, candidatos: caso.candidatos,
      }, criterio === "cercania" ? porCercania(caso) : porReparto(caso), { criterio: etiqueta });
      // Lo que propuso el cálculo: un cambio manual se compara contra esto y puede volver a esto.
      return Object.assign(fila, {
        propuesto_legajo: fila.legajo_reemplazo, propuesto_vendedor: fila.reemplazo, propuesto_tipo: fila.tipo_reemplazo,
        propuesto_dist: fila.dist_reemplazo_m, propuesto_confianza: fila.confianza, propuesto_motivo: fila.motivo,
        manual: false,
      });
    });
    filas.sort((a, b) => cmpStr(a.titular, b.titular) || cmpStr(a.zona, b.zona) || cmpStr(a.nombre, b.nombre)
      || cmpStr(a.cliente, b.cliente));
    return { filas, propias, resumen: resumir(filas, tope, propias),
             criterio: Object.assign({ clave: criterio, medida: m, radio_m: criterio === "cercania" ? null : radio, etiqueta },
                             criterio2 === null ? {} : { criterio2, margen_pct: margen }) };
  }

  // Cambio manual del reemplazo de un cliente (solo entre sus candidatos compatibles). Elegir de nuevo al
  // propuesto restaura la fila tal como la dejó el cálculo. No reasigna a nadie más.
  function aplicarCambioManual(resultado, cliente, legajo, cfg, tope) {
    const f = resultado.filas.find((x) => x.cliente === cliente);
    if (!f) throw new Error(`cliente no encontrado: ${cliente}`);
    if (legajo === f.propuesto_legajo) {
      Object.assign(f, { legajo_reemplazo: f.propuesto_legajo, reemplazo: f.propuesto_vendedor, tipo_reemplazo: f.propuesto_tipo,
                         dist_reemplazo_m: f.propuesto_dist, confianza: f.propuesto_confianza, motivo: f.propuesto_motivo,
                         manual: false });
    } else {
      const cand = f.candidatos.find((x) => x.legajo === legajo);
      if (!cand) throw new Error(`vendedor no compatible para ${cliente}: ${legajo}`);
      Object.assign(f, { legajo_reemplazo: cand.legajo, reemplazo: cand.vendedor, tipo_reemplazo: cand.tipo,
                         dist_reemplazo_m: cand.dist_m, confianza: cand.dist_m > cfg.umbral_revisar_m ? "REVISAR" : "OK",
                         motivo: `cambio manual (propuesto: ${f.propuesto_vendedor || "sin reemplazo"})`, manual: true });
    }
    resultado.resumen = resumir(resultado.filas, tope, resultado.propias);
    return resultado;
  }

  const COLUMNAS_CSV = ["cliente", "nombre", "calle", "ciudad", "zona", "kilos_ult12m", "frec_visita",
    "legajo_titular", "titular", "tipo_titular", "legajo_reemplazo", "reemplazo", "tipo_reemplazo",
    "segundo_legajo", "segundo_vendedor", "dist_reemplazo_m", "confianza", "motivo", "criterio", "dias_visita", "intervalo_sem"];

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

  // Números para Excel en español: coma decimal, sin separador de miles; crudos (sin el ' antifórmula).
  const kilosCSV = (v) => redondeo1(Number(v) || 0).toFixed(1).replace(".", ",");
  const enteroCSV = (v) => String(Math.round(Number(v) || 0));

  // Columna → celda: kilos y frecuencia van crudos con sus helpers numéricos, los códigos como ="...",
  // el resto como texto plano (escapado si hace falta).
  function celdaDe(f, col) {
    if (col === "kilos_ult12m") return kilosCSV(f.kilos_12m);
    if (col === "frec_visita") return enteroCSV(f.frec_visita);
    if (col === "dias_visita") return (f.dias || []).map((d) => DIAS[d - 1]).filter(Boolean).join("-");   // Lu-Ju
    if (col === "intervalo_sem") return f.intervalo ? enteroCSV(f.intervalo) : "";
    if (CODIGOS.has(col)) return celdaCodigo(f[col]);
    return celda(f[col]);
  }

  // Mismo formato que asignar.py: ";" y UTF-8 con BOM, así Excel lo abre directo.
  function filasCSV(filas) {
    const lineas = [COLUMNAS_CSV.join(";")].concat(filas.map((f) =>
      COLUMNAS_CSV.map((c) => celdaDe(f, c)).join(";")));
    return "\ufeff" + lineas.join("\r\n") + "\r\n";
  }

  function nombreArchivo(sucursal, fecha) {
    const dos = (n) => String(n).padStart(2, "0");
    const dia = `${fecha.getFullYear()}-${dos(fecha.getMonth() + 1)}-${dos(fecha.getDate())}`;
    return `reemplazos_${String(sucursal).replace(/[^\p{L}\p{N}]+/gu, "_")}_${dia}.csv`;
  }

  const API = { calcularReemplazos, aplicarCambioManual, resumir, carteraPropia, filasCSV, visitasSem, cargaDia, DIAS, nombreArchivo, COLUMNAS_CSV,
                celda, celdaCodigo, kilosCSV, enteroCSV };
  if (esNode) {
    module.exports = API;
    if (require.main === module) {
      const fs = require("fs");
      const e = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
      const r = calcularReemplazos(e.clientes, e.opciones, e.cfg);
      for (const cb of e.cambios || []) aplicarCambioManual(r, cb.cliente, cb.legajo, e.cfg, e.opciones.tope);
      process.stdout.write(JSON.stringify(Object.assign(r, { csv: filasCSV(r.filas) })));
    }
  } else {
    root.GDT_REEMPLAZOS = API;
  }
})(typeof self !== "undefined" ? self : this);
