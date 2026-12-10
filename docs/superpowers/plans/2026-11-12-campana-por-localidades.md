# Campaña por localidades: plan de implementación

> **Para agentes:** SUB-SKILL REQUERIDA: usar superpowers:subagent-driven-development (recomendado) o superpowers:executing-plans para ejecutar este plan tarea por tarea. Los pasos usan casilleros (`- [ ]`).

**Objetivo:** en la pestaña Reemplazos, un modo "Por localidad" que reparte los clientes del ausente por localidad entera (a un vendedor o al Directo), con sugerencia automática, mapa, resumen y CSV.

**Arquitectura:** un módulo nuevo `static/campana.js` (navegador `GDT_CAMPANA` + Node, como `reemplazos.js`) arma las localidades, pide la sugerencia a `calcularReemplazos` con un cliente sintético por localidad (`opciones.casos`) y aplica la asignación devolviendo filas por cliente con el mismo formato que los reemplazos. La plantilla lo inyecta con `__CAMPANA_JS__` y suma el selector, la tabla de localidades y los ajustes de resumen, popup y bordes.

**Tecnologías:** JavaScript plano (sin build), Node para los tests vía pytest, Python 3.12 (pandas) para generar el mapa, Leaflet en la plantilla.

**Spec:** `docs/superpowers/specs/2026-11-12-reemplazos-dia-y-campana-design.md`, sección 4 y sus tests.

## Restricciones generales

- Textos para el usuario en castellano rioplatense.
- Códigos de cliente, legajo y zona con ceros a la izquierda: en el CSV van como `="…"` (ya lo hace `filasCSV`).
- Archivos UTF-8.
- `static/*.js` funciona en navegador y en Node sin dependencias externas.
- CSV de localidades: mismas columnas que reemplazos (`COLUMNAS_CSV`), una fila por cliente.
- Directo: `tipo_reemplazo = "DIRECTO"`, `confianza = "DIRECTO"`, `motivo = "localidad <X> sin asignar: queda en Directo"`. Vendedor: `motivo = "localidad <X> asignada a <vendedor>"`, más `" (sugerido)"` si coincide con la sugerencia. La confianza se calcula por distancia (`> cfg.umbral_revisar_m` → `REVISAR`, si no `OK`).
- Ciudad normalizada: sin espacios al inicio o al final, en mayúsculas; si está vacía, `"(sin localidad)"`.
- Los tests existentes tienen que seguir pasando sin cambios (`python -m pytest -q`; hoy pasan 162).

---

### Tarea 1: `calcularReemplazos` acepta casos sintéticos

**Archivos:**
- Modificar: `static/reemplazos.js` (`pesoDe` línea 55, `casos` línea 302, `asignado` líneas 351-358 y sus dos llamadas en 379 y 448)
- Test: `tests/test_reemplazos_js.py` (agregar al final)

**Interfaces:**
- Produce: `calcularReemplazos(clientes, opciones, cfg)` con `opciones.casos` opcional (arreglo de clientes con la misma forma que los de `clientes`, más `n_clientes`, `visitas_sem` y `carga_dia` opcionales). Si viene `casos`, se reparten esos y no los clientes de los ausentes. El pool sigue saliendo de `clientes` sin los ausentes. El tope suma `c.n_clientes || 1` por asignación. Con la medida `clientes`, el peso es `c.n_clientes || 1`.

- [ ] **Paso 1: escribir los tests que fallan**

Agregar al final de `tests/test_reemplazos_js.py`:

```python
def sintetico(cod, lat, lon, legajo="A", n=1, kilos=0.0, ciudad="ROSARIO"):
    c = cli(cod, lat, lon, legajo, ciudad=ciudad, kilos=kilos)
    c.update(n_clientes=n)
    return c


def test_casos_reemplaza_a_los_clientes_del_ausente(tmp_path):
    clientes = grupo("A", "A", -32.950, -60.650, 3) + grupo("B", "B", -32.950, -60.640, 3)
    casos = [sintetico("LOC:X", -32.950, -60.641, n=3)]
    r = correr(tmp_path, clientes, ["A"], casos=casos)
    assert [f["cliente"] for f in r["filas"]] == ["LOC:X"]
    assert r["filas"][0]["legajo_reemplazo"] == "B"


def test_tope_cuenta_n_clientes_de_cada_caso(tmp_path):
    clientes = (grupo("A", "A", -32.950, -60.650, 2) + grupo("B", "B", -32.950, -60.645, 3)
                + grupo("C", "C", -32.950, -60.620, 3))
    casos = [sintetico("LOC:X", -32.950, -60.646, n=3), sintetico("LOC:Y", -32.950, -60.6455, n=3)]
    filas = {f["cliente"]: f for f in correr(tmp_path, clientes, ["A"], tope=3, casos=casos)["filas"]}
    # El primero llena a B (3 clientes = tope); el segundo ya no entra y va a C.
    assert sorted(f["legajo_reemplazo"] for f in filas.values()) == ["B", "C"]


def test_parejo_en_clientes_pesa_n_clientes(tmp_path):
    clientes = (grupo("A", "A", -32.950, -60.650, 2) + grupo("B", "B", -32.950, -60.645, 3)
                + grupo("C", "C", -32.950, -60.640, 3))
    casos = [sintetico("LOC:G", -32.950, -60.646, n=5), sintetico("LOC:P1", -32.950, -60.646, n=1),
             sintetico("LOC:P2", -32.950, -60.646, n=1)]
    filas = {f["cliente"]: f["legajo_reemplazo"]
             for f in correr(tmp_path, clientes, ["A"], criterio="parejo_clientes", radio_m=5000, casos=casos)["filas"]}
    # G (5 clientes) va primero al más cercano (B); P1 y P2 van a C, que recibió 0 y después 1 contra los 5 de B.
    assert filas == {"LOC:G": "B", "LOC:P1": "C", "LOC:P2": "C"}
```

