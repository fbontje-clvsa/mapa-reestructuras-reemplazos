# Reemplazos v2 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que el módulo de reemplazos respete la regla por tipo de titular (minorista nunca es cubierto por HORECA; HORECA sigue la regla por ciudad), permita cambiar el reemplazo a mano desde un desplegable antes de exportar y muestre kilos de 12 meses y frecuencia de visita por cliente, en totales y en el CSV.

**Architecture:** La lógica sigue en `static/reemplazos.js` (funciones puras, Node + navegador). `calcularReemplazos` arma dos índices (`Pmin`, `Phor`) con el `prepararPool`/`rankingDe` rápido que ya existe. Suma a cada fila su lista de candidatos compatibles y lo que propuso el cálculo. Aparecen dos funciones puras nuevas, `resumir` y `aplicarCambioManual`. Python solo embebe dos datos más por cliente. La UI de `static/plantilla.html` agrega popup con `<select>`, totales en kilos y visitas, y confirmación antes de descartar cambios manuales.

**Tech Stack:** Python 3.12 + pandas, JavaScript ES2020 (navegador + Node 24), Leaflet 1.9.4, pytest.

**Spec:** `docs/superpowers/specs/2026-09-30-reemplazos-v2-design.md` (extiende `docs/superpowers/specs/2026-09-30-reemplazos-vendedores-design.md`)

## Global Constraints

- Minorista = `tipo` en {MINORISTA PLAZA, MINORISTA CAMPA, ESPECIAL}; HORECA = `tipo` HORECA. Un titular minorista solo puede tener reemplazo minorista.
- Titular HORECA: votan **todos** los HORECA no ausentes de la sucursal con clientes en la ciudad del cliente (campo `ciudad`, vacío = desconocida). Después viene el ranking minorista.
- Motivos exactos, unidos con `"; "` y en este orden:
  1. `"sin HORECA en <CIUDAD>"` / `"sin HORECA en ciudad desconocida"` / `"HORECA de <CIUDAD> sin cupo"`;
  2. `"<nombres> completo|completos (tope N); <i+1>º candidato"`;
  3. `"HORECA atiende <CIUDAD> (<n> clientes)"` / `"<v> de <k> clientes cercanos son de este vendedor"` / `"sin candidato cercano con cupo; vendedor con cliente más cercano"`.
  Sin reemplazo: `"todos los candidatos llegaron al tope (N)"` / `"sin otros vendedores compatibles en la sucursal"`. Cambio manual: `"cambio manual (propuesto: <vendedor o 'sin reemplazo'>)"`.
- `dist_reemplazo_m`: distancia al cliente más cercano del reemplazo en su pool (`Pmin` para minoristas, `Phor` completo, cualquier ciudad, para HORECA), redondeada a metro.
- Confianza: `OK` si `dist <= umbral_revisar_m`, `REVISAR` si mayor, `SIN REEMPLAZO` sin candidato.
- CSV de 18 columnas, exactas: `cliente;nombre;calle;ciudad;zona;kilos_ult12m;frec_visita;legajo_titular;titular;tipo_titular;legajo_reemplazo;reemplazo;tipo_reemplazo;segundo_legajo;segundo_vendedor;dist_reemplazo_m;confianza;motivo`.
  - `kilos_ult12m` con 1 decimal y coma decimal, sin separador de miles y crudo (sin prefijo `'` aunque sea negativo).
  - `frec_visita` entero.
  - Los códigos siguen como `="…"`.
  - BOM, `;` y `\r\n` sin cambios.
- Tope en cantidad de clientes. Un cambio manual puede superarlo.
- Se mantiene el rendimiento: nada de ordenar el pool entero por cliente (usar `prepararPool`/`rankingDe`).
- Textos en español rioplatense. Comandos desde `C:\Users\fbontje\Desktop\Claude\GDT`, rama `feat/reemplazos-v2`. Tests con `python -m pytest -q` (hoy 64 pasan).
- Commits terminan con una línea en blanco y `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- No cambian `asignar.py`, `gdt/asignador.py`, `static/asignador.js` ni la grilla.

---

## File Structure

| Archivo | Acción | Responsabilidad |
|---|---|---|
| `gdt/datos.py` | Modificar | `kilos_12m` y `frec_visita` en `COLUMNAS_CLIENTES` |
| `gdt/mapa.py` | Modificar | Posiciones 9 y 10 del cliente embebido |
| `static/reemplazos.js` | Modificar | Regla A, `candidatos`/`propuesto_*`, `resumir`, `aplicarCambioManual`, CSV de 18 columnas, CLI con `cambios` |
| `static/plantilla.html` | Modificar | `todos` con kilos/frec, tooltip y popup con `<select>`, resumen con kilos y visitas, confirmación y reversión, guardia de carrera |
| `tests/test_datos.py`, `tests/test_mapa.py`, `tests/test_reemplazos_js.py` | Modificar | Tests nuevos y actualizados |
| `README.md` | Modificar | Regla nueva, cambio manual, columnas nuevas |

---

### Task 1: Datos comerciales en Python

**Files:**
- Modify: `gdt/datos.py` (`COLUMNAS_CLIENTES`, `cargar_clientes`)
- Modify: `gdt/mapa.py` (`armar_datos`, bloque `por_suc`)
- Test: `tests/test_datos.py`, `tests/test_mapa.py`

**Interfaces:**
- Produces:
  - `cargar_clientes` devuelve además `kilos_12m` (float, NaN→0.0, negativos se conservan) y `frec_visita` (int, NaN→0).
  - `COLUMNAS_CLIENTES` termina en `"calle", "kilos_12m", "frec_visita"`.
  - Cada cliente de `armar_datos(...)["clientes"][suc]` es `[lat, lon, legajo, zona, tipo_cliente, nombre, ciudad, cliente, calle, kilos_12m (1 decimal), frec_visita (int)]`.

- [ ] **Step 1: Tests que fallan**

En `tests/test_datos.py`, en `test_cargar_zonas_y_clientes`, la aserción de columnas pasa a:

```python
    assert list(clientes.columns) == ["cliente", "nombre", "tipo_cliente", "lat", "lon", "zona",
                                      "legajo", "vendedor", "tipo", "sucursal", "ciudad", "calle",
                                      "kilos_12m", "frec_visita"]
