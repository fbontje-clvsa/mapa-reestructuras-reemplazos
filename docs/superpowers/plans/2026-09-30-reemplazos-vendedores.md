# Reemplazos de vendedores — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sumar al `mapa.html` un módulo que, marcando uno o más vendedores ausentes, proponga cliente por cliente un reemplazo de la misma sucursal (con tope opcional de clientes extra), lo muestre en el mapa y lo exporte a CSV.

**Architecture:** Toda la lógica nueva vive en `static/reemplazos.js`, una función pura que corre igual en el navegador (global `GDT_REEMPLAZOS`) y en Node (modo CLI para los tests con pytest, mismo patrón que `static/asignador.js`). Python solo se toca para embeber dos datos más por cliente (código y calle) y un conteo de clientes sin coordenadas por legajo, y para inyectar el JS nuevo en la plantilla.

**Tech Stack:** Python 3.12 + pandas (generación), JavaScript ES2020 sin dependencias (navegador y Node 24), Leaflet 1.9.4 (ya presente), pytest.

**Spec:** `docs/superpowers/specs/2026-09-30-reemplazos-vendedores-design.md`

## Global Constraints

- Candidatos: misma sucursal, cualquier tipo del mapa (MINORISTA PLAZA, MINORISTA CAMPA, ESPECIAL, HORECA), nunca un ausente.
- Votación: los `k_vecinos` más cercanos del pool, peso `1 / (dist + suavizado_m)`, orden de vecinos (distancia, legajo, zona), ranking (puntaje desc, distancia mínima asc, legajo asc); luego los no votantes por (distancia mínima asc, legajo asc).
- Orden de reparto: distancia al cliente más cercano del primer candidato asc, desempate por código de cliente asc.
- Confianza: `OK` si `dist_reemplazo_m <= umbral_revisar_m`, `REVISAR` si mayor, `SIN REEMPLAZO` sin candidato con cupo.
- Tope: entero ≥ 1 o `null` (sin tope). Cualquier otro valor es error.
- CSV: separador `;`, UTF-8 con BOM, comillas dobles si el campo tiene `;`, `"`, `\r` o `\n`; columnas exactas: `cliente;nombre;calle;ciudad;zona;legajo_titular;titular;tipo_titular;legajo_reemplazo;reemplazo;tipo_reemplazo;segundo_legajo;segundo_vendedor;dist_reemplazo_m;confianza;motivo`.
- Nombre de archivo: `reemplazos_<sucursal>_<AAAA-MM-DD>.csv`.
- Nunca usar las columnas `vendedor` / `legajo_vendedor` de `base_clientes.csv` (están cruzadas); el legajo sale siempre de `zonas_vendedores.csv` vía `zona_ventas == NOMBRE_ZONA`.
- No cambian `asignar.py`, `gdt/asignador.py`, `static/asignador.js` ni la grilla.
- Textos de la UI, motivos y comentarios en español rioplatense, como el resto del repo.
- Comandos desde la raíz del repo (`C:\Users\fbontje\Desktop\Claude\GDT`); tests con `python -m pytest`.

---

## File Structure

| Archivo | Acción | Responsabilidad |
|---|---|---|
| `gdt/datos.py` | Modificar | `calle` en `COLUMNAS_CLIENTES`; nueva `contar_sin_coordenadas(descartados, path_zonas)` |
| `static/reemplazos.js` | Crear | `calcularReemplazos`, `filasCSV`, `nombreArchivo`; modo CLI Node |
| `gdt/mapa.py` | Modificar | Clientes embebidos con código y calle (posiciones 7 y 8); `sin_coord`; `renderizar` inyecta `reemplazos.js` |
| `generar_mapa.py` | Modificar | Calcula `sin_coord` y pasa el JS nuevo |
| `static/plantilla.html` | Modificar | Marcador `__REEMPLAZOS_JS__`, sección "Reemplazos", dibujo, resumen, descarga |
| `tests/test_datos.py` | Modificar | Columnas con `calle`; test de `contar_sin_coordenadas` |
| `tests/test_reemplazos_js.py` | Crear | Tests de la regla y del CSV vía Node; humo con datos reales |
| `tests/test_mapa.py` | Modificar | Posiciones 7/8, `sin_coord`, inyección del JS, chequeo de sintaxis del script de la plantilla |
| `README.md` | Modificar | Sección "Cómo armar reemplazos" |

---

### Task 1: Datos — calle y conteo de clientes sin coordenadas

**Files:**
- Modify: `gdt/datos.py:11-12` (`COLUMNAS_CLIENTES`), `gdt/datos.py:46-64` (`cargar_clientes`), agregar función al final
- Test: `tests/test_datos.py`

**Interfaces:**
- Consumes: nada nuevo.
- Produces: `cargar_clientes(...)` devuelve un DataFrame con columnas `["cliente", "nombre", "tipo_cliente", "lat", "lon", "zona", "legajo", "vendedor", "tipo", "sucursal", "ciudad", "calle"]` (`calle` es `""` si la base no la trae). `contar_sin_coordenadas(descartados: pd.DataFrame, path_zonas) -> dict[str, int]` (legajo → cantidad).

- [ ] **Step 1: Actualizar el test existente y escribir el nuevo**

En `tests/test_datos.py`, cambiar el import de la línea 2-3 por:

```python
from gdt.datos import (limpiar_coordenadas, normalizar_rubro, cargar_rubros, cargar_zonas,
                       cargar_clientes, contar_sin_coordenadas, TIPOS_ASIGNABLES)
```

En `test_cargar_zonas_y_clientes`, reemplazar la aserción de columnas por:

```python
    assert list(clientes.columns) == ["cliente", "nombre", "tipo_cliente", "lat", "lon", "zona",
                                      "legajo", "vendedor", "tipo", "sucursal", "ciudad", "calle"]
    assert clientes.loc[clientes.cliente == "1", "calle"].item() == ""   # la base de prueba no trae calle
```

Agregar al final del archivo:

```python
def test_cargar_clientes_trae_calle(tmp_path):
    zonas = tmp_path / "zonas.csv"
    zonas.write_text(
        "ZONA,NOMBRE_ZONA,LEGAJO_VENDEDOR,NOMBRE_VENDEDOR,TIPO_VENDEDOR,LEGAJO_SUPERVISOR,NOMBRE_SUPERVISOR,CODIGO_SUCURSAL,SUCURSAL\n"
        "002110,ZONA 021-10,0000003035,JORGE ROMERO,MINORISTA PLAZA,1,SUP,0200,Rosario\n", encoding="utf-8")
    cli = tmp_path / "clientes.csv"
    cli.write_text("cliente,nombre,tipo_cliente,latitud,longitud,zona_ventas,sucursal,calle\n"
                   "1,A,TRADICIONAL,-32.95,-60.65,ZONA 021-10,Rosario,CÓRDOBA 1200\n"
                   "2,B,TRADICIONAL,-32.96,-60.66,ZONA 021-10,Rosario,\n", encoding="utf-8")
    clientes, _ = cargar_clientes(cli, zonas)
    assert clientes.set_index("cliente").calle.to_dict() == {"1": "CÓRDOBA 1200", "2": ""}


def test_contar_sin_coordenadas_por_legajo_via_zonas(tmp_path):
    zonas = tmp_path / "zonas.csv"
    zonas.write_text(
        "ZONA,NOMBRE_ZONA,LEGAJO_VENDEDOR,NOMBRE_VENDEDOR,TIPO_VENDEDOR,LEGAJO_SUPERVISOR,NOMBRE_SUPERVISOR,CODIGO_SUCURSAL,SUCURSAL\n"
        "002110,ZONA 021-10,0000003035,JORGE ROMERO,MINORISTA PLAZA,1,SUP,0200,Rosario\n"
        "002142,ZONA 021-42,0020000428,JONATAN CASALES,HORECA,1,SUP,0200,Rosario\n", encoding="utf-8")
    # legajo_vendedor trae un nombre (columnas cruzadas, como en la base real): no debe usarse.
    desc = pd.DataFrame({"zona_ventas": ["ZONA 021-10", "ZONA 021-10", "ZONA 021-42", "ZONA INEXISTENTE"],
                         "legajo_vendedor": ["JORGE ROMERO"] * 4})
    assert contar_sin_coordenadas(desc, zonas) == {"0000003035": 2, "0020000428": 1}
    assert contar_sin_coordenadas(desc.iloc[0:0], zonas) == {}
```

- [ ] **Step 2: Correr los tests y ver que fallan**

Run: `python -m pytest tests/test_datos.py -q`
Expected: FAIL con `ImportError: cannot import name 'contar_sin_coordenadas'`

- [ ] **Step 3: Implementar**

En `gdt/datos.py`, reemplazar `COLUMNAS_CLIENTES` por:

```python
COLUMNAS_CLIENTES = ["cliente", "nombre", "tipo_cliente", "lat", "lon", "zona",
                     "legajo", "vendedor", "tipo", "sucursal", "ciudad", "calle"]
```

En `cargar_clientes`, justo después del bloque `if "ciudad" not in m.columns: ...` / normalización de ciudad, agregar:

```python
    # La calle solo viaja al export de reemplazos; se conserva tal cual viene.
    m["calle"] = m["calle"].fillna("").astype(str).str.strip() if "calle" in m.columns else ""
```

Agregar al final del archivo:

```python
def contar_sin_coordenadas(descartados, path_zonas) -> dict:
    """Clientes sin coordenadas válidas por legajo. El legajo sale de zonas_vendedores vía
    zona_ventas == NOMBRE_ZONA (las columnas vendedor/legajo_vendedor de la base están cruzadas)."""
    if descartados.empty or "zona_ventas" not in descartados.columns:
        return {}
    z = cargar_zonas(path_zonas)
    m = descartados[["zona_ventas"]].merge(z[["nombre_zona", "legajo"]], left_on="zona_ventas",
                                           right_on="nombre_zona", how="inner")
    return {str(k): int(v) for k, v in m.groupby("legajo").size().items()}
```

- [ ] **Step 4: Correr toda la suite**

Run: `python -m pytest -q`
Expected: todos PASS (48 passed; la paridad JS sigue igual porque el asignador ignora `calle`)

- [ ] **Step 5: Commit**

```bash
git add gdt/datos.py tests/test_datos.py
git commit -m "feat: calle en clientes y conteo de clientes sin coordenadas por legajo"
```

---

### Task 2: Regla de reemplazo en `static/reemplazos.js`

**Files:**
- Create: `static/reemplazos.js`
- Test: `tests/test_reemplazos_js.py`

**Interfaces:**
- Consumes: `haversineM(lat1, lon1, lat2, lon2)` de `static/asignador.js` (global `GDT` en navegador, `require("./asignador.js")` en Node).
- Produces:
  - `calcularReemplazos(clientes, { sucursal, ausentes, tope }, cfg) -> { filas, resumen }`
    - `clientes`: array de `{ cliente, nombre, calle, ciudad, lat, lon, legajo, vendedor, tipo, zona, sucursal }` (todas las sucursales; la función filtra).
    - `ausentes`: array de legajos (string). `tope`: entero ≥ 1 o `null`. `cfg`: `{ k_vecinos, suavizado_m, umbral_revisar_m }`.
    - `filas[i]`: `{ cliente, nombre, calle, ciudad, zona, lat, lon, legajo_titular, titular, tipo_titular, legajo_reemplazo, reemplazo, tipo_reemplazo, segundo_legajo, segundo_vendedor, dist_reemplazo_m (entero o null), confianza, motivo }`, ordenadas por (titular, zona, nombre, cliente).
    - `resumen`: `{ cargas: [{ legajo, vendedor, tipo, n, enTope }], revisar, sinReemplazo }`, `cargas` ordenadas por (n desc, legajo asc).
    - Lanza `Error("tope inválido: ...")` si `tope` no es `null` ni entero ≥ 1.
  - Global de navegador `GDT_REEMPLAZOS`; `module.exports` en Node.
  - CLI: `node static/reemplazos.js entrada.json` con `{ clientes, opciones, cfg }` → imprime JSON `{ filas, resumen }`.

- [ ] **Step 1: Escribir los tests que fallan**

Crear `tests/test_reemplazos_js.py`:

```python
"""Regla de reemplazos (static/reemplazos.js), probada vía Node con datos sintéticos.
0.001° de latitud ≈ 111 m; 0.0001° de longitud ≈ 9 m a la latitud de Rosario."""
import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
JS = RAIZ / "static" / "reemplazos.js"
CFG = {"k_vecinos": 15, "umbral_revisar_m": 5000, "suavizado_m": 50}
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="requiere node")


def cli(cod, lat, lon, legajo, tipo="MINORISTA PLAZA", suc="Rosario", zona="Z1", nombre=None):
    return dict(cliente=cod, nombre=nombre or f"CLI {cod}", calle=f"CALLE {cod}", ciudad="ROSARIO",
                lat=lat, lon=lon, legajo=legajo, vendedor=f"V{legajo}", tipo=tipo, zona=zona, sucursal=suc)


def grupo(prefijo, legajo, lat, lon, n, **kw):
    return [cli(f"{prefijo}{i}", lat, lon + i * 0.0001, legajo, **kw) for i in range(n)]


def correr(tmp_path, clientes, ausentes, tope=None, cfg=CFG, sucursal="Rosario", check=True):
    p = tmp_path / "entrada.json"
    p.write_text(json.dumps(dict(clientes=clientes, cfg=cfg,
                                 opciones=dict(sucursal=sucursal, ausentes=ausentes, tope=tope))),
                 encoding="utf-8")
    out = subprocess.run(["node", str(JS), str(p)], capture_output=True, text=True, encoding="utf-8")
    if not check:
        return out
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_excluye_ausentes_y_otras_sucursales(tmp_path):
    clientes = (grupo("A", "A", -32.950, -60.650, 3, zona="Z2") + grupo("B", "B", -32.9501, -60.650, 3)
                + grupo("C", "C", -32.950, -60.639, 5)                    # ~1 km al este
                + grupo("D", "D", -32.950, -60.650, 5, suc="Otra"))       # pegado, pero de otra sucursal
    r = correr(tmp_path, clientes, ["A", "B"])
    filas = r["filas"]
    assert [f["legajo_titular"] for f in filas] == ["A"] * 3 + ["B"] * 3    # orden: titular, zona, nombre
    assert [f["nombre"] for f in filas[:3]] == ["CLI A0", "CLI A1", "CLI A2"]
    assert {f["legajo_reemplazo"] for f in filas} == {"C"}
    assert all(f["motivo"] == "5 de 5 clientes cercanos son de este vendedor" for f in filas)
    assert all(f["confianza"] == "OK" and 900 < f["dist_reemplazo_m"] < 1100 for f in filas)
    f = filas[0]
    assert (f["cliente"], f["calle"], f["zona"], f["titular"], f["tipo_titular"], f["reemplazo"]) == \
           ("A0", "CALLE A0", "Z2", "VA", "MINORISTA PLAZA", "VC")
    assert f["segundo_legajo"] == "" and f["segundo_vendedor"] == ""


def test_admite_candidato_de_otro_tipo(tmp_path):
    clientes = (grupo("A", "A", -32.950, -60.650, 3) + grupo("H", "H", -32.9502, -60.650, 3, tipo="HORECA")
                + grupo("P", "P", -32.950, -60.630, 3))
    filas = correr(tmp_path, clientes, ["A"])["filas"]
    assert {(f["legajo_reemplazo"], f["tipo_reemplazo"]) for f in filas} == {("H", "HORECA")}
    assert all(f["segundo_legajo"] == "P" and f["segundo_vendedor"] == "VP" for f in filas)


def _caso_tope():
    # X pegado a los clientes de A, Y a ~1,9 km. El cliente más lejano de X tiene el código más chico:
    # si el reparto fuera por código (y no por distancia) se quedaría con el cupo.
    return (grupo("X", "X", -32.950, -60.650, 5) + grupo("Y", "Y", -32.950, -60.630, 5)
            + [cli("003", -32.951, -60.650, "A"), cli("002", -32.952, -60.650, "A"),
               cli("001", -32.953, -60.650, "A")])


def test_tope_desborda_al_segundo_por_orden_de_cercania(tmp_path):
    r = correr(tmp_path, _caso_tope(), ["A"], tope=2)
    por = {f["cliente"]: f for f in r["filas"]}
    assert por["003"]["legajo_reemplazo"] == por["002"]["legajo_reemplazo"] == "X"
    assert por["003"]["segundo_legajo"] == "Y"
    assert por["001"]["legajo_reemplazo"] == "Y" and por["001"]["segundo_legajo"] == ""
    assert por["001"]["motivo"] == "VX completo (tope 2); 2º candidato; 5 de 10 clientes cercanos son de este vendedor"
    assert r["resumen"] == {
        "cargas": [dict(legajo="X", vendedor="VX", tipo="MINORISTA PLAZA", n=2, enTope=True),
                   dict(legajo="Y", vendedor="VY", tipo="MINORISTA PLAZA", n=1, enTope=False)],
        "revisar": 0, "sinReemplazo": 0}
    sin_tope = correr(tmp_path, _caso_tope(), ["A"])
    assert {f["legajo_reemplazo"] for f in sin_tope["filas"]} == {"X"}
    assert sin_tope["resumen"]["cargas"][0]["enTope"] is False


def test_extension_fuera_de_los_k_y_sin_reemplazo_por_tope(tmp_path):
    cfg = dict(CFG, k_vecinos=2)   # solo votan los 2 más cercanos: siempre de X
    clientes = (grupo("X", "X", -32.950, -60.650, 3) + grupo("Y", "Y", -32.950, -60.630, 3)
                + [cli("a1", -32.951, -60.650, "A"), cli("a2", -32.952, -60.650, "A"),
                   cli("a3", -32.953, -60.650, "A")])
    r = correr(tmp_path, clientes, ["A"], tope=1, cfg=cfg)
    por = {f["cliente"]: f for f in r["filas"]}
    assert por["a1"]["legajo_reemplazo"] == "X"
    assert por["a1"]["motivo"] == "2 de 2 clientes cercanos son de este vendedor"
    assert por["a2"]["legajo_reemplazo"] == "Y"
    assert por["a2"]["motivo"] == ("VX completo (tope 1); 2º candidato; "
                                   "sin candidato cercano con cupo; vendedor con cliente más cercano")
    a3 = por["a3"]
    assert (a3["legajo_reemplazo"], a3["reemplazo"], a3["dist_reemplazo_m"], a3["confianza"], a3["motivo"]) == \
           ("", "", None, "SIN REEMPLAZO", "todos los candidatos llegaron al tope (1)")
    assert r["resumen"]["sinReemplazo"] == 1


def test_sin_otros_vendedores_en_la_sucursal(tmp_path):
    clientes = grupo("A", "A", -32.950, -60.650, 2) + grupo("Z", "Z", -32.950, -60.650, 2, suc="Otra")
    r = correr(tmp_path, clientes, ["A"])
    assert all(f["confianza"] == "SIN REEMPLAZO" and f["motivo"] == "sin otros vendedores en la sucursal"
               for f in r["filas"])
    assert r["resumen"] == {"cargas": [], "revisar": 0, "sinReemplazo": 2}


def test_revisar_si_el_reemplazo_queda_lejos(tmp_path):
    clientes = grupo("X", "X", -32.950, -60.650, 3) + [cli("a", -33.040, -60.650, "A")]   # ~10 km al sur
    r = correr(tmp_path, clientes, ["A"])
    f = r["filas"][0]
    assert f["confianza"] == "REVISAR" and 9900 < f["dist_reemplazo_m"] < 10100
    assert r["resumen"]["revisar"] == 1


def test_determinista_ante_el_orden_de_entrada(tmp_path):
    base = _caso_tope()
    mezclado = base[:]
    random.Random(1).shuffle(mezclado)
    assert correr(tmp_path, base, ["A"], tope=2) == correr(tmp_path, mezclado, ["A"], tope=2)


@pytest.mark.parametrize("tope", [0, -3, 2.5, "10"])
def test_tope_invalido_es_error(tmp_path, tope):
    out = correr(tmp_path, _caso_tope(), ["A"], tope=tope, check=False)
    assert out.returncode != 0 and "tope inválido" in out.stderr
```