- [ ] **Paso 2: correrlos y ver que fallan**

Correr: `python -m pytest tests/test_reemplazos_js.py -q -k "casos or n_clientes"`
Esperado: los 3 FALLAN (las filas salen con los clientes de A, el tope cuenta 1 y P2 va a B).

- [ ] **Paso 3: implementar**

En `static/reemplazos.js`:

1. Línea 55, el peso por clientes cuenta `n_clientes`:
```js
  const pesoDe = (c, m) => (m === "clientes" ? c.n_clientes || 1 : m === "kilos" ? c.kilos_12m || 0 : visitasSem(c));
```
Actualizar el comentario de arriba: `// Peso de un cliente en la medida del criterio (un cliente sintético de campaña pesa n_clientes en "clientes").`

2. Línea 302, los casos salen de `opciones.casos` si vienen:
```js
    // opciones.casos (campaña por localidad): clientes sintéticos a repartir en lugar de los del ausente.
    const casos = (opciones.casos || deSuc.filter((c) => aus.has(c.legajo))).map(casoDe);
```

3. `asignado` recibe el caso y suma `n_clientes` al tope:
```js
    function asignado(caso, leg, seg, d, confianza, notas) {
      carga.set(leg, (carga.get(leg) || 0) + (caso.c.n_clientes || 1));
```
(el resto de la función queda igual), y en sus dos llamadas:
```js
      return asignado(caso, leg, ranking[i + 1], d, d > cfg.umbral_revisar_m ? "REVISAR" : "OK", notas);
```
```js
      return asignado(caso, leg, orden[1], d, fallback || d > cfg.umbral_revisar_m ? "REVISAR" : "OK", notas);
```

- [ ] **Paso 4: correr toda la suite de reemplazos**

Correr: `python -m pytest tests/test_reemplazos_js.py tests/test_paridad_js.py -q`
Esperado: todo PASA (los nuevos y los existentes).

- [ ] **Paso 5: commit**

```bash
git add static/reemplazos.js tests/test_reemplazos_js.py
git commit -m "feat(reemplazos): casos sintéticos y tope por n_clientes para la campaña"
```

---

### Tarea 2: módulo `static/campana.js`

**Archivos:**
- Crear: `static/campana.js`
- Crear: `tests/test_campana_js.py`

**Interfaces:**
- Consume: de `reemplazos.js`, `calcularReemplazos` (con `opciones.casos`, tarea 1), `visitasSem`, `cargaDia`, `carteraPropia`, `resumir` y `filasCSV`. De `asignador.js`, `haversineM`.
- Produce (global `GDT_CAMPANA` en el navegador):
  - `localidadesDe(clientes, sucursal, ausentes)` → `[{ciudad, sucursal, clientes: [códigos], n, kilos, visitas_sem, carga_dia: [6], lat, lon, legajo, vendedor, tipo, ciudad_original}]`, ordenado por kilos descendente y después por ciudad. `legajo`, `vendedor` y `tipo` son los del titular con más clientes en la localidad (si empatan, el legajo menor).
  - `sugerirLocalidades(clientes, opciones, cfg)` → `{localidades: [... lo anterior + sugerido, sugerido_nombre, dist_m, confianza, motivo, candidatos], criterio}`. `opciones` es la misma que la de `calcularReemplazos` (sucursal, ausentes, tope, reemplazantes y criterio).
  - `aplicarLocalidades(clientes, localidades, asignacion, directos, cfg, tope)` → `{filas, propias, resumen, criterio: {clave: "localidad", etiqueta: "Por localidad"}}`. `asignacion = {ciudad: legajo | "DIRECTO:<legajo>"}`. `directos = [{legajo, nombre}]` de la sucursal. Lo que falta o viene vacío va al primer Directo. Si no hay Directo, la fila queda `SIN REEMPLAZO`.
  - `SIN_LOCALIDAD = "(sin localidad)"`, `normCiudad(s)`.

- [ ] **Paso 1: escribir los tests que fallan**

Crear `tests/test_campana_js.py`:

```python
"""Campaña por localidad (static/campana.js), probada vía Node con datos sintéticos."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.test_reemplazos_js import CFG, cli, grupo

RAIZ = Path(__file__).resolve().parents[1]
JS = RAIZ / "static" / "campana.js"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="requiere node")
DIRECTOS = [{"legajo": "0D1", "nombre": "DIRECTO ROSARIO"}, {"legajo": "0D2", "nombre": "DIRECTO DOS"}]


def correr(tmp_path, clientes, ausentes, asignacion=None, directos=DIRECTOS, usar_sugerencias=False, tope=None, **crit):
    p = tmp_path / "entrada.json"
    p.write_text(json.dumps(dict(clientes=clientes, cfg=CFG, asignacion=asignacion or {}, directos=directos,
                                 usar_sugerencias=usar_sugerencias,
                                 opciones=dict(sucursal="Rosario", ausentes=ausentes, tope=tope, **crit))),
                 encoding="utf-8")
    out = subprocess.run(["node", str(JS), str(p)], capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def escenario():
    """A (ausente) tiene 3 clientes en FUNES, pegados a B, y 2 en ROSARIO, pegados a C."""
    return (grupo("F", "A", -32.920, -60.810, 3, ciudad="FUNES", kilos=100.0)
            + grupo("R", "A", -32.950, -60.650, 2, ciudad="ROSARIO", kilos=10.0)
            + grupo("B", "B", -32.9201, -60.810, 4, ciudad="FUNES")
            + grupo("C", "C", -32.9501, -60.650, 4, ciudad="ROSARIO"))


def test_agrupa_por_ciudad_normalizada(tmp_path):
    clientes = [cli("1", -32.95, -60.65, "A", ciudad="Rosario", kilos=5.0),
                cli("2", -32.96, -60.66, "A", ciudad=" ROSARIO ", kilos=5.0),
                cli("3", -32.92, -60.81, "A", ciudad="FUNES", kilos=20.0),
                cli("4", -32.90, -60.70, "A", ciudad="", kilos=1.0),
                cli("5", -32.95, -60.65, "B")]
    locs = correr(tmp_path, clientes, ["A"])["localidades"]
    assert [(l["ciudad"], l["n"], l["clientes"]) for l in locs] == [
        ("FUNES", 1, ["3"]), ("ROSARIO", 2, ["1", "2"]), ("(sin localidad)", 1, ["4"])]
    ros = locs[1]
    assert ros["kilos"] == 10.0 and ros["legajo"] == "A"
    assert abs(ros["lat"] - (-32.955)) < 1e-9 and abs(ros["lon"] - (-60.655)) < 1e-9


def test_sugerencia_mueve_cada_localidad_entera_a_un_vendedor(tmp_path):
    r = correr(tmp_path, escenario(), ["A"], usar_sugerencias=True)
    sug = {l["ciudad"]: l["sugerido"] for l in r["localidades"]}
    assert sug == {"FUNES": "B", "ROSARIO": "C"}
    filas = r["resultado"]["filas"]
    assert {f["cliente"]: f["legajo_reemplazo"] for f in filas} == {
        "F0": "B", "F1": "B", "F2": "B", "R0": "C", "R1": "C"}
    f0 = next(f for f in filas if f["cliente"] == "F0")
    assert f0["motivo"] == "localidad FUNES asignada a VB (sugerido)"
    assert f0["confianza"] == "OK" and f0["dist_reemplazo_m"] < 50


def test_tope_cuenta_los_clientes_de_la_localidad(tmp_path):
    # FUNES y ROSARIO pegados a B; C más lejos. Con tope 3, FUNES (3 clientes) llena a B y ROSARIO va a C.
    clientes = (grupo("F", "A", -32.950, -60.650, 3, ciudad="FUNES", kilos=100.0)
                + grupo("R", "A", -32.950, -60.6505, 2, ciudad="ROSARIO", kilos=10.0)
                + grupo("B", "B", -32.9501, -60.650, 4) + grupo("C", "C", -32.950, -60.630, 4))
    sug = {l["ciudad"]: l["sugerido"] for l in correr(tmp_path, clientes, ["A"], tope=3)["localidades"]}
    assert sug == {"FUNES": "B", "ROSARIO": "C"}


def test_lo_no_asignado_queda_en_el_primer_directo(tmp_path):
    r = correr(tmp_path, escenario(), ["A"], asignacion={"ROSARIO": "C"})
    filas = {f["cliente"]: f for f in r["resultado"]["filas"]}
    f = filas["F0"]
    assert (f["legajo_reemplazo"], f["reemplazo"], f["tipo_reemplazo"], f["confianza"]) == \
           ("0D1", "DIRECTO ROSARIO", "DIRECTO", "DIRECTO")
    assert f["motivo"] == "localidad FUNES sin asignar: queda en Directo" and f["dist_reemplazo_m"] is None
    assert filas["R0"]["motivo"] == "localidad ROSARIO asignada a VC (sugerido)"
    cargas = {c["legajo"]: c for c in r["resultado"]["resumen"]["cargas"]}
    assert cargas["0D1"]["tipo"] == "DIRECTO" and cargas["0D1"]["n"] == 3 and cargas["C"]["n"] == 2


def test_asignar_a_un_directo_elegido_y_a_un_no_sugerido(tmp_path):
    r = correr(tmp_path, escenario(), ["A"], asignacion={"FUNES": "DIRECTO:0D2", "ROSARIO": "B"})
    filas = {f["cliente"]: f for f in r["resultado"]["filas"]}
    assert filas["F1"]["legajo_reemplazo"] == "0D2"
    assert filas["R1"]["legajo_reemplazo"] == "B" and filas["R1"]["motivo"] == "localidad ROSARIO asignada a VB"


def test_sin_directo_lo_no_asignado_queda_sin_reemplazo(tmp_path):
    r = correr(tmp_path, escenario(), ["A"], directos=[])
    f = r["resultado"]["filas"][0]
    assert f["legajo_reemplazo"] == "" and f["confianza"] == "SIN REEMPLAZO"
    assert f["motivo"].endswith("sin asignar: la sucursal no tiene Directo")


def test_csv_tiene_una_fila_por_cliente(tmp_path):
    r = correr(tmp_path, escenario(), ["A"], usar_sugerencias=True)
    lineas = r["csv"].lstrip("﻿").strip("\r\n").split("\r\n")
    assert len(lineas) == 1 + 5
    assert lineas[0].startswith("cliente;nombre;")
```