```

Agregar al final:

```python
def test_cargar_clientes_trae_kilos_y_frecuencia(tmp_path):
    zonas = tmp_path / "zonas.csv"
    zonas.write_text(
        "ZONA,NOMBRE_ZONA,LEGAJO_VENDEDOR,NOMBRE_VENDEDOR,TIPO_VENDEDOR,LEGAJO_SUPERVISOR,NOMBRE_SUPERVISOR,CODIGO_SUCURSAL,SUCURSAL\n"
        "002110,ZONA 021-10,0000003035,JORGE ROMERO,MINORISTA PLAZA,1,SUP,0200,Rosario\n", encoding="utf-8")
    cli = tmp_path / "clientes.csv"
    cli.write_text("cliente,nombre,tipo_cliente,latitud,longitud,zona_ventas,sucursal,VENTAS_KILOS_ULT12_MESES,frec_visita\n"
                   "1,A,TRADICIONAL,-32.95,-60.65,ZONA 021-10,Rosario,1234.56,3\n"
                   "2,B,TRADICIONAL,-32.96,-60.66,ZONA 021-10,Rosario,,\n"
                   "3,C,TRADICIONAL,-32.97,-60.67,ZONA 021-10,Rosario,-12.5,x\n", encoding="utf-8")
    clientes, _ = cargar_clientes(cli, zonas)
    c = clientes.set_index("cliente")
    assert c.kilos_12m.to_dict() == {"1": 1234.56, "2": 0.0, "3": -12.5}
    assert c.frec_visita.to_dict() == {"1": 3, "2": 0, "3": 0}
```

En `tests/test_mapa.py`, en `test_armar_y_renderizar`, después de las líneas que setean `calle`:

```python
    df["kilos_12m"] = 0.0
    df.loc[df.index[0], "kilos_12m"] = 1234.56
    df["frec_visita"] = 0
    df.loc[df.index[0], "frec_visita"] = 3
```

y junto a las aserciones de las posiciones 7 y 8:

```python
    assert datos["clientes"]["Rosario"][0][9] == 1234.6     # kilos 12 meses, 1 decimal
    assert datos["clientes"]["Rosario"][0][10] == 3         # frecuencia de visita
    assert datos["clientes"]["Rosario"][1][9] == 0.0 and datos["clientes"]["Rosario"][1][10] == 0
```

- [ ] **Step 2: Correr y ver que fallan**

Run: `python -m pytest tests/test_datos.py tests/test_mapa.py -q`
Expected: FAIL (columnas faltantes / índice 9 fuera de rango)

- [ ] **Step 3: Implementar**

`gdt/datos.py`:

```python
COLUMNAS_CLIENTES = ["cliente", "nombre", "tipo_cliente", "lat", "lon", "zona",
                     "legajo", "vendedor", "tipo", "sucursal", "ciudad", "calle", "kilos_12m", "frec_visita"]
```

En `cargar_clientes`, debajo de la línea de `calle`:

```python
    # Datos comerciales que muestra el módulo de reemplazos: kilos de 12 meses (negativos = devoluciones,
    # se conservan) y frecuencia de visita.
    kilos = m["VENTAS_KILOS_ULT12_MESES"] if "VENTAS_KILOS_ULT12_MESES" in m.columns else pd.Series(0.0, index=m.index)
    m["kilos_12m"] = pd.to_numeric(kilos, errors="coerce").fillna(0.0).astype(float)
    frec = m["frec_visita"] if "frec_visita" in m.columns else pd.Series(0, index=m.index)
    m["frec_visita"] = pd.to_numeric(frec, errors="coerce").fillna(0).astype(int)
```

`gdt/mapa.py`, en el bloque `for suc, g in clientes.groupby("sucursal"):`:

```python
        kilos = g.kilos_12m.fillna(0) if "kilos_12m" in g.columns else [0.0] * len(g)
        frec = g.frec_visita.fillna(0) if "frec_visita" in g.columns else [0] * len(g)
        # Posiciones 7 a 10 (codigo, calle, kilos 12 meses, frecuencia) solo las usa el modulo de reemplazos;
        # van al final para no mover los indices que ya usa la plantilla.
        por_suc[suc] = [[round(float(a), 6), round(float(b), 6), l, z, t, n, ci, cod, ca, round(float(kg), 1), int(fr)]
                        for a, b, l, z, t, n, ci, cod, ca, kg, fr in
                        zip(g.lat, g.lon, g.legajo.fillna(""), g.zona.fillna(""), g.tipo_cliente.fillna(""),
                            g.nombre.fillna(""), ciudad, g.cliente.fillna(""), calle, kilos, frec)]