- [ ] **Step 2: Correr y ver que fallan**

Run: `python -m pytest tests/test_reemplazos_js.py -q`
Expected: FAIL (Node: `Cannot find module ...static/reemplazos.js`)

- [ ] **Step 3: Implementar `static/reemplazos.js`**

```javascript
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

  const API = { calcularReemplazos };
  if (esNode) {
    module.exports = API;
    if (require.main === module) {
      const fs = require("fs");
      const e = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
      process.stdout.write(JSON.stringify(calcularReemplazos(e.clientes, e.opciones, e.cfg)));
    }
  } else {
    root.GDT_REEMPLAZOS = API;
  }
})(typeof self !== "undefined" ? self : this);
```

- [ ] **Step 4: Correr los tests**

Run: `python -m pytest tests/test_reemplazos_js.py -q`
Expected: 11 passed (8 tests; el de tope inválido cuenta 4 por la parametrización)

- [ ] **Step 5: Commit**

```bash
git add static/reemplazos.js tests/test_reemplazos_js.py
git commit -m "feat: regla de reemplazos por cercanía con tope (static/reemplazos.js)"
```

---

### Task 3: Exportable CSV y nombre de archivo

**Files:**
- Modify: `static/reemplazos.js`
- Test: `tests/test_reemplazos_js.py`

**Interfaces:**
- Consumes: `filas` de `calcularReemplazos` (Task 2).
- Produces: `COLUMNAS_CSV` (array de 16 nombres), `filasCSV(filas) -> string` (con BOM, `\r\n`) y `nombreArchivo(sucursal, fecha: Date) -> string`, todos en `GDT_REEMPLAZOS` / `module.exports`. El CLI agrega la clave `csv` a su salida: `{ filas, resumen, csv }`.

- [ ] **Step 1: Escribir los tests que fallan**

Agregar al final de `tests/test_reemplazos_js.py`:

```python
ENCABEZADO = ("cliente;nombre;calle;ciudad;zona;legajo_titular;titular;tipo_titular;legajo_reemplazo;"
              "reemplazo;tipo_reemplazo;segundo_legajo;segundo_vendedor;dist_reemplazo_m;confianza;motivo")


def test_csv_con_bom_separador_y_escapes(tmp_path):
    clientes = (grupo("X", "X", -32.950, -60.650, 3)
                + [cli("a1", -32.951, -60.650, "A", nombre='BAR "EL; PUNTO"'),
                   cli("a2", -32.952, -60.650, "A")])
    csv = correr(tmp_path, clientes, ["A"], tope=1)["csv"]
    assert csv.startswith("\ufeff" + ENCABEZADO + "\r\n")
    lineas = csv[1:].split("\r\n")
    assert len(lineas) == 4 and lineas[-1] == ""           # encabezado + 2 filas + salto final
    assert lineas[1].startswith('a1;"BAR ""EL; PUNTO""";CALLE a1;ROSARIO;Z1;A;VA;MINORISTA PLAZA;X;VX;')
    sin = lineas[2].split(";")
    assert sin[0] == "a2" and sin[13] == "" and sin[14] == "SIN REEMPLAZO"   # distancia vacía, no "null"


def test_nombre_de_archivo():
    out = subprocess.run(["node", "-e", "const R = require('./static/reemplazos.js');"
                          "process.stdout.write(R.nombreArchivo('Casa Central', new Date(2026, 8, 30)) + '|' +"
                          " R.nombreArchivo('Córdoba', new Date(2026, 0, 5)))"],
                         cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", check=True)
    assert out.stdout == "reemplazos_Casa_Central_2026-09-30.csv|reemplazos_Córdoba_2026-01-05.csv"
```

- [ ] **Step 2: Correr y ver que fallan**

Run: `python -m pytest tests/test_reemplazos_js.py -q -k "csv or nombre"`
Expected: FAIL (`KeyError: 'csv'` y `R.nombreArchivo is not a function`)

- [ ] **Step 3: Implementar**

En `static/reemplazos.js`, antes de `const API = ...`, agregar:

```javascript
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
    return "\uFEFF" + lineas.join("\r\n") + "\r\n";
  }

  function nombreArchivo(sucursal, fecha) {
    const dos = (n) => String(n).padStart(2, "0");
    const dia = `${fecha.getFullYear()}-${dos(fecha.getMonth() + 1)}-${dos(fecha.getDate())}`;
    return `reemplazos_${String(sucursal).replace(/[^\p{L}\p{N}]+/gu, "_")}_${dia}.csv`;
  }
```

Reemplazar `const API = { calcularReemplazos };` por:

```javascript
  const API = { calcularReemplazos, filasCSV, nombreArchivo, COLUMNAS_CSV };
```

Y en el bloque CLI reemplazar la línea `process.stdout.write(...)` por:

```javascript
      const r = calcularReemplazos(e.clientes, e.opciones, e.cfg);
      process.stdout.write(JSON.stringify(Object.assign(r, { csv: filasCSV(r.filas) })));
```

- [ ] **Step 4: Correr los tests**

Run: `python -m pytest tests/test_reemplazos_js.py -q`
Expected: 13 passed

- [ ] **Step 5: Commit**

```bash
git add static/reemplazos.js tests/test_reemplazos_js.py
git commit -m "feat: exportable CSV de reemplazos y nombre de archivo"
```

---

### Task 4: Embeber código, calle y `sin_coord`; inyectar `reemplazos.js`