- [ ] **Paso 2: correrlos y ver que fallan**

Correr: `python -m pytest tests/test_campana_js.py -q`
Esperado: FALLAN todos (`static/campana.js` no existe).

- [ ] **Paso 3: implementar `static/campana.js`**

```js
/* Campaña GDT: reparte los clientes de un vendedor ausente por localidad entera, a un vendedor de la sucursal o
   al Directo. La sugerencia usa la misma regla que los reemplazos con un cliente sintético por localidad.
   Funciona en navegador (global GDT_CAMPANA) y en Node. */
(function (root) {
  const esNode = typeof module !== "undefined" && module.exports;
  const { haversineM } = esNode ? require("./asignador.js") : root.GDT;
  const R = esNode ? require("./reemplazos.js") : root.GDT_REEMPLAZOS;

  const cmpStr = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  const redondeo1 = (x) => Math.round(x * 10) / 10;
  const redondeo2 = (x) => Math.round(x * 100) / 100;
  const SIN_LOCALIDAD = "(sin localidad)";
  const normCiudad = (s) => String(s || "").trim().toUpperCase() || SIN_LOCALIDAD;
  const PREFIJO = "LOC:";

  // Localidades de los ausentes en la sucursal: clientes, kilos, visitas, carga por día, centroide simple y
  // el titular con más clientes ahí (da el tipo para la regla minorista / HORECA).
  function localidadesDe(clientes, sucursal, ausentes) {
    const aus = new Set(ausentes), grupos = new Map();
    for (const c of clientes) {
      if (c.sucursal !== sucursal || !aus.has(c.legajo)) continue;
      const k = normCiudad(c.ciudad);
      if (!grupos.has(k)) grupos.set(k, []);
      grupos.get(k).push(c);
    }
    const out = [...grupos].map(([ciudad, cs]) => {
      const carga = [0, 0, 0, 0, 0, 0], cuenta = new Map();
      let kilos = 0, visitas = 0, lat = 0, lon = 0;
      for (const c of cs) {
        kilos += c.kilos_12m || 0; visitas += R.visitasSem(c); lat += c.lat; lon += c.lon;
        R.cargaDia(c).forEach((x, d) => { carga[d] += x; });
        cuenta.set(c.legajo, (cuenta.get(c.legajo) || 0) + 1);
      }
      const leg = [...cuenta.keys()].sort((a, b) => (cuenta.get(b) - cuenta.get(a)) || cmpStr(a, b))[0];
      const tit = cs.find((c) => c.legajo === leg);
      return { ciudad, sucursal, clientes: cs.map((c) => c.cliente), n: cs.length, kilos: redondeo1(kilos),
               visitas_sem: redondeo2(visitas), carga_dia: carga, lat: lat / cs.length, lon: lon / cs.length,
               legajo: leg, vendedor: tit.vendedor, tipo: tit.tipo, ciudad_original: tit.ciudad || "" };
    });
    return out.sort((a, b) => (b.kilos - a.kilos) || cmpStr(a.ciudad, b.ciudad));
  }

  // Sugerencia: calcularReemplazos con un cliente sintético por localidad, así valen todos los criterios,
  // el radio, el tope (cuenta los clientes de la localidad), HORECA y el criterio 2.
  function sugerirLocalidades(clientes, opciones, cfg) {
    const locs = localidadesDe(clientes, opciones.sucursal, opciones.ausentes);
    const casos = locs.map((l) => ({
      cliente: PREFIJO + l.ciudad, nombre: l.ciudad, calle: "", ciudad: l.ciudad_original, zona: "",
      lat: l.lat, lon: l.lon, legajo: l.legajo, vendedor: l.vendedor, tipo: l.tipo, sucursal: l.sucursal,
      kilos_12m: l.kilos, frec_visita: 0, visitas_sem: l.visitas_sem, carga_dia: l.carga_dia, n_clientes: l.n,
    }));
    const r = R.calcularReemplazos(clientes, Object.assign({}, opciones, { casos }), cfg);
    const porCod = new Map(r.filas.map((f) => [f.cliente, f]));
    return {
      localidades: locs.map((l) => {
        const f = porCod.get(PREFIJO + l.ciudad);
        return Object.assign({}, l, { sugerido: f.legajo_reemplazo, sugerido_nombre: f.reemplazo, dist_m: f.dist_reemplazo_m,
                                      confianza: f.confianza, motivo: f.motivo, candidatos: f.candidatos });
      }),
      criterio: r.criterio,
    };
  }

  // Filas por cliente (mismo formato que calcularReemplazos) según la asignación de cada localidad.
  function aplicarLocalidades(clientes, localidades, asignacion, directos, cfg, tope) {
    const enLoc = new Map();
    for (const l of localidades) for (const cod of l.clientes) enLoc.set(cod, l);
    const suc = localidades.length ? localidades[0].sucursal : null;
    const deAus = clientes.filter((c) => c.sucursal === suc && enLoc.has(c.cliente));
    const aus = new Set(deAus.map((c) => c.legajo));
    const pool = clientes.filter((c) => c.sucursal === suc && !aus.has(c.legajo));
    const porLeg = new Map();
    for (const c of pool) {
      if (!porLeg.has(c.legajo)) porLeg.set(c.legajo, []);
      porLeg.get(c.legajo).push(c);
    }
    const dirs = directos || [];
    const dirPorLeg = new Map(dirs.map((d) => [d.legajo, d]));
    const asig = asignacion || {};

    const filas = deAus.map((c) => {
      const l = enLoc.get(c.cliente);
      let v = asig[l.ciudad];
      if (v == null || v === "") v = dirs.length ? `DIRECTO:${dirs[0].legajo}` : "";
      let res;
      if (v.startsWith("DIRECTO:")) {
        const d = dirPorLeg.get(v.slice("DIRECTO:".length));
        if (!d) throw new Error(`Directo desconocido en la sucursal: ${v}`);
        res = { legajo_reemplazo: d.legajo, reemplazo: d.nombre, tipo_reemplazo: "DIRECTO", dist_reemplazo_m: null,
                confianza: "DIRECTO", motivo: `localidad ${l.ciudad} sin asignar: queda en Directo` };
      } else if (v === "") {
        res = { legajo_reemplazo: "", reemplazo: "", tipo_reemplazo: "", dist_reemplazo_m: null, confianza: "SIN REEMPLAZO",
                motivo: `localidad ${l.ciudad} sin asignar: la sucursal no tiene Directo` };
      } else {
        const ps = porLeg.get(v);
        if (!ps) throw new Error(`vendedor no disponible en la sucursal: ${v}`);
        let d = Infinity;
        for (const p of ps) d = Math.min(d, haversineM(c.lat, c.lon, p.lat, p.lon));
        res = { legajo_reemplazo: v, reemplazo: ps[0].vendedor, tipo_reemplazo: ps[0].tipo, dist_reemplazo_m: Math.round(d),
                confianza: d > cfg.umbral_revisar_m ? "REVISAR" : "OK",
                motivo: `localidad ${l.ciudad} asignada a ${ps[0].vendedor}` + (v === l.sugerido ? " (sugerido)" : "") };
      }
      const fila = Object.assign({
        cliente: c.cliente, nombre: c.nombre, calle: c.calle, ciudad: c.ciudad, zona: c.zona, lat: c.lat, lon: c.lon,
        kilos_12m: c.kilos_12m || 0, frec_visita: c.frec_visita || 0,
        dias: c.dias || [], intervalo: c.intervalo || 0, visitas_sem: R.visitasSem(c), carga_dia: R.cargaDia(c),
        legajo_titular: c.legajo, titular: c.vendedor, tipo_titular: c.tipo, candidatos: l.candidatos || [],
        localidad: l.ciudad, segundo_legajo: "", segundo_vendedor: "",
      }, res, { criterio: "Por localidad" });
      return Object.assign(fila, {
        propuesto_legajo: fila.legajo_reemplazo, propuesto_vendedor: fila.reemplazo, propuesto_tipo: fila.tipo_reemplazo,
        propuesto_dist: fila.dist_reemplazo_m, propuesto_confianza: fila.confianza, propuesto_motivo: fila.motivo,
        manual: false,
      });
    });
    filas.sort((a, b) => cmpStr(a.titular, b.titular) || cmpStr(a.zona, b.zona) || cmpStr(a.nombre, b.nombre)
      || cmpStr(a.cliente, b.cliente));
    const propias = R.carteraPropia(pool);
    return { filas, propias, resumen: R.resumir(filas, tope == null ? null : tope, propias),
             criterio: { clave: "localidad", etiqueta: "Por localidad" } };
  }

  const API = { localidadesDe, sugerirLocalidades, aplicarLocalidades, normCiudad, SIN_LOCALIDAD };
  if (esNode) {
    module.exports = API;
    if (require.main === module) {
      // Uso en tests: node campana.js entrada.json -> {localidades, criterio, resultado, csv}
      const fs = require("fs");
      const e = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
      const s = sugerirLocalidades(e.clientes, e.opciones, e.cfg);
      const asig = Object.assign({}, e.asignacion || {});
      if (e.usar_sugerencias) for (const l of s.localidades) if (l.sugerido) asig[l.ciudad] = l.sugerido;
      const r = aplicarLocalidades(e.clientes, s.localidades, asig, e.directos, e.cfg, e.opciones.tope);
      process.stdout.write(JSON.stringify({ localidades: s.localidades, criterio: s.criterio, resultado: r, csv: R.filasCSV(r.filas) }));
    }
  } else {
    root.GDT_CAMPANA = API;
  }
})(typeof self !== "undefined" ? self : this);
```