```

(Reemplaza el comentario y la comprensión actuales de ese bloque; `ciudad` y `calle` se calculan igual que hoy.)

- [ ] **Step 4: Suite completa**

Run: `python -m pytest -q`
Expected: todos PASS (66)

- [ ] **Step 5: Commit**

```bash
git add gdt/datos.py gdt/mapa.py tests/test_datos.py tests/test_mapa.py
git commit -m "feat: kilos de 12 meses y frecuencia de visita por cliente en los datos del mapa"
```

---

### Task 2: Regla por tipo de titular, candidatos y `resumir`

**Files:**
- Modify: `static/reemplazos.js` (`calcularReemplazos`; nueva `resumir`; export)
- Test: `tests/test_reemplazos_js.py`

**Interfaces:**
- Consumes: `prepararPool(pool)` y `rankingDe(c, pp, cfg)`, que existen y no se tocan. `rankingDe` devuelve `{ c, ranking, dmin, votos, k }`, y `dmin` tiene **todos** los legajos del pool. Con `cfg.k_vecinos = 0` no vota nadie y solo calcula `dmin`.
- Produces:
  - `calcularReemplazos(clientes, { sucursal, ausentes, tope }, cfg) -> { filas, resumen }`. Cada fila suma:
    - `kilos_12m`, `frec_visita` (del cliente; 0 si faltan);
    - `candidatos: [{ legajo, vendedor, tipo, dist_m }]`;
    - `propuesto_legajo`, `propuesto_vendedor`, `propuesto_tipo`, `propuesto_dist`, `propuesto_confianza`, `propuesto_motivo`, con los valores que eligió el cálculo;
    - `manual: false`.
  - `resumir(filas, tope) -> { cargas: [{ legajo, vendedor, tipo, n, kilos, visitas, enTope, superaTope }], revisar, sinReemplazo, manuales, total: { n, kilos, visitas } }`, con kilos redondeados a 1 decimal. Queda exportada en `API`.

- [ ] **Step 1: Tests (actualizar y agregar)**

En `tests/test_reemplazos_js.py`:

1. El helper `cli` suma `ciudad`, `kilos` y `frec`:

```python
def cli(cod, lat, lon, legajo, tipo="MINORISTA PLAZA", suc="Rosario", zona="Z1", nombre=None, ciudad="ROSARIO",
        kilos=0.0, frec=0):
    return dict(cliente=cod, nombre=nombre or f"CLI {cod}", calle=f"CALLE {cod}", ciudad=ciudad,
                lat=lat, lon=lon, legajo=legajo, vendedor=f"V{legajo}", tipo=tipo, zona=zona, sucursal=suc,
                kilos_12m=kilos, frec_visita=frec)
```

2. Reemplazar `test_admite_candidato_de_otro_tipo` por:

```python
def test_minorista_nunca_es_reemplazado_por_horeca(tmp_path):
    clientes = (grupo("A", "A", -32.950, -60.650, 3) + grupo("H", "H", -32.9502, -60.650, 3, tipo="HORECA")
                + grupo("P", "P", -32.950, -60.630, 3))
    filas = correr(tmp_path, clientes, ["A"])["filas"]
    assert {(f["legajo_reemplazo"], f["tipo_reemplazo"]) for f in filas} == {("P", "MINORISTA PLAZA")}
    assert all(f["segundo_legajo"] == "" for f in filas)
    assert all([c["legajo"] for c in f["candidatos"]] == ["P"] for f in filas)   # el HORECA ni aparece
```

3. En `test_tope_desborda_al_segundo_por_orden_de_cercania`, la aserción del resumen pasa a:

```python
    assert r["resumen"] == {
        "cargas": [dict(legajo="X", vendedor="VX", tipo="MINORISTA PLAZA", n=2, kilos=0, visitas=0,
                        enTope=True, superaTope=False),
                   dict(legajo="Y", vendedor="VY", tipo="MINORISTA PLAZA", n=1, kilos=0, visitas=0,
                        enTope=False, superaTope=False)],
        "revisar": 0, "sinReemplazo": 0, "manuales": 0, "total": dict(n=3, kilos=0, visitas=0)}
```

4. En `test_extension_fuera_de_los_k_y_sin_reemplazo_por_tope`, sin cambios de aserciones.

5. En `test_sin_otros_vendedores_en_la_sucursal`:

```python
    assert all(f["confianza"] == "SIN REEMPLAZO" and f["motivo"] == "sin otros vendedores compatibles en la sucursal"
               for f in r["filas"])
    assert r["resumen"] == {"cargas": [], "revisar": 0, "sinReemplazo": 2, "manuales": 0,
                            "total": dict(n=2, kilos=0, visitas=0)}
```

6. Tests nuevos (después de `test_revisar_si_el_reemplazo_queda_lejos`):

```python
def _caso_horeca():
    # Titular HORECA "HA" con 2 bares en ROSARIO. Otro HORECA "HB" en ROSARIO a ~1,9 km; un Plaza "P" pegado.
    # "HB" además tiene un cliente en FUNES, más cerca de los bares de HA que sus clientes de ROSARIO.
    return ([cli("ha1", -32.9500, -60.6500, "HA", tipo="HORECA"), cli("ha2", -32.9510, -60.6500, "HA", tipo="HORECA")]
            + grupo("HB", "HB", -32.950, -60.630, 3, tipo="HORECA")
            + [cli("hbf", -32.9505, -60.6450, "HB", tipo="HORECA", ciudad="FUNES")]
            + grupo("P", "P", -32.9502, -60.6501, 3))


def test_horeca_va_al_horeca_de_su_ciudad(tmp_path):
    por = {f["cliente"]: f for f in correr(tmp_path, _caso_horeca(), ["HA"])["filas"]}
    f = por["ha1"]
    assert (f["legajo_reemplazo"], f["tipo_reemplazo"]) == ("HB", "HORECA")
    assert f["motivo"] == "HORECA atiende ROSARIO (3 clientes)"          # el de FUNES no cuenta
    assert 440 < f["dist_reemplazo_m"] < 500                             # su cliente más cercano es el de FUNES (~467 m)
    assert f["segundo_legajo"] == "P"
    assert [c["legajo"] for c in f["candidatos"]] == ["HB", "P"]


def test_horeca_sin_otro_horeca_en_su_ciudad_va_al_minorista(tmp_path):
    clientes = [dict(c, ciudad="ARIAS") if c["legajo"] == "HA" else c for c in _caso_horeca()]
    f = correr(tmp_path, clientes, ["HA"])["filas"][0]
    assert f["legajo_reemplazo"] == "P"
    assert f["motivo"] == "sin HORECA en ARIAS; 3 de 3 clientes cercanos son de este vendedor"
    assert [c["legajo"] for c in f["candidatos"]] == ["P"]