**Files:**
- Modify: `gdt/mapa.py:23-51` (`armar_datos`), `gdt/mapa.py:54-59` (`renderizar`)
- Modify: `generar_mapa.py:8,27,40-41`
- Modify: `static/plantilla.html` (una línea: script con marcador)
- Test: `tests/test_mapa.py`

**Interfaces:**
- Consumes: `COLUMNAS_CLIENTES` con `calle` y `contar_sin_coordenadas` (Task 1); `static/reemplazos.js` (Tasks 2-3).
- Produces:
  - `armar_datos(clientes, poligonos, grilla, config, sin_coord=None) -> dict`: cada cliente en `datos["clientes"][suc]` es `[lat, lon, legajo, zona, tipo_cliente, nombre, ciudad, cliente, calle]` (posiciones 7 y 8 nuevas); `datos["sin_coord"]` es un `dict` legajo → n (`{}` por defecto).
  - `renderizar(datos, plantilla_path, asignador_js_path, reemplazos_js_path) -> str`: reemplaza `__ASIGNADOR_JS__`, `__REEMPLAZOS_JS__` y `__DATOS__`.

- [ ] **Step 1: Actualizar el test**

En `tests/test_mapa.py`, dentro de `test_armar_y_renderizar`:

Después de `df.loc[df.index[1], "nombre"] = ...`, agregar:

```python
    df["calle"] = ""
    df.loc[df.index[0], "calle"] = "AV SIEMPRE VIVA 742"
```

Reemplazar `datos = armar_datos(df, polis, grilla, config)` por:

```python
    datos = armar_datos(df, polis, grilla, config, sin_coord={"0001": 3})
```

Después de `assert datos["clientes"]["Rosario"][0][6] == "ROSARIO"`, agregar:

```python
    assert datos["clientes"]["Rosario"][0][7] == "P0"                   # código de cliente
    assert datos["clientes"]["Rosario"][0][8] == "AV SIEMPRE VIVA 742"  # calle
    assert datos["clientes"]["Rosario"][1][8] == ""
    assert datos["sin_coord"] == {"0001": 3}
    assert armar_datos(df, polis, grilla, config)["sin_coord"] == {}
```

Reemplazar la línea de `html = renderizar(...)` y las dos aserciones siguientes por:

```python
    html = renderizar(datos, RAIZ / "static" / "plantilla.html", RAIZ / "static" / "asignador.js",
                      RAIZ / "static" / "reemplazos.js")
    assert "__DATOS__" not in html and "__ASIGNADOR_JS__" not in html and "__REEMPLAZOS_JS__" not in html
    assert "crearAsignador" in html and "calcularReemplazos" in html and "L.map" in html and "PLAZA UNO" in html
```

Reemplazar `assert html.count("</script>") == 5 ...` por:

```python
    assert html.count("</script>") == 6                          # los 6 cierres de la plantilla
```

- [ ] **Step 2: Correr y ver que falla**

Run: `python -m pytest tests/test_mapa.py -q`
Expected: FAIL (`TypeError: armar_datos() got an unexpected keyword argument 'sin_coord'`)

- [ ] **Step 3: Implementar**

En `gdt/mapa.py`, cambiar la firma y el armado de clientes:

```python
def armar_datos(clientes, poligonos, grilla, config, sin_coord=None):
```

Reemplazar el bloque del `for suc, g in clientes.groupby("sucursal"):` por:

```python
    for suc, g in clientes.groupby("sucursal"):
        # fillna en todo texto: un NaN se serializaria como el literal NaN, que no es JSON valido.
        ciudad = g.ciudad.fillna("") if "ciudad" in g.columns else [""] * len(g)
        calle = g.calle.fillna("") if "calle" in g.columns else [""] * len(g)
        # Posiciones 7 y 8 (codigo y calle) solo las usa el modulo de reemplazos; van al final
        # para no mover los indices que ya usa la plantilla.
        por_suc[suc] = [[round(float(a), 6), round(float(b), 6), l, z, t, n, ci, cod, ca]
                        for a, b, l, z, t, n, ci, cod, ca in
                        zip(g.lat, g.lon, g.legajo.fillna(""), g.zona.fillna(""), g.tipo_cliente.fillna(""),
                            g.nombre.fillna(""), ciudad, g.cliente.fillna(""), calle)]
```

Reemplazar el `return dict(...)` final de `armar_datos` por:

```python
    return dict(config=config, sucursales=sucursales, vendedores=vendedores, clientes=por_suc,
                poligonos=polis, grilla=gr, sin_coord=dict(sin_coord or {}), generado=date.today().isoformat())
```

Reemplazar `renderizar` por:

```python
def renderizar(datos, plantilla_path, asignador_js_path, reemplazos_js_path):
    plantilla = Path(plantilla_path).read_text(encoding="utf-8")
    js = Path(asignador_js_path).read_text(encoding="utf-8")
    js_reemp = Path(reemplazos_js_path).read_text(encoding="utf-8")
    # "<\/" es JSON valido y evita que un nombre con "</script>" corte el bloque de datos.
    embebido = json.dumps(datos, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return (plantilla.replace("__ASIGNADOR_JS__", js).replace("__REEMPLAZOS_JS__", js_reemp)
            .replace("__DATOS__", embebido))
```

En `static/plantilla.html`, justo debajo de `<script>__ASIGNADOR_JS__</script>`, agregar:

```html
<script>__REEMPLAZOS_JS__</script>
```

En `generar_mapa.py`:
- Import: `from gdt.datos import cargar_clientes, cargar_config, cargar_rubros, contar_sin_coordenadas`
- Después de la línea `print(descartados.groupby("sucursal")...)`, agregar:

```python
    sin_coord = contar_sin_coordenadas(descartados, a.zonas)
```

- Reemplazar la llamada a `renderizar` por:

```python
    html = renderizar(armar_datos(clientes, polis, grilla, cfg, sin_coord), RAIZ / "static" / "plantilla.html",
                      RAIZ / "static" / "asignador.js", RAIZ / "static" / "reemplazos.js")
```

- [ ] **Step 4: Correr toda la suite y generar el mapa rápido**

Run: `python -m pytest -q`
Expected: todos PASS

Run: `python generar_mapa.py --sin-grilla --salida mapa_prueba.html`
Expected: termina sin error e imprime `-> mapa_prueba.html (… MB, … s)`. Borrar `mapa_prueba.html` después (`rm mapa_prueba.html`).

- [ ] **Step 5: Commit**