- [ ] **Paso 4: correr los tests**

Correr: `python -m pytest tests/test_campana_js.py tests/test_reemplazos_js.py -q`
Esperado: todo PASA. Si un test de escenario falla por geometría (por ejemplo, el sugerido sale cambiado), revisar las coordenadas del escenario y no la regla: la sugerencia es la de `calcularReemplazos`, que ya está probada.

- [ ] **Paso 5: commit**

```bash
git add static/campana.js tests/test_campana_js.py
git commit -m "feat(campana): localidades del ausente, sugerencia y asignación a vendedor o Directo"
```

---

### Tarea 3: inyectar `campana.js` en el mapa

**Archivos:**
- Modificar: `gdt/mapa.py:85-95` (`renderizar`)
- Modificar: `generar_mapa.py:52-54`
- Modificar: `static/plantilla.html:404` (agregar el `<script>`)
- Test: `tests/test_mapa.py:78-80`

**Interfaces:**
- Produce: `renderizar(datos, plantilla_path, asignador_js_path, reemplazos_js_path, filtros_js_path, reestructura_js_path, campana_js_path)`. El HTML incluye `campana.js` después de `reemplazos.js`, así que `GDT_CAMPANA` existe en la plantilla.

- [ ] **Paso 1: test que falla.** En `tests/test_mapa.py`, cambiar la llamada a `renderizar` (líneas 78-79) y la aserción de la línea 80:

```python
    html = renderizar(datos, RAIZ / "static" / "plantilla.html", RAIZ / "static" / "asignador.js",
                      RAIZ / "static" / "reemplazos.js", RAIZ / "static" / "filtros.js", RAIZ / "static" / "reestructura.js",
                      RAIZ / "static" / "campana.js")
    assert "__DATOS__" not in html and "__ASIGNADOR_JS__" not in html and "__REEMPLAZOS_JS__" not in html
    assert "__CAMPANA_JS__" not in html and "root.GDT_CAMPANA = API" in html
```

Si hay otras llamadas a `renderizar` en `tests/` (buscar con `grep -n "renderizar(" tests/*.py`), sumarles el mismo argumento.

- [ ] **Paso 2:** `python -m pytest tests/test_mapa.py -q`. Esperado: FALLA (`renderizar` no recibe 7 argumentos).

- [ ] **Paso 3: implementar.**

`gdt/mapa.py`:
```python
def renderizar(datos, plantilla_path, asignador_js_path, reemplazos_js_path, filtros_js_path, reestructura_js_path,
               campana_js_path):
    plantilla = Path(plantilla_path).read_text(encoding="utf-8")
    js = Path(asignador_js_path).read_text(encoding="utf-8")
    js_reemp = Path(reemplazos_js_path).read_text(encoding="utf-8")
    js_filtros = Path(filtros_js_path).read_text(encoding="utf-8")
    js_reest = Path(reestructura_js_path).read_text(encoding="utf-8")
    js_camp = Path(campana_js_path).read_text(encoding="utf-8")
    # "<\/" es JSON valido y evita que un nombre con "</script>" corte el bloque de datos.
    embebido = json.dumps(datos, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return (plantilla.replace("__ASIGNADOR_JS__", js).replace("__REEMPLAZOS_JS__", js_reemp)
            .replace("__FILTROS_JS__", js_filtros).replace("__REESTRUCTURA_JS__", js_reest)
            .replace("__CAMPANA_JS__", js_camp).replace("__DATOS__", embebido))
```

`generar_mapa.py`, en la llamada:
```python
    html = renderizar(datos, RAIZ / "static" / "plantilla.html",
                      RAIZ / "static" / "asignador.js", RAIZ / "static" / "reemplazos.js", RAIZ / "static" / "filtros.js",
                      RAIZ / "static" / "reestructura.js", RAIZ / "static" / "campana.js")
```

`static/plantilla.html`, después de `<script>__REEMPLAZOS_JS__</script>`:
```html
<script>__CAMPANA_JS__</script>
```

Revisar también `generar_mapa_sin_reemplazos.cmd`: si llama a `renderizar` de esta rama (no debería, porque usa el worktree `GDT_original`), no tocarlo.

- [ ] **Paso 4:** `python -m pytest tests/test_mapa.py -q`. Esperado: PASA.

- [ ] **Paso 5: commit**

```bash
git add gdt/mapa.py generar_mapa.py static/plantilla.html tests/test_mapa.py
git commit -m "feat(mapa): inyectar campana.js en el mapa"
```

---

### Tarea 4: interfaz "Por localidad" en la pestaña Reemplazos

**Archivos:**
- Modificar: `static/plantilla.html` (marcado del panel ~línea 351, CSS ~línea 132, `BORDE` línea 740, `popupFila` línea 752, `puedeDescartar` línea 1090, `CAMPOS_CRITERIO` ~línea 1135, `resumenReemplazos` ~línea 1199, el manejador de `r-calcular` ~línea 1250)