def test_horeca_con_ciudad_vacia(tmp_path):
    clientes = [dict(c, ciudad="") if c["legajo"] == "HA" else c for c in _caso_horeca()]
    f = correr(tmp_path, clientes, ["HA"])["filas"][0]
    assert f["legajo_reemplazo"] == "P" and f["motivo"].startswith("sin HORECA en ciudad desconocida; ")


def test_horeca_de_la_ciudad_lleno_pasa_al_minorista(tmp_path):
    por = {f["cliente"]: f for f in correr(tmp_path, _caso_horeca(), ["HA"], tope=1)["filas"]}
    llenos = [f for f in por.values() if f["legajo_reemplazo"] == "P"]
    assert len(llenos) == 1
    assert llenos[0]["motivo"] == ("HORECA de ROSARIO sin cupo; VHB completo (tope 1); 2º candidato; "
                                   "3 de 3 clientes cercanos son de este vendedor")


def test_filas_traen_kilos_frecuencia_y_totales(tmp_path):
    clientes = (grupo("X", "X", -32.950, -60.650, 3)
                + [cli("a1", -32.951, -60.650, "A", kilos=1000.25, frec=2),
                   cli("a2", -32.952, -60.650, "A", kilos=-12.5, frec=3)])
    r = correr(tmp_path, clientes, ["A"])
    por = {f["cliente"]: f for f in r["filas"]}
    assert (por["a1"]["kilos_12m"], por["a1"]["frec_visita"]) == (1000.25, 2)
    assert por["a1"]["propuesto_legajo"] == "X" and por["a1"]["manual"] is False
    assert r["resumen"]["cargas"][0]["kilos"] == 987.8 and r["resumen"]["cargas"][0]["visitas"] == 5
    assert r["resumen"]["total"] == dict(n=2, kilos=987.8, visitas=5)
```

- [ ] **Step 2: Correr y ver que fallan**

Run: `python -m pytest tests/test_reemplazos_js.py -q`
Expected: FAIL en los tests nuevos y actualizados

- [ ] **Step 3: Implementar en `static/reemplazos.js`**

Debajo de `const CELDA_GRADOS = 0.05;` agregar:

```javascript
  const TIPOS_MIN = new Set(["MINORISTA PLAZA", "MINORISTA CAMPA", "ESPECIAL"]);
  const TIPO_HORECA = "HORECA";
  const redondeo1 = (x) => Math.round(x * 10) / 10;
```

Agregar `resumir` antes de `calcularReemplazos`:

```javascript
  // Resumen del resultado vigente (lo usan el cálculo y los cambios manuales).
  function resumir(filas, tope) {
    const t = tope == null ? null : tope;
    const cargas = new Map();
    for (const f of filas) {
      if (!f.legajo_reemplazo) continue;
      if (!cargas.has(f.legajo_reemplazo)) {
        cargas.set(f.legajo_reemplazo, { legajo: f.legajo_reemplazo, vendedor: f.reemplazo, tipo: f.tipo_reemplazo,
                                         n: 0, kilos: 0, visitas: 0 });
      }
      const g = cargas.get(f.legajo_reemplazo);
      g.n++; g.kilos += f.kilos_12m || 0; g.visitas += f.frec_visita || 0;
    }
    const lista = [...cargas.values()]
      .map((g) => Object.assign(g, { kilos: redondeo1(g.kilos), enTope: t !== null && g.n >= t, superaTope: t !== null && g.n > t }))
      .sort((a, b) => (b.n - a.n) || cmpStr(a.legajo, b.legajo));
    return {
      cargas: lista,
      revisar: filas.filter((f) => f.confianza === "REVISAR").length,
      sinReemplazo: filas.filter((f) => f.confianza === "SIN REEMPLAZO").length,
      manuales: filas.filter((f) => f.manual).length,
      total: { n: filas.length, kilos: redondeo1(filas.reduce((s, f) => s + (f.kilos_12m || 0), 0)),
               visitas: filas.reduce((s, f) => s + (f.frec_visita || 0), 0) },
    };
  }
