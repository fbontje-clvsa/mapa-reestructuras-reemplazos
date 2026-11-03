/* Filtros GDT: decide qué clientes, zonas y celdas de la grilla se ven según los filtros elegidos.
   Funciona en navegador (global GDT_FILTROS) y en Node. Un filtro vacío no filtra.
   Fila de cliente: [lat, lon, legajo, zona, tipo_cliente, nombre, ciudad, codigo, calle, kilos_12m, frec_visita, plaza_campana]. */
(function (root) {
  const esNode = typeof module !== "undefined" && module.exports;

  // Dimensiones de lista (casilleros). Los kilos son un número aparte.
  const DIMENSIONES = ["tipoVend", "supervisor", "plazaCampa", "tipoCliente", "ciudad", "frec"];
  const ETIQUETA_TIPO = { "MINORISTA PLAZA": "Plaza", "MINORISTA CAMPA": "Campaña", "ESPECIAL": "Especial", "HORECA": "HORECA" };
  const FREC_MAX = 5;   // 5 o más visitas se agrupan en un solo valor

  function crear() {
    const f = { kilosMin: null };
    for (const d of DIMENSIONES) f[d] = new Set();
    return f;
  }

  const frecDe = (n) => { const x = Math.max(0, Math.trunc(Number(n) || 0)); return x >= FREC_MAX ? FREC_MAX + "+" : String(x); };
  const etiquetaTipo = (t) => ETIQUETA_TIPO[t] || t;

  // Filtros que dependen del vendedor titular: también apagan su zona y sus celdas de la grilla.
  function vendedorPasa(f, v) {
    return (!f.tipoVend.size || f.tipoVend.has(v.tipo)) && (!f.supervisor.size || f.supervisor.has(v.supervisor || ""));
  }

  function clientePasa(f, c, v) {
    if (!vendedorPasa(f, v)) return false;
    if (f.plazaCampa.size && !f.plazaCampa.has(c[11] || "")) return false;
    if (f.tipoCliente.size && !f.tipoCliente.has(c[4] || "")) return false;
    if (f.ciudad.size && !f.ciudad.has(c[6] || "")) return false;
    if (f.frec.size && !f.frec.has(frecDe(c[10]))) return false;
    if (f.kilosMin != null && !((c[9] || 0) >= f.kilosMin)) return false;
    return true;
  }

  function cantidadActivos(f) {
    let n = f.kilosMin != null ? 1 : 0;
    for (const d of DIMENSIONES) if (f[d].size) n++;
    return n;
  }
  const hayActivos = (f) => cantidadActivos(f) > 0;

  function limpiar(f, dimensiones) {
    for (const d of (dimensiones || DIMENSIONES)) f[d].clear();
    if (!dimensiones) f.kilosMin = null;
  }

  // Valores posibles de una dimensión en una sucursal, con cuántos clientes tiene cada uno.
  // Los valores vacíos se muestran como "(sin dato)" en la interfaz, pero no se ofrecen como filtro.
  function opciones(dim, clientes, V) {
    const cuenta = new Map();
    for (const c of clientes) {
      const v = V[c[2]];
      let val;
      if (dim === "tipoVend") val = v.tipo;
      else if (dim === "supervisor") val = v.supervisor || "";
      else if (dim === "plazaCampa") val = c[11] || "";
      else if (dim === "tipoCliente") val = c[4] || "";
      else if (dim === "ciudad") val = c[6] || "";
      else val = frecDe(c[10]);
      if (val === "") continue;
      cuenta.set(val, (cuenta.get(val) || 0) + 1);
    }
    const lista = [...cuenta].map(([valor, n]) => ({ valor, n }));
    if (dim === "frec") lista.sort((a, b) => parseInt(a.valor) - parseInt(b.valor));
    else if (dim === "tipoVend") lista.sort((a, b) => Object.keys(ETIQUETA_TIPO).indexOf(a.valor) - Object.keys(ETIQUETA_TIPO).indexOf(b.valor));
    else lista.sort((a, b) => b.n - a.n || (a.valor < b.valor ? -1 : 1));
    return lista;
  }

  const unir = (xs, max = 3) => xs.length <= max ? xs.join(", ") : xs.slice(0, max).join(", ") + ` y ${xs.length - max} más`;
  const ordenar = (set, orden) => [...set].sort(orden);

  // Frase que describe lo que se ve: es lo que lee el usuario para saber qué está filtrado.
  function frase(f, visibles, total, fmt, etiq) {
    const n = fmt || ((x) => String(x));
    const e = etiq || ((x) => x);
    const partes = [];
    if (f.tipoVend.size) partes.push("vendedores " + unir(ordenar(f.tipoVend, (a, b) => Object.keys(ETIQUETA_TIPO).indexOf(a) - Object.keys(ETIQUETA_TIPO).indexOf(b)).map(etiquetaTipo)));
    if (f.supervisor.size) partes.push("supervisión " + unir(ordenar(f.supervisor, (a, b) => (a < b ? -1 : 1)).map(e)));
    if (f.plazaCampa.size) partes.push(unir(ordenar(f.plazaCampa, (a, b) => (a < b ? -1 : 1)).map(e)));
    if (f.tipoCliente.size) partes.push(unir(ordenar(f.tipoCliente, (a, b) => (a < b ? -1 : 1)).map(e)));
    if (f.ciudad.size) partes.push("en " + unir(ordenar(f.ciudad, (a, b) => (a < b ? -1 : 1)).map(e)));
    if (f.frec.size) partes.push("frecuencia " + unir(ordenar(f.frec, (a, b) => parseInt(a) - parseInt(b))));
    if (f.kilosMin != null) partes.push(`desde ${n(f.kilosMin)} kg/12m`);
    return { visibles: n(visibles), total: n(total), partes };
  }

  const API = { DIMENSIONES, FREC_MAX, crear, frecDe, etiquetaTipo, vendedorPasa, clientePasa, cantidadActivos, hayActivos,
                limpiar, opciones, frase };
  if (esNode) module.exports = API; else root.GDT_FILTROS = API;
})(typeof self !== "undefined" ? self : this);