```bash
git add gdt/mapa.py generar_mapa.py static/plantilla.html tests/test_mapa.py
git commit -m "feat: el mapa embebe código, calle y clientes sin coordenadas, e inyecta reemplazos.js"
```

---

### Task 5: UI de reemplazos en el mapa

**Files:**
- Modify: `static/plantilla.html` (CSS, panel, script principal)
- Test: `tests/test_mapa.py`

**Interfaces:**
- Consumes: `GDT_REEMPLAZOS.calcularReemplazos`, `GDT_REEMPLAZOS.filasCSV`, `GDT_REEMPLAZOS.nombreArchivo` (Tasks 2-3); `DATOS.clientes[suc][i][7..8]` y `DATOS.sin_coord` (Task 4).
- Produces: sección `#reemp` con `#r-buscar`, `#r-lista`, `#r-tope`, `#r-calcular`, `#r-descargar`, `#r-resumen`.

- [ ] **Step 1: Escribir el test que falla**

En `tests/test_mapa.py`, sumar a los imports del principio (junto a `import json` / `import math`):

```python
import re
import shutil
import subprocess

import pytest
```

Y agregar al final del archivo:

```python
@pytest.mark.skipif(not shutil.which("node"), reason="requiere node")
def test_script_de_la_plantilla_es_js_valido(tmp_path):
    """Chequeo de sintaxis del script principal (el último <script>) sin abrir un navegador."""
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    bloques = re.findall(r"<script>(.*?)</script>", plantilla, flags=re.S)
    (tmp_path / "principal.js").write_text(bloques[-1], encoding="utf-8")
    subprocess.run(["node", "--check", str(tmp_path / "principal.js")], check=True)


def test_plantilla_tiene_la_seccion_de_reemplazos():
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    for id_ in ["reemp", "r-buscar", "r-lista", "r-tope", "r-calcular", "r-descargar", "r-resumen"]:
        assert f'id="{id_}"' in plantilla
    assert "GDT_REEMPLAZOS.calcularReemplazos" in plantilla and "GDT_REEMPLAZOS.filasCSV" in plantilla
```

- [ ] **Step 2: Correr y ver que falla**

Run: `python -m pytest tests/test_mapa.py -q -k plantilla`
Expected: `test_plantilla_tiene_la_seccion_de_reemplazos` FAIL (`id="reemp"` no está); el de sintaxis PASS.

- [ ] **Step 3: Implementar en `static/plantilla.html`**

**3a. CSS**, antes de `</style>`:

```css
  #reemp { margin-top: 8px; border-top: 1px solid var(--borde); padding-top: 6px; }
  #reemp summary { cursor: pointer; }
  #reemp input[type=search] { width: 100%; box-sizing: border-box; padding: 4px 6px; margin: 6px 0 2px; }
  #r-lista { max-height: 160px; overflow: auto; border: 1px solid var(--borde); border-radius: 4px; padding: 2px 6px; }
  #r-lista small { color: #6b7280; margin-left: auto; }
  #reemp button { flex: 1; padding: 4px 6px; cursor: pointer; }
  #reemp button:disabled { cursor: default; }
  #r-resumen .v { display: flex; align-items: center; gap: 6px; padding: 2px 0; cursor: pointer; }
  #r-resumen .v small { margin-left: auto; color: #6b7280; }
  .invalido { outline: 2px solid #dc2626; }
```

**3b. Panel**: justo antes de `<div id="leyenda"></div>`, agregar:

```html
  <details id="reemp">
    <summary><b>Reemplazos (vacaciones / licencias)</b></summary>
    <input type="search" id="r-buscar" placeholder="Buscar vendedor o legajo">
    <div id="r-lista"></div>
    <label for="r-tope">Tope de clientes extra por reemplazo</label>
    <input type="number" id="r-tope" min="1" step="1" placeholder="sin tope">
    <div class="fila"><button id="r-calcular" disabled>Calcular</button><button id="r-descargar" disabled>Descargar CSV</button></div>
    <div id="r-resumen"></div>
  </details>
```

**3c. Datos por cliente**: en el armado de `todos`, reemplazar el `todos.push({...})` por:

```javascript
    todos.push({ lat: c[0], lon: c[1], legajo: c[2], vendedor: v.nombre, tipo: v.tipo, zona: c[3], sucursal: suc,
                 ciudad: c[6] || "", nombre: c[5] || "", cliente: c[7] || "", calle: c[8] || "" });
```

**3d. Estado**: debajo de `let sucursalActual = null;`, agregar:

```javascript
  const ausentes = new Set();   // legajos marcados como ausentes en la sección Reemplazos
  let reemp = null;             // cálculo vigente: { filas, resumen, sucursal, ausentes }
  let resaltado = null;         // legajo de reemplazo resaltado desde el resumen
```

**3e. Dibujo**: en `dibujar`, reemplazar el `for (const c of cli) { ... }` de clientes por:

```javascript
    const cubiertos = reemp ? reemp.ausentes : null;
    for (const c of cli) {
      if (ocultos.has(c[2]) || (cubiertos && cubiertos.has(c[2]))) continue;
      const v = V[c[2]];
      bounds.extend([c[0], c[1]]);
      // Con un cálculo de reemplazos vigente, la cartera propia queda atenuada para que resalten los cubiertos.
      L.circleMarker([c[0], c[1]], { renderer: lienzo, radius: 3, color: v.color, fillColor: v.color,
        fillOpacity: reemp ? 0.15 : 0.85, opacity: reemp ? 0.25 : 1, weight: 0.5 })
        .bindTooltip(`${c[5]}<br>${c[4]}<br>${v.nombre} (${v.tipo}) · ${c[3]}`)
        .addTo(capas.clientes);
    }
    if (reemp) dibujarReemplazos(bounds);
```

Y agregar, debajo de la función `dibujar`, esta función:

```javascript
  const BORDE = { OK: "#111827", REVISAR: "#d97706", "SIN REEMPLAZO": "#6b7280" };
  function dibujarReemplazos(bounds) {
    for (const f of reemp.filas) {
      if (resaltado && f.legajo_reemplazo !== resaltado) continue;
      const v = V[f.legajo_reemplazo];
      const relleno = v ? v.color : "#9ca3af";
      bounds.extend([f.lat, f.lon]);
      const dist = f.dist_reemplazo_m == null ? "" : ` · a ${f.dist_reemplazo_m} m de su cliente más cercano`;
      L.circleMarker([f.lat, f.lon], { renderer: lienzo, radius: 5, color: BORDE[f.confianza], weight: 2.5,
        fillColor: relleno, fillOpacity: 0.95 })
        .bindTooltip(`<b>${f.nombre}</b><br>${f.titular} → <b>${f.reemplazo || "sin reemplazo"}</b> ` +
          `<span class="tag ${f.confianza === "SIN REEMPLAZO" ? "SIN" : f.confianza}">${f.confianza}</span>` +
          (f.segundo_vendedor ? `<br>2º: ${f.segundo_vendedor}` : "") + `<br>${f.motivo}${dist}`)
        .addTo(capas.clientes);
    }
  }
```