```

Reemplazar el cuerpo de `calcularReemplazos` desde `const pool = ...` hasta el `return` por:

```javascript
    const pool = deSuc.filter((c) => !aus.has(c.legajo));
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
    // Primero los casos más claros: los más pegados a su primer candidato.
    const primera = (x) => (x.ranking.length ? x.dmin.get(x.ranking[0]) : Infinity);
    casos.sort((x, y) => {
      const dx = primera(x), dy = primera(y);
      return (dx === dy ? 0 : dx < dy ? -1 : 1) || cmpStr(x.c.cliente, y.c.cliente);
    });

    const carga = new Map();
    const lleno = (l) => tope !== null && (carga.get(l) || 0) >= tope;
    const filas = casos.map((caso) => {
      const { c, ranking, dmin, votos, k } = caso;
      const fila = {
        cliente: c.cliente, nombre: c.nombre, calle: c.calle, ciudad: c.ciudad, zona: c.zona, lat: c.lat, lon: c.lon,
        kilos_12m: c.kilos_12m || 0, frec_visita: c.frec_visita || 0,
        legajo_titular: c.legajo, titular: c.vendedor, tipo_titular: c.tipo, candidatos: caso.candidatos,
      };
      const i = ranking.findIndex((l) => !lleno(l));
      if (i < 0) {
        Object.assign(fila, {
          legajo_reemplazo: "", reemplazo: "", tipo_reemplazo: "", segundo_legajo: "", segundo_vendedor: "",
          dist_reemplazo_m: null, confianza: "SIN REEMPLAZO",
          motivo: ranking.length ? `todos los candidatos llegaron al tope (${tope})` : "sin otros vendedores compatibles en la sucursal",
        });
      } else {
        const leg = ranking[i];
        carga.set(leg, (carga.get(leg) || 0) + 1);
        const esHor = caso.horeca.includes(leg);
        const notas = [];
        if (caso.esTitularHoreca && !esHor) {
          notas.push(caso.horeca.length ? `HORECA de ${caso.ciudad} sin cupo` : `sin HORECA en ${caso.ciudad || "ciudad desconocida"}`);
        }
        if (i > 0) {
          const nombres = ranking.slice(0, i).map((l) => info.get(l).vendedor).join(", ");
          notas.push(`${nombres} ${i > 1 ? "completos" : "completo"} (tope ${tope}); ${i + 1}º candidato`);
        }
        if (esHor) notas.push(`HORECA atiende ${caso.ciudad} (${caso.cuentaHor.get(leg)} clientes)`);
        else notas.push(votos.has(leg) ? `${votos.get(leg)} de ${k} clientes cercanos son de este vendedor`
                                       : "sin candidato cercano con cupo; vendedor con cliente más cercano");
        const seg = ranking[i + 1] || "";
        const d = dmin.get(leg);
        Object.assign(fila, {
          legajo_reemplazo: leg, reemplazo: info.get(leg).vendedor, tipo_reemplazo: info.get(leg).tipo,
          segundo_legajo: seg, segundo_vendedor: seg ? info.get(seg).vendedor : "",
          dist_reemplazo_m: Math.round(d), confianza: d > cfg.umbral_revisar_m ? "REVISAR" : "OK",
          motivo: notas.join("; "),
        });
      }
      // Lo que propuso el cálculo: un cambio manual se compara contra esto y puede volver a esto.
      return Object.assign(fila, {
        propuesto_legajo: fila.legajo_reemplazo, propuesto_vendedor: fila.reemplazo, propuesto_tipo: fila.tipo_reemplazo,
        propuesto_dist: fila.dist_reemplazo_m, propuesto_confianza: fila.confianza, propuesto_motivo: fila.motivo,
        manual: false,
      });
    });
    filas.sort((a, b) => cmpStr(a.titular, b.titular) || cmpStr(a.zona, b.zona) || cmpStr(a.nombre, b.nombre)
      || cmpStr(a.cliente, b.cliente));
    return { filas, resumen: resumir(filas, tope) };
```

Actualizar el comentario de cabecera del archivo: "propone un vendedor compatible de la misma sucursal (minorista por minorista; HORECA por HORECA de su ciudad o, si no hay, minorista)".

En `const API = {...}`, sumar `resumir`.

Nota de verificación: con `rankingDe(c, ppHor, {k_vecinos: 0})`, `k = 0`, así que no vota nadie y solo se llena `dmin`. Ya pasa hoy por el camino `if (k === 0 || a > aTope) continue;`.

- [ ] **Step 4: Correr**

Run: `python -m pytest tests/test_reemplazos_js.py -q`
Expected: todos PASS, salvo los tests de CSV que dependen de la Task 3 (hoy esperan 16 columnas y siguen pasando porque el CSV no cambió todavía). El determinismo tiene que seguir pasando.

Si `test_horeca_va_al_horeca_de_su_ciudad` falla por la distancia esperada, calcular la distancia real entre `ha1` y `hbf` con `haversineM` y ajustar **solo** el rango del test al valor real ±5 %. Anotarlo en el informe.

- [ ] **Step 5: Suite completa y commit**

Run: `python -m pytest -q` → todos PASS.

```bash
git add static/reemplazos.js tests/test_reemplazos_js.py
git commit -m "feat: reemplazos respetan el tipo del titular (minorista por minorista, HORECA por ciudad) y traen candidatos"
```

---

### Task 3: `aplicarCambioManual`, CSV de 18 columnas y CLI con cambios

**Files:**
- Modify: `static/reemplazos.js`
- Test: `tests/test_reemplazos_js.py`

**Interfaces:**
- Consumes: filas con `candidatos` y `propuesto_*`, y `resumir` (Task 2).
- Produces:
  - `aplicarCambioManual(resultado, cliente, legajo, cfg, tope) -> resultado`: muta la fila y `resultado.resumen`. Lanza `Error("cliente no encontrado: …")` o `Error("vendedor no compatible para <cliente>: <legajo>")`.
  - `COLUMNAS_CSV` con 18 columnas.
  - CLI: la entrada puede traer `cambios: [{ cliente, legajo }]`, que se aplican en orden después de calcular. La salida sigue siendo `{ filas, resumen, csv }`.

- [ ] **Step 1: Tests**

En `correr`, agregar el parámetro `cambios=None` y pasarlo en el JSON: `dict(clientes=..., cfg=..., opciones=..., cambios=cambios or [])`.

Reemplazar `ENCABEZADO` y `test_csv_con_bom_separador_y_escapes` por:

```python
ENCABEZADO = ("cliente;nombre;calle;ciudad;zona;kilos_ult12m;frec_visita;legajo_titular;titular;tipo_titular;"
              "legajo_reemplazo;reemplazo;tipo_reemplazo;segundo_legajo;segundo_vendedor;dist_reemplazo_m;confianza;motivo")