**Interfaces:**
- Consume: `GDT_CAMPANA.sugerirLocalidades`, `GDT_CAMPANA.aplicarLocalidades` (tarea 2), `DATOS.directos[suc]` (ya existe) y `GDT_REEMPLAZOS.filasCSV`.
- Estado: en modo localidad, `reemp` tiene además `modo: "localidad"`, `localidades`, `asignacion` y `criterioSug`.

- [ ] **Paso 1: marcado.** Entre `<p class="ayuda" id="r-plan-info"></p>` y `<div class="acciones">`:

```html
        <label class="campo" for="r-reparto">Reparto</label>
        <select id="r-reparto"><option value="cliente">Por cliente</option><option value="localidad">Por localidad</option></select>
        <p class="ayuda">Por localidad: cada localidad del ausente va entera a un vendedor o queda en el Directo. El criterio de arriba arma la sugerencia.</p>
```

- [ ] **Paso 2: CSS.** Junto a las reglas de `#r-resumen` (~línea 132):

```css
  .localidades { margin: 10px 0 14px; }
  .loc-acciones { display: flex; gap: 14px; margin-bottom: 6px; }
  table.loc { width: 100%; border-collapse: collapse; font-size: 12px; }
  table.loc th, table.loc td { text-align: left; vertical-align: top; padding: 4px 3px; border-bottom: 1px solid var(--linea); }
  table.loc td.num, table.loc th.num { text-align: right; }
  table.loc select { width: 100%; max-width: 160px; font-size: 12px; }
```
Si existe `.tag.REVISAR` o una regla parecida para las etiquetas de confianza, sumar `.tag.DIRECTO` con fondo gris claro (`#e5e7eb`) y texto `#374151`, siguiendo el mismo patrón.

- [ ] **Paso 3: bordes y popup.** `BORDE` (línea 740):
```js
  const BORDE = { OK: "#111827", REVISAR: "#d97706", "SIN REEMPLAZO": "#6b7280", DIRECTO: "#6b7280" };
```
Al principio de `popupFila(f)`, después de crear `div` y asignarle `className`:
```js
    if (reemp && reemp.modo === "localidad") {
      div.innerHTML = detalleFila(f) + '<p class="ayuda" style="margin:6px 0 0">Para cambiarlo, cambiá la localidad en la tabla del panel.</p>';
      return div;
    }
```

- [ ] **Paso 4: confirmar antes de descartar asignaciones.** Reemplazar `puedeDescartar`:
```js
  function puedeDescartar() {
    const a = reemp && reemp.modo === "localidad" ? Object.keys(reemp.asignacion).length : 0;
    if (a) return confirm(`Hay ${a} localidades asignadas. Si seguís se descartan. ¿Continuar?`);
    const n = reemp ? reemp.resumen.manuales : 0;
    return !n || confirm(`Hay ${n} cambios manuales. Si seguís se descartan. ¿Continuar?`);
  }
```

- [ ] **Paso 5: el selector invalida.** Sumar `"r-reparto"` al final de `CAMPOS_CRITERIO`:
```js
  const CAMPOS_CRITERIO = ["r-criterio", "r-medida", "r-radio", "r-criterio2", "r-margen", "r-reparto"];
```
(usa `change`, igual que los otros `select`).

- [ ] **Paso 6: cálculo y asignación.** Antes de `resumenReemplazos`, agregar:
```js
  // ---- Reparto por localidad (campaña) ------------------------------------------------------------
  const directosDe = (suc) => (DATOS.directos || {})[suc] || [];
  const colorDe = (l) => (V[l] ? V[l].color : "#9ca3af");   // el Directo no está en V: gris
  function aplicarAsignacion() {
    const r = GDT_CAMPANA.aplicarLocalidades(todos, reemp.localidades, reemp.asignacion, directosDe(reemp.sucursal), cfg, reemp.tope);
    Object.assign(reemp, r, { criterio: { clave: "localidad", etiqueta: `Por localidad (sugerencias por ${reemp.criterioSug.etiqueta})`,
                                          radio_m: reemp.criterioSug.radio_m } });
  }
  function refrescarLocalidades() {
    aplicarAsignacion();
    if (resaltado && !reemp.resumen.cargas.some((c) => c.legajo === resaltado)) resaltado = null;
    resumenReemplazos();
    dibujar(sucursalActual, false);
  }
  function tablaLocalidades() {
    const div = document.createElement("div");
    div.className = "localidades";
    const dirs = directosDe(reemp.sucursal);
    div.innerHTML = `<span class="ojal">Localidades</span>` +
      `<div class="loc-acciones"><button type="button" class="enlace" data-acc="sug">Usar sugerencias</button>` +
      `<button type="button" class="enlace" data-acc="dir">Todo a Directo</button></div>` +
      (dirs.length ? "" : `<div class="nota alerta">La sucursal no tiene Directo: lo que no se asigne queda sin reemplazo.</div>`);
    const tabla = document.createElement("table");
    tabla.className = "loc";
    tabla.innerHTML = `<tr><th>Localidad</th><th class="num">Clientes</th><th class="num">Kg 12m</th><th class="num">Visitas/sem</th><th>Sugerido</th><th>Asignar a</th></tr>`;
    for (const l of reemp.localidades) {
      const tr = document.createElement("tr");
      const sug = l.sugerido ? `${esc(l.sugerido_nombre)}<br><small>${fmtN(l.dist_m)} m</small>` : "<small>sin candidato</small>";
      tr.innerHTML = `<td>${esc(l.ciudad)}</td><td class="num">${fmtN(l.n)}</td><td class="num">${fmtKg(l.kilos)}</td>` +
        `<td class="num">${fmtV(l.visitas_sem)}</td><td>${sug}</td><td></td>`;
      const sel = document.createElement("select");
      if (dirs.length) for (const d of dirs) sel.add(new Option(`Directo: ${d.nombre}`, `DIRECTO:${d.legajo}`));
      else sel.add(new Option("Sin asignar", ""));
      for (const c of l.candidatos) sel.add(new Option(`${c.vendedor} · ${tipoCorto(c.tipo)} · ${fmtN(c.dist_m)} m`, c.legajo));
      sel.value = reemp.asignacion[l.ciudad] || sel.options[0].value;
      sel.onchange = () => {
        if (sel.value === sel.options[0].value) delete reemp.asignacion[l.ciudad]; else reemp.asignacion[l.ciudad] = sel.value;
        refrescarLocalidades();
      };
      tr.lastChild.appendChild(sel);
      tabla.appendChild(tr);
    }
    div.appendChild(tabla);
    div.querySelector('[data-acc="sug"]').onclick = () => {
      for (const l of reemp.localidades) if (l.sugerido) reemp.asignacion[l.ciudad] = l.sugerido;
      refrescarLocalidades();
    };
    div.querySelector('[data-acc="dir"]').onclick = () => { reemp.asignacion = {}; refrescarLocalidades(); };
    return div;
  }
```
Nota: elegir la primera opción (el primer Directo) borra la clave. Así "Todo a Directo" y el aviso de `puedeDescartar` cuentan solo lo asignado a otro.