**3f. Lista, invalidación, resumen, cálculo y descarga**: agregar debajo de la función `leyenda`:

```javascript
  function listaReemplazos(suc) {
    const cont = document.getElementById("r-lista");
    const filtro = document.getElementById("r-buscar").value.trim().toUpperCase();
    const cuenta = {};
    for (const c of DATOS.clientes[suc] || []) cuenta[c[2]] = (cuenta[c[2]] || 0) + 1;
    const legajos = Object.keys(cuenta).sort((a, b) => V[a].nombre.localeCompare(V[b].nombre));
    cont.innerHTML = "";
    for (const l of legajos) {
      if (filtro && !V[l].nombre.toUpperCase().includes(filtro) && !l.includes(filtro)) continue;
      const lab = document.createElement("label");
      lab.className = "fila";
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.checked = ausentes.has(l);
      cb.onchange = () => { cb.checked ? ausentes.add(l) : ausentes.delete(l); invalidar(); };
      const nota = document.createElement("small");
      nota.textContent = `${V[l].tipo.replace("MINORISTA ", "")} · ${cuenta[l]}`;
      lab.append(cb, V[l].nombre, nota);
      cont.appendChild(lab);
    }
  }

  // Cualquier cambio de sucursal, ausentes o tope borra el cálculo: nunca queda en pantalla un resultado viejo.
  function invalidar() {
    const habia = reemp !== null;
    reemp = null;
    resaltado = null;
    document.getElementById("r-descargar").disabled = true;
    document.getElementById("r-calcular").disabled = ausentes.size === 0;
    document.getElementById("r-resumen").innerHTML = "";
    if (habia) dibujar(sucursalActual, false);
  }

  function leerTope() {
    const el = document.getElementById("r-tope"), s = el.value.trim();
    el.classList.remove("invalido");
    if (el.validity.badInput) { el.classList.add("invalido"); return undefined; }
    if (s === "") return null;
    const n = Number(s);
    if (!Number.isInteger(n) || n < 1) { el.classList.add("invalido"); return undefined; }
    return n;
  }

  function resumenReemplazos() {
    const cont = document.getElementById("r-resumen");
    const { resumen } = reemp;
    cont.innerHTML = `<b>${reemp.filas.length} clientes a cubrir</b> <small>(clic para resaltar)</small>`;
    for (const c of resumen.cargas) {
      const d = document.createElement("div");
      d.className = "v";
      d.style.fontWeight = resaltado === c.legajo ? "700" : "400";
      d.innerHTML = `<span class="sw" style="background:${V[c.legajo].color}"></span>${c.vendedor}` +
        `<small>+${c.n}${c.enTope ? " (tope)" : ""}</small>`;
      d.onclick = () => { resaltado = resaltado === c.legajo ? null : c.legajo; resumenReemplazos(); dibujar(sucursalActual, false); };
      cont.appendChild(d);
    }
    const sinCoord = DATOS.sin_coord || {};
    const pie = document.createElement("div");
    pie.innerHTML = `REVISAR: <b>${resumen.revisar}</b> · SIN REEMPLAZO: <b>${resumen.sinReemplazo}</b>` +
      [...reemp.ausentes].filter((l) => sinCoord[l])
        .map((l) => `<br>${V[l].nombre}: ${sinCoord[l]} clientes sin coordenadas: reasignar a mano`).join("");
    cont.appendChild(pie);
  }

  document.getElementById("r-buscar").addEventListener("input", () => listaReemplazos(sucursalActual));
  document.getElementById("r-tope").addEventListener("input", () => { leerTope(); invalidar(); });
  document.getElementById("r-calcular").addEventListener("click", () => {
    const tope = leerTope();
    if (tope === undefined || !ausentes.size) return;
    const r = GDT_REEMPLAZOS.calcularReemplazos(todos, { sucursal: sucursalActual, ausentes: [...ausentes], tope }, cfg);
    reemp = Object.assign(r, { sucursal: sucursalActual, ausentes: new Set(ausentes) });
    resaltado = null;
    resumenReemplazos();
    document.getElementById("r-descargar").disabled = false;
    dibujar(sucursalActual, false);
  });
  document.getElementById("r-descargar").addEventListener("click", () => {
    if (!reemp) return;
    const blob = new Blob([GDT_REEMPLAZOS.filasCSV(reemp.filas)], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = GDT_REEMPLAZOS.nombreArchivo(reemp.sucursal, new Date());
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });

  function cambiarSucursal(suc) {
    ausentes.clear();
    document.getElementById("r-buscar").value = "";
    invalidar();
    dibujar(suc);
    listaReemplazos(suc);
  }
```

**3g. Cambio de sucursal y arranque**: reemplazar `sel.addEventListener("change", () => dibujar(sel.value));` por:

```javascript
  sel.addEventListener("change", () => cambiarSucursal(sel.value));
```

Y reemplazar la última línea `dibujar(sel.value);` (al final del IIFE) por:

```javascript
  cambiarSucursal(sel.value);
```

Nota: `invalidar()` usa `dibujar` y `sucursalActual`, que ya están definidas al ejecutarse (las funciones se declaran con `function` y se elevan). La sección está dentro de `#panel`, fuera de `#mapa`, así que sus clics no disparan el simulador del mapa.

- [ ] **Step 4: Correr los tests**

Run: `python -m pytest -q`
Expected: todos PASS

- [ ] **Step 5: Verificación manual en navegador**