def test_csv_con_bom_separador_y_escapes(tmp_path):
    clientes = (grupo("X", "X", -32.950, -60.650, 3)
                + [cli("a1", -32.951, -60.650, "A", nombre='BAR "EL; PUNTO"', kilos=1234.56, frec=3),
                   cli("a2", -32.952, -60.650, "A", kilos=-12.5),
                   cli("a3", -32.953, -60.650, "A", zona="Z2", nombre="=SUMA(1;2)")])
    csv = correr(tmp_path, clientes, ["A"], tope=1)["csv"]
    assert csv.startswith("\ufeff" + ENCABEZADO + "\r\n")
    lineas = csv[1:].split("\r\n")
    assert len(lineas) == 5 and lineas[-1] == ""           # encabezado + 3 filas + salto final
    # Códigos como ="..." (Excel no les borra los ceros) y kilos con coma decimal.
    assert lineas[1].startswith('="a1";"BAR ""EL; PUNTO""";CALLE a1;ROSARIO;="Z1";1234,6;3;="A";VA;MINORISTA PLAZA;="X";VX;')
    sin = lineas[2].split(";")
    assert sin[0] == '="a2"' and sin[5] == "-12,5"         # kilos negativos crudos, sin ' adelante
    assert sin[15] == "" and sin[16] == "SIN REEMPLAZO"    # distancia vacía, no "null"
    assert sin[10] == "" and sin[13] == ""                 # sin reemplazo: legajo vacío, no =""
    assert lineas[3].startswith('="a3";"\'=SUMA(1;2)";CALLE a3;')
```

Agregar:

```python
def test_cambio_manual_y_vuelta_al_propuesto(tmp_path):
    base = _caso_tope()                                     # X pegado, Y a ~1,9 km; A con 3 clientes
    r = correr(tmp_path, base, ["A"], tope=2, cambios=[{"cliente": "003", "legajo": "Y"}])
    por = {f["cliente"]: f for f in r["filas"]}
    f = por["003"]
    assert (f["legajo_reemplazo"], f["reemplazo"], f["manual"]) == ("Y", "VY", True)
    assert f["motivo"] == "cambio manual (propuesto: VX)" and f["confianza"] == "OK"
    assert f["dist_reemplazo_m"] == next(c["dist_m"] for c in f["candidatos"] if c["legajo"] == "Y")
    assert f["segundo_legajo"] == "Y"                        # el 2º no cambia
    assert r["resumen"]["manuales"] == 1
    assert {c["legajo"]: c["n"] for c in r["resumen"]["cargas"]} == {"X": 1, "Y": 2}
    vuelta = correr(tmp_path, base, ["A"], tope=2,
                    cambios=[{"cliente": "003", "legajo": "Y"}, {"cliente": "003", "legajo": "X"}])
    assert vuelta == correr(tmp_path, base, ["A"], tope=2)    # volver al propuesto restaura todo


def test_cambio_manual_puede_superar_el_tope(tmp_path):
    r = correr(tmp_path, _caso_tope(), ["A"], tope=2, cambios=[{"cliente": "001", "legajo": "X"}])
    x = next(c for c in r["resumen"]["cargas"] if c["legajo"] == "X")
    assert (x["n"], x["enTope"], x["superaTope"]) == (3, True, True)


def test_cambio_manual_a_sin_reemplazo_y_errores(tmp_path):
    cfg = dict(CFG, k_vecinos=2)
    clientes = (grupo("X", "X", -32.950, -60.650, 3) + grupo("Y", "Y", -32.950, -60.630, 3)
                + [cli("a1", -32.951, -60.650, "A"), cli("a2", -32.952, -60.650, "A"), cli("a3", -32.953, -60.650, "A")])
    r = correr(tmp_path, clientes, ["A"], tope=1, cfg=cfg, cambios=[{"cliente": "a3", "legajo": "Y"}])
    a3 = next(f for f in r["filas"] if f["cliente"] == "a3")
    assert a3["motivo"] == "cambio manual (propuesto: sin reemplazo)" and a3["confianza"] == "OK"
    assert r["resumen"]["sinReemplazo"] == 0
    for cambio, msj in [({"cliente": "a1", "legajo": "ZZ"}, "vendedor no compatible"),
                        ({"cliente": "nadie", "legajo": "X"}, "cliente no encontrado")]:
        out = correr(tmp_path, clientes, ["A"], tope=1, cfg=cfg, cambios=[cambio], check=False)
        assert out.returncode != 0 and msj in out.stderr
```

- [ ] **Step 2: Correr y ver que fallan**

Run: `python -m pytest tests/test_reemplazos_js.py -q -k "csv or cambio"`
Expected: FAIL

- [ ] **Step 3: Implementar**

Agregar `aplicarCambioManual` después de `calcularReemplazos`:

```javascript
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
    resultado.resumen = resumir(resultado.filas, tope);
    return resultado;
  }
```

CSV:
- `COLUMNAS_CSV` pasa a las 18 columnas del spec. `kilos_ult12m` se toma de `f.kilos_12m` y `frec_visita` de `f.frec_visita`.
- En `filasCSV`, esas dos columnas se escriben crudas con estos helpers:

```javascript
  // Números para Excel en español: coma decimal, sin separador de miles; crudos (sin el ' antifórmula).
  const kilosCSV = (v) => redondeo1(Number(v) || 0).toFixed(1).replace(".", ",");
  const enteroCSV = (v) => String(Math.round(Number(v) || 0));
```

  Armar cada celda así: si la columna es `kilos_ult12m`, `kilosCSV(f.kilos_12m)`; si es `frec_visita`, `enteroCSV(f.frec_visita)`; si está en `CODIGOS`, `celdaCodigo(f[col])`; si no, `celda(f[col])`. Adaptar la función existente para que el mapeo columna → campo quede explícito, sin duplicar lógica.

- `API` suma `aplicarCambioManual`.
- CLI: después de calcular, `for (const cb of e.cambios || []) aplicarCambioManual(r, cb.cliente, cb.legajo, e.cfg, e.opciones.tope);`, antes de armar el `csv`.

- [ ] **Step 4: Correr y commit**

Run: `python -m pytest -q` → todos PASS.

```bash
git add static/reemplazos.js tests/test_reemplazos_js.py
git commit -m "feat: cambio manual del reemplazo y CSV con kilos de 12 meses y frecuencia de visita"
```

---

### Task 4: UI — popup con desplegable, kilos, totales y confirmación

**Files:**
- Modify: `static/plantilla.html` (script principal)
- Test: `tests/test_mapa.py`

**Interfaces:**
- Consumes: `GDT_REEMPLAZOS.calcularReemplazos`, `aplicarCambioManual`, `filasCSV`, `nombreArchivo`. Filas con `kilos_12m`, `frec_visita`, `candidatos`, `propuesto_legajo`, `manual`. Resumen con `cargas[].kilos/visitas/enTope/superaTope`, `manuales` y `total`. Cliente embebido con posiciones 9 y 10.

- [ ] **Step 1: Test**

En `test_plantilla_tiene_la_seccion_de_reemplazos`, agregar:

```python
    assert "GDT_REEMPLAZOS.aplicarCambioManual" in plantilla and "bubblingMouseEvents: false" in plantilla
    assert "cambios manuales" in plantilla and "kg/12m" in plantilla