En el manejador de `r-calcular`, reemplazar las dos líneas `const r = GDT_REEMPLAZOS.calcularReemplazos(...)` y `reemp = Object.assign(r, ...)` por:
```js
        const opc = Object.assign({ sucursal: suc, ausentes: lista, tope, reemplazantes: habilitados(suc) }, crit);
        if (document.getElementById("r-reparto").value === "localidad") {
          const s = GDT_CAMPANA.sugerirLocalidades(todos, opc, cfg);
          reemp = { modo: "localidad", localidades: s.localidades, asignacion: {}, criterioSug: s.criterio,
                    sucursal: suc, ausentes: new Set(lista), tope };
          aplicarAsignacion();
        } else {
          const r = GDT_REEMPLAZOS.calcularReemplazos(todos, opc, cfg);
          reemp = Object.assign(r, { sucursal: suc, ausentes: new Set(lista), tope });
        }
```

- [ ] **Paso 7: resumen.** En `resumenReemplazos`:
  - Dentro de la tarjeta, cambiar `V[c.legajo].color` por `colorDe(c.legajo)`.
  - El texto de ayuda final del bloque `total` queda condicionado: `reemp.modo === "localidad" ? "Tocá un reemplazante para resaltar sus clientes en el mapa. Cambiá la asignación en la tabla de localidades." : "Tocá un reemplazante para resaltar sus clientes en el mapa. Tocá un cliente para cambiar su reemplazo."`.
  - Inmediatamente después de `cont.innerHTML = ...` (antes del `for` de las cargas): `if (reemp.modo === "localidad") cont.appendChild(tablaLocalidades());`.
  - El botón "Excluir y recalcular" solo va en el modo por cliente: armar el HTML de `carga-pie` con `${reemp.modo === "localidad" ? "" : '<button type="button" class="enlace excluir" ...>Excluir y recalcular</button>'}` y cambiar el enganche por `const ex = d.querySelector(".excluir"); if (ex) ex.onclick = (e) => { e.stopPropagation(); excluir(c.legajo); };`.

- [ ] **Paso 8: suite completa.** `python -m pytest -q`. Esperado: todo PASA (162 + 3 + 7).

- [ ] **Paso 9: prueba en el navegador.**
  1. `python generar_mapa.py --sin-grilla` (usa BigQuery o la copia de planes).
  2. Servir: `python -m http.server 8765 --bind 127.0.0.1` en segundo plano y abrir `http://127.0.0.1:8765/mapa.html` con Playwright (`file://` está bloqueado).
  3. En Rosario: marcar un vendedor de campaña como ausente, poner Reparto = Por localidad y Calcular. Verificar:
     - Aparece la tabla con sus localidades.
     - Todo queda gris (Directo) y el resumen muestra la tarjeta del Directo.
     - "Usar sugerencias" pinta cada localidad con un solo color.
     - Cambiar un desplegable actualiza el mapa y el resumen.
     - El popup de un cliente muestra el aviso.
     - "Descargar CSV" baja una fila por cliente.
     - No hay errores en la consola (`browser_console_messages`).
  4. Con Reparto = Por cliente, el cálculo de siempre sigue funcionando igual.
  5. Sacar una captura para mostrarle al usuario.

- [ ] **Paso 10: commit**

```bash
git add static/plantilla.html
git commit -m "feat(mapa): reparto por localidad en Reemplazos con tabla, sugerencias y Directo"
```