Run: `python generar_mapa.py --sin-grilla --salida mapa_prueba.html`, abrir `mapa_prueba.html` y verificar:
1. En Rosario, abrir "Reemplazos": se ven los vendedores con casillero, y el buscador filtra por nombre y por legajo.
2. Sin ausentes marcados, **Calcular** está deshabilitado.
3. Marcar un vendedor y Calcular: sus clientes aparecen con borde grueso y el color de otros vendedores, y el resto queda atenuado. El resumen lista los reemplazos con su `+n`.
4. Con tope 10, los reemplazos que llegan a 10 dicen "(tope)" y aparecen clientes con motivo "... completo (tope 10); 2º candidato".
5. Tocar una fila del resumen muestra solo esos clientes; volver a tocarla muestra todos.
6. Poner tope `0`: el campo se marca en rojo y Calcular no hace nada.
7. Cambiar el tope, desmarcar un ausente o cambiar de sucursal borra el resultado y deshabilita **Descargar CSV**.
8. **Descargar CSV** baja `reemplazos_Rosario_<fecha>.csv`, que se abre en Excel con acentos correctos y 16 columnas.
9. El clic en el mapa (simulador de cliente nuevo) y la leyenda siguen funcionando.

Borrar `mapa_prueba.html` al terminar.

- [ ] **Step 6: Commit**

```bash
git add static/plantilla.html tests/test_mapa.py
git commit -m "feat: sección de reemplazos en el mapa (selección, tope, dibujo, resumen y descarga)"
```

---

### Task 6: Humo con datos reales y README

**Files:**
- Modify: `tests/test_reemplazos_js.py`
- Modify: `README.md` (nueva sección después de "Cómo usar el mapa")

**Interfaces:**
- Consumes: `cargar_clientes`, `cargar_config` (Python); CLI de `static/reemplazos.js`.
- Produces: documentación para el usuario.

- [ ] **Step 1: Escribir el test de humo**

Agregar al final de `tests/test_reemplazos_js.py`:

```python
@pytest.mark.skipif(not (RAIZ / "base_clientes.csv").exists(), reason="requiere los CSV reales")
def test_humo_con_datos_reales(tmp_path):
    from gdt.datos import cargar_clientes, cargar_config
    clientes, _ = cargar_clientes(RAIZ / "base_clientes.csv", RAIZ / "zonas_vendedores.csv")
    cfg = cargar_config(RAIZ / "config.json")
    ros = clientes[clientes.sucursal == "Rosario"]
    ausente = ros.legajo.value_counts().index[0]            # el vendedor con más clientes de Rosario
    cols = ["cliente", "nombre", "calle", "ciudad", "lat", "lon", "legajo", "vendedor", "tipo", "zona", "sucursal"]
    r = correr(tmp_path, clientes[cols].fillna("").to_dict(orient="records"), [ausente], tope=None, cfg=cfg)
    assert len(r["filas"]) == int((ros.legajo == ausente).sum())
    reemplazos = {f["legajo_reemplazo"] for f in r["filas"]}
    assert "" not in reemplazos and ausente not in reemplazos
    assert reemplazos <= set(ros.legajo)                    # nunca de otra sucursal
    assert r["csv"].count("\r\n") == len(r["filas"]) + 1
```

- [ ] **Step 2: Correrlo**

Run: `python -m pytest tests/test_reemplazos_js.py -q -k humo`
Expected: PASS. Si falla, **no** relajar el test: investigar con superpowers:systematic-debugging. Lo más probable es un dato real que rompa un supuesto (por ejemplo, un nombre de sucursal distinto de "Rosario").

- [ ] **Step 3: README**

En `README.md`, después de la sección `## Cómo usar el mapa` (antes de `## Cómo asignar un archivo de negocios nuevos`), agregar:

````markdown
## Cómo armar reemplazos (vacaciones o licencias)

En el panel del mapa, abrí **Reemplazos (vacaciones / licencias)**:

1. Elegí la sucursal y marcá uno o más **vendedores ausentes** (el buscador filtra por nombre o legajo).
2. Si querés, cargá un **tope de clientes extra por reemplazo** (vacío = sin tope).
3. Tocá **Calcular**. Los clientes de los ausentes se pintan con el color de su reemplazo y borde grueso (naranja si hay que revisarlos, gris si quedaron sin reemplazo); el resto del mapa queda atenuado. El resumen muestra cuántos clientes extra recibe cada reemplazo; tocar uno resalta solo esos clientes.
4. Tocá **Descargar CSV** para bajar `reemplazos_<sucursal>_<fecha>.csv` (separado por `;`, se abre directo en Excel).

Cambiar la sucursal, los ausentes o el tope borra el cálculo; hay que volver a tocar **Calcular**.

### Cómo se elige el reemplazo, en criollo

Para cada cliente del ausente se miran los 15 clientes más cercanos de **los demás vendedores de la misma sucursal** (de cualquier tipo: Plaza, Campaña, Especial u HORECA; nunca otro ausente). Cada uno suma para su vendedor con un peso de `1 / (distancia_m + 50)`, igual que en el asignador, y el que más suma queda primero. Si hay tope, se reparte empezando por los clientes más pegados a su primer candidato; cuando un reemplazo llega al tope, los siguientes pasan al 2º candidato, después al 3º, y si ninguno de los cercanos tiene cupo, al vendedor con cupo que tenga el cliente más cercano.

Columnas del CSV:

- **cliente, nombre, calle, ciudad, zona**: datos del cliente a cubrir.
- **legajo_titular, titular, tipo_titular**: el vendedor ausente.
- **legajo_reemplazo, reemplazo, tipo_reemplazo**: quién lo cubre.
- **segundo_legajo, segundo_vendedor**: el siguiente candidato, por si hay que cambiarlo a mano.
- **dist_reemplazo_m**: metros hasta el cliente más cercano del reemplazo.
- **confianza**: `OK` (el reemplazo tiene un cliente a menos de 5.000 m), `REVISAR` (más lejos) o `SIN REEMPLAZO` (todos llegaron al tope o no hay otros vendedores en la sucursal).
- **motivo**: por qué, p. ej. "9 de 15 clientes cercanos son de este vendedor" o "Pérez completo (tope 60); 2º candidato".

Los clientes del ausente **sin coordenadas válidas** no están en el mapa ni en el CSV; el resumen avisa cuántos son para reasignarlos a mano.
````

- [ ] **Step 4: Suite completa**

Run: `python -m pytest -q`
Expected: todos PASS

- [ ] **Step 5: Regenerar el mapa definitivo**

Run: `python generar_mapa.py` (4-6 min, con grilla)
Expected: `-> mapa.html (… MB, … s)`, aproximadamente 1 MB más que antes. `mapa.html` está en `.gitignore`, así que no se commitea (verificar con `git status`).

- [ ] **Step 6: Commit**

```bash
git add tests/test_reemplazos_js.py README.md
git commit -m "docs: README de reemplazos y test de humo con datos reales"
```