```

Run: `python -m pytest tests/test_mapa.py -q` → FAIL.

- [ ] **Step 2: Implementar**

**2a.** En el armado de `todos`, sumar `kilos_12m: c[9] || 0, frec_visita: c[10] || 0`.

**2b.** Estado, debajo de `let resaltado = null;`:

```javascript
  let reabrir = null;           // cliente cuyo popup se reabre después de redibujar (cambio manual)
  let generacion = 0;           // sube con cada invalidación: un cálculo en vuelo de antes se descarta
  const fmtKg = (x) => Math.round(x).toLocaleString("es-AR");
```

**2c.** Reemplazar `dibujarReemplazos` por:

```javascript
  const BORDE = { OK: "#111827", REVISAR: "#d97706", "SIN REEMPLAZO": "#6b7280" };
  function detalleFila(f) {
    const dist = f.dist_reemplazo_m == null ? "" : ` · a ${f.dist_reemplazo_m} m de su cliente más cercano`;
    return `<b>${f.nombre}</b><br>${f.titular} → <b>${f.reemplazo || "sin reemplazo"}</b> ` +
      `<span class="tag ${f.confianza === "SIN REEMPLAZO" ? "SIN" : f.confianza}">${f.confianza}</span>` +
      `<br>${fmtKg(f.kilos_12m)} kg/12m · frec. visita ${f.frec_visita}` +
      (f.segundo_vendedor ? `<br>2º: ${f.segundo_vendedor}` : "") + `<br>${f.motivo}${dist}`;
  }
  function popupFila(f) {
    const div = document.createElement("div");
    div.className = "popup";
    div.innerHTML = detalleFila(f) + '<label style="display:block;margin-top:6px;font-weight:600">Reemplazo</label>';
    const sel = document.createElement("select");
    sel.style.width = "100%";
    if (!f.propuesto_legajo) sel.add(new Option("— sin reemplazo —", ""));
    for (const c of f.candidatos) sel.add(new Option(`${c.vendedor} · ${c.tipo.replace("MINORISTA ", "")} · ${c.dist_m} m`, c.legajo));
    sel.value = f.legajo_reemplazo;
    sel.onchange = () => cambiarManual(f.cliente, sel.value);
    div.appendChild(sel);
    return div;
  }
  function dibujarReemplazos(bounds) {
    for (const f of reemp.filas) {
      if (resaltado && f.legajo_reemplazo !== resaltado) continue;
      const v = V[f.legajo_reemplazo];
      bounds.extend([f.lat, f.lon]);
      // bubblingMouseEvents: false -> el clic abre el popup y no dispara el simulador de cliente nuevo.
      const m = L.circleMarker([f.lat, f.lon], { renderer: lienzo, radius: 5, color: BORDE[f.confianza], weight: f.manual ? 3.5 : 2.5,
        fillColor: v ? v.color : "#9ca3af", fillOpacity: 0.95, bubblingMouseEvents: false })
        .bindTooltip(() => detalleFila(f))
        .bindPopup(() => popupFila(f), { maxWidth: 360 })
        .addTo(capas.clientes);
      if (reabrir === f.cliente) { m.openPopup(); reabrir = null; }
    }
  }
  function cambiarManual(cliente, legajo) {
    GDT_REEMPLAZOS.aplicarCambioManual(reemp, cliente, legajo, cfg, reemp.tope);
    reabrir = cliente;
    resumenReemplazos();
    dibujar(sucursalActual, false);
  }
```

**2d.** En `resumenReemplazos`, reemplazar el `cont.innerHTML = ...` inicial y el `d.innerHTML` de cada carga por:

```javascript
    const t = resumen.total;
    cont.innerHTML = `<b>Cartera a cubrir: ${t.n} clientes · ${fmtKg(t.kilos)} kg/12m · ${t.visitas} visitas</b> ` +
      "<small>(clic para resaltar; clic en un cliente para cambiar su reemplazo)</small>";
```

```javascript
      const tope = c.superaTope ? ` (supera tope ${reemp.tope})` : c.enTope ? " (tope)" : "";
      d.innerHTML = `<span class="sw" style="background:${V[c.legajo].color}"></span>${c.vendedor}` +
        `<small>+${c.n} · +${fmtKg(c.kilos)} kg · +${c.visitas} visitas${tope}</small>`;
```

y en el `pie.innerHTML`, después del texto de SIN REEMPLAZO, agregar
`+ (resumen.manuales ? ` · Cambios manuales: <b>${resumen.manuales}</b>` : "")`.

**2e.** Confirmación antes de descartar cambios manuales, con reversión del control:

```javascript
  // Con cambios manuales vigentes, descartar el cálculo pide confirmación (false = el usuario se arrepintió).
  function puedeDescartar() {
    const n = reemp ? reemp.resumen.manuales : 0;
    return !n || confirm(`Hay ${n} cambios manuales. Si seguís se descartan. ¿Continuar?`);
  }
```

- Casillero de ausente (en `listaReemplazos`): `cb.onchange = () => { if (!puedeDescartar()) { cb.checked = !cb.checked; return; } cb.checked ? ausentes.add(l) : ausentes.delete(l); invalidar(); };`
- Tope: declarar `let topePrevio = "";` con el resto del estado y cambiar el listener por:
  `document.getElementById("r-tope").addEventListener("input", (e) => { if (!puedeDescartar()) { e.target.value = topePrevio; return; } topePrevio = e.target.value; leerTope(); invalidar(); });`
- Sucursal: `sel.addEventListener("change", () => { if (!puedeDescartar()) { sel.value = sucursalActual; return; } cambiarSucursal(sel.value); });`

**2f.** Guardia de carrera. En `invalidar()`, primera línea: `generacion++;`. En el click de Calcular, capturar `const gen = generacion;` antes del `setTimeout`. Dentro del `try`, primera línea: `if (gen !== generacion) return;` (el `finally` restaura el botón igual). Al armar `reemp`, sumar `tope`: `reemp = Object.assign(r, { sucursal: suc, ausentes: new Set(lista), tope });`.

- [ ] **Step 3: Tests y humo de generación**

Run: `python -m pytest -q` → todos PASS (incluye el `node --check` del script).
Run: `python generar_mapa.py --sin-grilla --salida <scratchpad>/mapa_v2.html` → sin error. Borrar la salida.

- [ ] **Step 4: Commit**

```bash
git add static/plantilla.html tests/test_mapa.py
git commit -m "feat: cambio manual del reemplazo desde el mapa, kilos y visitas en tooltip y resumen"
```

---

### Task 5: Humo con datos reales y README

**Files:**
- Modify: `tests/test_reemplazos_js.py` (`test_humo_con_datos_reales`)
- Modify: `README.md` (sección "Cómo armar reemplazos")

- [ ] **Step 1: Humo**

En `test_humo_con_datos_reales`, `cols` suma `"kilos_12m", "frec_visita"`, y el test elige dos ausentes: el minorista con más clientes de Rosario y el HORECA con más clientes de Rosario.

```python
    ros = clientes[clientes.sucursal == "Rosario"]
    minor = ros[ros.tipo != "HORECA"].legajo.value_counts().index[0]
    horeca = ros[ros.tipo == "HORECA"].legajo.value_counts().index[0]
    cols = ["cliente", "nombre", "calle", "ciudad", "lat", "lon", "legajo", "vendedor", "tipo", "zona", "sucursal",
            "kilos_12m", "frec_visita"]
    r = correr(tmp_path, clientes[cols].fillna("").to_dict(orient="records"), [minor, horeca], tope=None, cfg=cfg)
    assert len(r["filas"]) == int(ros.legajo.isin([minor, horeca]).sum())
    reemplazos = {f["legajo_reemplazo"] for f in r["filas"]}
    assert "" not in reemplazos and not reemplazos & {minor, horeca}
    assert reemplazos <= set(ros.legajo)
    horeca_ciudad = {(l, ci) for l, ci in zip(ros[ros.tipo == "HORECA"].legajo, ros[ros.tipo == "HORECA"].ciudad)}
    for f in r["filas"]:
        if f["tipo_titular"] != "HORECA":
            assert f["tipo_reemplazo"] != "HORECA"
        elif f["tipo_reemplazo"] == "HORECA":
            assert (f["legajo_reemplazo"], f["ciudad"]) in horeca_ciudad
    assert r["resumen"]["total"]["n"] == len(r["filas"])
    assert r["csv"].count("\r\n") == len(r["filas"]) + 1
```

Run: `python -m pytest tests/test_reemplazos_js.py -q -k humo` → PASS. Si falla, **no** relajar el test: investigar e informar.

- [ ] **Step 2: README**

En la sección "Cómo armar reemplazos":
- Reemplazar el párrafo "Cómo se elige el reemplazo, en criollo" por la regla nueva: minorista por minorista; HORECA por HORECA de su ciudad o, si no hay o están llenos, minorista más cercano. Incluir ejemplos de motivo.
- Agregar un párrafo "Cambiar un reemplazo a mano": clic en el cliente → desplegable con los vendedores compatibles ordenados por cercanía; el motivo pasa a "cambio manual (propuesto: …)"; puede superar el tope; volver a calcular pide confirmación y descarta los cambios.
- En el paso 3, mencionar que el tooltip muestra kilos de 12 meses y frecuencia de visita, y que el resumen muestra clientes, kilos y visitas por reemplazante más la cartera total.
- En la lista de columnas del CSV, agregar `kilos_ult12m` (con coma decimal) y `frec_visita`, después de `zona`.
- En "Los clientes... sin coordenadas", sin cambios.

- [ ] **Step 3: Suite y commit**

Run: `python -m pytest -q` → todos PASS.

```bash
git add tests/test_reemplazos_js.py README.md
git commit -m "docs: README de reemplazos v2 y humo con titular minorista y HORECA reales"
```

---

### Verificación final del controlador (no es tarea de subagente)

- **Navegador real.** Edge headless controlado por DevTools (Node 24 con `WebSocket` global) sobre un mapa `--sin-grilla` en el scratchpad:
  1. elegir Rosario, marcar un minorista y un HORECA ausentes y Calcular;
  2. verificar que el resumen tenga "Cartera a cubrir";
  3. abrir el popup de un cliente, elegir otro candidato en el `<select>` y verificar que su motivo diga "cambio manual";
  4. obtener el CSV con `GDT_REEMPLAZOS.filasCSV(reemp.filas)`, a través de un hook de evaluación, y verificar 18 columnas;
  5. capturar la pantalla.
- **Mapa definitivo:** regenerar `mapa.html` con grilla en primer plano (no en segundo plano; la corrida anterior la cortó la falta de memoria).
