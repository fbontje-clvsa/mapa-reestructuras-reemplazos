# Criterios de reparto y Reestructura de zonas — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sumar cinco criterios de reparto (parejo / mismo % / nivelar, con radio) al módulo de Reemplazos y una pestaña nueva "Reestructura" para mover clientes entre vendedores con tablero de seguimiento, zonas redibujadas, CSV de ida y vuelta y memoria en el navegador.

**Architecture:** La lógica vive en módulos JS puros que corren en navegador y en Node (`static/reemplazos.js` ampliado y `static/reestructura.js` nuevo) y se prueban con pytest vía `node`. La interfaz se agrega a `static/plantilla.html`. Python solo cambia para inyectar el JS nuevo en `mapa.html`.

**Tech Stack:** JavaScript (ES2020, sin dependencias nuevas), Leaflet 1.9 (ya cargado), Python 3.12 + pytest, Node para los tests.

**Spec:** `docs/superpowers/specs/2026-11-03-criterios-reparto-y-reestructura-design.md`

## Global Constraints

- Todo texto visible y todo comentario en castellano rioplatense, con el mismo tono del código actual.
- Sin librerías nuevas: nada de Leaflet.draw ni turf. Solo cdnjs para lo que ya se usa.
- Los CSV van con `;`, UTF-8 con BOM y CRLF. Los códigos (cliente, zona, legajos) van como `="…"`. Los kilos van con coma decimal.
- Paleta La Virginia: navy `#0D1F6B` y amarillo `#FFD400`, usando las variables CSS existentes (`--navy`, `--amarillo`, `--peri`, `--linea`, `--muted`, `--alerta`).
- Sin `criterio` en las opciones, `calcularReemplazos` da exactamente el mismo resultado que hoy (los tests existentes no se tocan, salvo el encabezado del CSV).
- `localStorage` siempre dentro de `try/catch`.
- Correr los tests con `python -m pytest -q` desde `C:\Users\fbontje\Desktop\Claude\GDT`. Hoy pasan 95.
- Commits con el pie `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

---

## Mapa de archivos

| Archivo | Responsabilidad | Tareas |
|---|---|---|
| `static/reemplazos.js` | Criterios de reparto, columna `criterio` del CSV, export de los helpers de CSV | 1, 5 |
| `tests/test_reemplazos_js.py` | Tests de criterios | 1 |
| `static/reestructura.js` (nuevo) | Escenario, indicadores, destinos, contornos, CSV y guardado | 3, 4, 5 |
| `tests/test_reestructura_js.py` (nuevo) | Tests del módulo | 3, 4, 5 |
| `static/plantilla.html` | UI de criterios (2), pestaña Reestructura (6, 7) | 2, 6, 7 |
| `gdt/mapa.py`, `generar_mapa.py`, `tests/test_mapa.py` | Inyectar `reestructura.js` y chequear la plantilla | 2, 6, 7 |
| `README.md` | Documentación | 8 |

---

### Task 1: Criterios de reparto en `calcularReemplazos`

**Files:**
- Modify: `static/reemplazos.js`. Se reemplaza el bloque desde `const carga = new Map();` hasta el `return { filas, propias, resumen: … }` de `calcularReemplazos`, y se agregan la validación al principio de la función y los helpers arriba de `prepararPool`.
- Modify: `static/reemplazos.js`, en `COLUMNAS_CSV` (se agrega `"criterio"` al final).
- Test: `tests/test_reemplazos_js.py`

**Interfaces:**
- Consumes: nada nuevo.
- Produces:
  - `calcularReemplazos(clientes, opciones, cfg)` acepta `opciones.criterio` (`"cercania"|"parejo_clientes"|"parejo_kilos"|"parejo_visitas"|"mismo_pct"|"nivelar"`), `opciones.medida` (`"clientes"|"kilos"|"visitas"`) y `opciones.radio_m` (entero ≥ 1).
  - Cada fila trae `criterio` (texto legible).
  - El resultado trae `criterio: { clave, medida, radio_m, etiqueta }`, donde `medida` es `null` con cercanía.

- [ ] **Step 1: Escribir los tests que fallan**

En `tests/test_reemplazos_js.py`:

Agregar `from collections import Counter` a los imports. Cambiar la firma de `correr` para que reciba opciones extra:

```python
def correr(tmp_path, clientes, ausentes, tope=None, cfg=CFG, sucursal="Rosario", check=True, cambios=None,
           reemplazantes=None, **extra):
    p = tmp_path / "entrada.json"
    p.write_text(json.dumps(dict(clientes=clientes, cfg=cfg,
                                 opciones=dict(sucursal=sucursal, ausentes=ausentes, tope=tope,
                                               reemplazantes=reemplazantes, **extra),
                                 cambios=cambios or [])),
                 encoding="utf-8")
```

(el resto de `correr` queda igual). Agregar `;criterio` al final de `ENCABEZADO`:

```python
ENCABEZADO = ("cliente;nombre;calle;ciudad;zona;kilos_ult12m;frec_visita;legajo_titular;titular;tipo_titular;"
              "legajo_reemplazo;reemplazo;tipo_reemplazo;segundo_legajo;segundo_vendedor;dist_reemplazo_m;confianza;motivo;"
              "criterio")
```

y en `test_csv_con_bom_separador_y_escapes`, después de `assert len(lineas) == 5 …`, agregar:

```python
    assert all(l.endswith(";Cercanía") for l in lineas[1:4])
```

Al final del archivo:

```python
def cuenta(r):
    return Counter(f["legajo_reemplazo"] for f in r["filas"])


def _caso_parejo():
    # X, Y y Z cerca de los 9 clientes de A (X a ~110 m, Y a ~890 m, Z a ~1,7 km): por cercanía todo va a X.
    return (grupo("X", "X", -32.951, -60.650, 3) + grupo("Y", "Y", -32.958, -60.650, 3)
            + grupo("Z", "Z", -32.965, -60.650, 3)
            + [cli(f"a{i}", -32.950, -60.650 + i * 0.0002, "A") for i in range(9)])


def test_cercania_explicita_es_igual_a_no_elegir_criterio(tmp_path):
    assert correr(tmp_path, _caso_tope(), ["A"], tope=2, criterio="cercania") == correr(tmp_path, _caso_tope(), ["A"], tope=2)


def test_parejo_en_clientes_reparte_igual(tmp_path):
    assert cuenta(correr(tmp_path, _caso_parejo(), ["A"])) == {"X": 9}
    r = correr(tmp_path, _caso_parejo(), ["A"], criterio="parejo_clientes")
    assert cuenta(r) == {"X": 3, "Y": 3, "Z": 3}
    assert all(f["criterio"] == "Parejo en clientes" for f in r["filas"])
    assert all(f["motivo"].startswith("parejo en clientes: el que menos había recibido dentro de 5 km (") for f in r["filas"])
    assert r["criterio"] == {"clave": "parejo_clientes", "medida": "clientes", "radio_m": 5000, "etiqueta": "Parejo en clientes"}


def test_parejo_en_kilos_reparte_primero_el_grande_y_compensa_con_los_chicos(tmp_path):
    base = (grupo("X", "X", -32.951, -60.650, 3) + grupo("Y", "Y", -32.958, -60.650, 3)
            + [cli("g", -32.950, -60.650, "A", kilos=900.0)]
            + [cli(f"c{i}", -32.950, -60.650 + (i + 1) * 0.0002, "A", kilos=100.0) for i in range(6)])
    r = correr(tmp_path, base, ["A"], criterio="parejo_kilos")
    por = {f["cliente"]: f["legajo_reemplazo"] for f in r["filas"]}
    assert por["g"] == "X" and all(por[f"c{i}"] == "Y" for i in range(6))     # 900 kg contra 600 kg
    kilos = {c["legajo"]: c["kilos"] for c in r["resumen"]["cargas"]}
    assert abs(kilos["X"] - kilos["Y"]) < 900                                  # la diferencia es menor que el más grande
    g = next(f for f in r["filas"] if f["cliente"] == "g")
    assert g["motivo"] == "parejo en kilos: el que menos había recibido dentro de 5 km (0,0 kg)"
    c0 = next(f for f in r["filas"] if f["cliente"] == "c0")
    assert c0["segundo_legajo"] == "X"


def test_mismo_porcentaje_da_mas_al_que_tiene_mas(tmp_path):
    base = (grupo("X", "X", -32.951, -60.650, 10, kilos=100.0)                 # 1.000 kg hoy
            + grupo("Y", "Y", -32.958, -60.650, 5, kilos=100.0)                # 500 kg hoy
            + [cli(f"a{i}", -32.950, -60.650 + i * 0.0002, "A", kilos=50.0) for i in range(6)])
    r = correr(tmp_path, base, ["A"], criterio="mismo_pct", medida="kilos")
    assert cuenta(r) == {"X": 4, "Y": 2}                                       # los dos suben 20 %
    assert all(f["criterio"] == "Mismo % de aumento (kilos)" for f in r["filas"])
    assert all(f["motivo"].startswith("mismo % de aumento en kilos: queda +") for f in r["filas"])


def test_nivelar_le_da_primero_al_de_cartera_mas_chica(tmp_path):
    base = (grupo("X", "X", -32.951, -60.650, 10, kilos=100.0)                 # 1.000 kg, el más cercano
            + grupo("Y", "Y", -32.958, -60.650, 2, kilos=100.0)                # 200 kg
            + [cli(f"a{i}", -32.950, -60.650 + i * 0.0002, "A", kilos=100.0) for i in range(4)])
    r = correr(tmp_path, base, ["A"], criterio="nivelar")                      # medida por defecto: kilos
    assert cuenta(r) == {"Y": 4}
    assert r["filas"][0]["criterio"] == "Nivelar carteras (kilos)"
    assert all(f["motivo"].startswith("nivelar en kilos: cartera más chica dentro de 5 km (") for f in r["filas"])


def test_radio_deja_afuera_a_los_lejanos_y_sin_nadie_adentro_va_al_mas_cercano_para_revisar(tmp_path):
    base = (grupo("X", "X", -32.951, -60.650, 3) + grupo("Z", "Z", -33.050, -60.650, 3)   # Z a ~11 km
            + [cli(f"a{i}", -32.950, -60.650 + i * 0.0002, "A") for i in range(4)])
    assert cuenta(correr(tmp_path, base, ["A"], criterio="parejo_clientes")) == {"X": 4}
    r = correr(tmp_path, base, ["A"], criterio="parejo_clientes", radio_m=100)          # X queda a más de 100 m
    assert cuenta(r) == {"X": 4}
    assert all(f["confianza"] == "REVISAR"
               and f["motivo"] == "nadie con cupo dentro de 0,1 km; vendedor con cliente más cercano" for f in r["filas"])


def test_parejo_respeta_el_tope(tmp_path):
    r = correr(tmp_path, _caso_parejo(), ["A"], tope=2, criterio="parejo_clientes")
    assert cuenta(r) == {"X": 2, "Y": 2, "Z": 2, "": 3}
    assert sum(f["motivo"] == "todos los candidatos llegaron al tope (2)" for f in r["filas"]) == 3


def test_titular_horeca_se_reparte_parejo_entre_los_horeca_de_su_ciudad_sin_radio(tmp_path):
    base = (grupo("H1", "H1", -32.951, -60.650, 3, tipo="HORECA")
            + grupo("H2", "H2", -33.050, -60.650, 3, tipo="HORECA")            # misma ciudad, a ~11 km
            + grupo("P", "P", -32.950, -60.651, 3)
            + [cli(f"h{i}", -32.950, -60.650 + i * 0.0002, "HA", tipo="HORECA") for i in range(4)])
    r = correr(tmp_path, base, ["HA"], criterio="parejo_clientes")
    assert cuenta(r) == {"H1": 2, "H2": 2}
    assert all("entre los HORECA de ROSARIO" in f["motivo"] for f in r["filas"])


def test_csv_trae_el_criterio(tmp_path):
    csv = correr(tmp_path, _caso_parejo(), ["A"], criterio="parejo_kilos")["csv"]
    lineas = csv[1:].split("\r\n")
    assert lineas[0].endswith(";criterio") and all(l.endswith(";Parejo en kilos") for l in lineas[1:-1])


@pytest.mark.parametrize("extra, error", [
    (dict(criterio="al_azar"), "criterio inválido"),
    (dict(criterio="nivelar", medida="litros"), "medida inválida"),
    (dict(criterio="parejo_kilos", radio_m=0), "radio inválido"),
    (dict(criterio="parejo_kilos", radio_m=2.5), "radio inválido"),
    (dict(criterio="parejo_kilos", radio_m="5"), "radio inválido"),
])
def test_opciones_de_criterio_invalidas_son_error(tmp_path, extra, error):
    out = correr(tmp_path, _caso_tope(), ["A"], check=False, **extra)
    assert out.returncode != 0 and error in out.stderr
```

- [ ] **Step 2: Correr los tests y ver que fallan**

Run: `python -m pytest tests/test_reemplazos_js.py -q`
Expected: fallan los tests nuevos, por ejemplo `KeyError: 'criterio'`, `assert Counter({'X': 9}) == …` o "criterio inválido" no encontrado, y también `test_csv_con_bom_separador_y_escapes`, por el encabezado. Los demás pasan.

- [ ] **Step 3: Implementar**

En `static/reemplazos.js`, debajo de `const redondeo1 = …`:

```js
  const cmpNum = (a, b) => (a < b ? -1 : a > b ? 1 : 0);   // sin restar: Infinity contra Infinity empata
  const CRITERIOS = { cercania: "Cercanía", parejo_clientes: "Parejo en clientes", parejo_kilos: "Parejo en kilos",
                      parejo_visitas: "Parejo en visitas", mismo_pct: "Mismo % de aumento", nivelar: "Nivelar carteras" };
  const MEDIDAS = new Set(["clientes", "kilos", "visitas"]);
  // Peso de un cliente en la medida del criterio.
  const pesoDe = (c, m) => (m === "clientes" ? 1 : m === "kilos" ? c.kilos_12m || 0 : c.frec_visita || 0);
  const fmtEs = (x, dec) => Number(x).toLocaleString("es-AR", { minimumFractionDigits: dec, maximumFractionDigits: dec });
  const fmtKm = (m) => Number(m / 1000).toLocaleString("es-AR", { maximumFractionDigits: 1 });
  const fmtMedida = (x, m) => (m === "kilos" ? `${fmtEs(x, 1)} kg` : `${fmtEs(x, 0)} ${m}`);
```

En `calcularReemplazos`, después de la validación del tope:

```js
    const criterio = opciones.criterio == null ? "cercania" : opciones.criterio;
    if (!Object.prototype.hasOwnProperty.call(CRITERIOS, criterio)) {
      throw new Error(`criterio inválido: ${JSON.stringify(opciones.criterio)} (opciones: ${Object.keys(CRITERIOS).join(", ")})`);
    }
    const medidaOp = opciones.medida == null ? "kilos" : opciones.medida;
    if (!MEDIDAS.has(medidaOp)) throw new Error(`medida inválida: ${JSON.stringify(opciones.medida)} (clientes, kilos o visitas)`);
    const radio = opciones.radio_m == null ? cfg.umbral_revisar_m : opciones.radio_m;
    if (!(Number.isInteger(radio) && radio >= 1)) {
      throw new Error(`radio inválido: ${JSON.stringify(opciones.radio_m)} (tiene que ser un entero de metros mayor o igual a 1)`);
    }
    // Medida en la que se empareja: la del nombre en los "parejo", la elegida en "mismo %" y "nivelar".
    const m = criterio === "cercania" ? null : criterio.startsWith("parejo_") ? criterio.slice("parejo_".length) : medidaOp;
    const etiqueta = criterio === "mismo_pct" || criterio === "nivelar" ? `${CRITERIOS[criterio]} (${m})` : CRITERIOS[criterio];
```

Reemplazar desde `const casos = deSuc.filter(…)` hasta el `return { filas, propias, resumen: … }` por:

```js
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
    const recibido = new Map();   // legajo -> suma de pesos recibidos en este cálculo (criterios parejos)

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
    // Elegibles: los HORECA de la ciudad (sin radio, la regla HORECA es por ciudad); si no hay con cupo, los minoristas
    // con un cliente dentro del radio; si tampoco, el compatible con cupo más cercano (fallback, siempre REVISAR).
    function porReparto(caso) {
      const peso = pesoDe(caso.c, m);
      const atraso = (l) => {
        const r = recibido.get(l) || 0;
        if (criterio === "mismo_pct") { const p = propioDe(l); return p > 0 ? (r + peso) / p : Infinity; }
        if (criterio === "nivelar") return propioDe(l) + r;
        return r;
      };
      const porDist = (a, b) => cmpNum(caso.dmin.get(a), caso.dmin.get(b)) || cmpStr(a, b);
      const minoristas = caso.ranking.filter((l) => !caso.horeca.includes(l));
      const grupos = [{ esHor: true, ls: caso.horeca },
                      { esHor: false, ls: minoristas.filter((l) => caso.dmin.get(l) <= radio) }];
      let orden = null, esHor = false, fallback = false;
      for (const g of grupos) {
        const con = g.ls.filter((l) => !lleno(l));
        if (con.length) { orden = con.sort((a, b) => cmpNum(atraso(a), atraso(b)) || porDist(a, b)); esHor = g.esHor; break; }
      }
      if (!orden) {
        orden = caso.ranking.filter((l) => !lleno(l)).sort(porDist);
        if (!orden.length) return sinReemplazo(caso);
        fallback = true;
      }
      const leg = orden[0];
      const r = recibido.get(leg) || 0, p = propioDe(leg);
      const notas = notaHoreca(caso, esHor);
      const donde = esHor ? `entre los HORECA de ${caso.ciudad}` : `dentro de ${fmtKm(radio)} km`;
      if (fallback) notas.push(`nadie con cupo dentro de ${fmtKm(radio)} km; vendedor con cliente más cercano`);
      else if (criterio === "mismo_pct") {
        notas.push(p > 0 ? `mismo % de aumento en ${m}: queda +${fmtEs((100 * (r + peso)) / p, 1)} %`
                         : `mismo % de aumento en ${m}: sin cartera hoy`);
      } else if (criterio === "nivelar") notas.push(`nivelar en ${m}: cartera más chica ${donde} (${fmtMedida(p + r, m)})`);
      else notas.push(`parejo en ${m}: el que menos había recibido ${donde} (${fmtMedida(r, m)})`);
      recibido.set(leg, r + peso);
      const d = caso.dmin.get(leg);
      return asignado(leg, orden[1], d, fallback || d > cfg.umbral_revisar_m ? "REVISAR" : "OK", notas);
    }

    const filas = casos.map((caso) => {
      const { c } = caso;
      const fila = Object.assign({
        cliente: c.cliente, nombre: c.nombre, calle: c.calle, ciudad: c.ciudad, zona: c.zona, lat: c.lat, lon: c.lon,
        kilos_12m: c.kilos_12m || 0, frec_visita: c.frec_visita || 0,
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
             criterio: { clave: criterio, medida: m, radio_m: criterio === "cercania" ? null : radio, etiqueta } };
```

Nota: en el bloque de cercanía, el orden de los casos sigue siendo el de hoy (antes se comparaba con `dx === dy ? 0 : …`, que es lo mismo que `cmpNum`).

En `COLUMNAS_CSV`, agregar `"criterio"` al final: `…, "confianza", "motivo", "criterio"]`.

- [ ] **Step 4: Correr los tests y ver que pasan**

Run: `python -m pytest tests/test_reemplazos_js.py -q`
Expected: todos PASS, incluidos los existentes (el de datos reales se saltea si falta `base_clientes.csv`).

- [ ] **Step 5: Commit**

```bash
git add static/reemplazos.js tests/test_reemplazos_js.py
git commit -m "feat(reemplazos): criterios de reparto parejo, mismo % y nivelar con radio máximo

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Interfaz de criterios en la pestaña Reemplazos

**Files:**
- Modify: `static/plantilla.html`. En el HTML de `#reemp`, después del input `r-tope`, van los campos nuevos. En el CSS, junto a `input[type=search], input[type=number]`, va el estilo de `select`. En el script principal, cerca de `leerTope`, van `mostrarCriterio`/`leerCriterio`, y se cambian el handler de `r-calcular` y `resumenReemplazos`.
- Test: `tests/test_mapa.py`

**Interfaces:**
- Consumes: `calcularReemplazos(…, { criterio, medida, radio_m })` y `resultado.criterio` (Task 1).
- Produces: el `reemp` vigente trae `.criterio` (lo usa el resumen).

- [ ] **Step 1: Escribir el test que falla**

En `tests/test_mapa.py`:

```python
def test_plantilla_tiene_los_criterios_de_reparto():
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    for id_ in ["r-criterio", "r-medida", "r-medida-campo", "r-radio", "r-radio-campo", "r-criterio-ayuda"]:
        assert f'id="{id_}"' in plantilla
    for v in ["cercania", "parejo_clientes", "parejo_kilos", "parejo_visitas", "mismo_pct", "nivelar"]:
        assert f'<option value="{v}"' in plantilla
    inicio = plantilla.index('getElementById("r-calcular").addEventListener')
    fin = plantilla.index("calcularReemplazos(", inicio)
    assert "leerCriterio()" in plantilla[inicio:fin]
    assert "reemp.criterio.etiqueta" in plantilla
```

- [ ] **Step 2: Correr y ver que falla**

Run: `python -m pytest tests/test_mapa.py::test_plantilla_tiene_los_criterios_de_reparto -q`
Expected: FAIL (`assert 'id="r-criterio"' in …`).

- [ ] **Step 3: Implementar**

CSS, debajo de la regla `input[type=search]:focus, input[type=number]:focus { … }`:

```css
  .seccion select { width: 100%; padding: 7px 9px; font: 13px var(--fuente); color: var(--tinta);
    border: 1px solid var(--linea); border-radius: 7px; background: var(--sup); }
  .seccion select:focus { border-color: var(--peri); outline: 2px solid var(--peri-suave); outline-offset: 0; }
```

HTML, inmediatamente después de `<input type="number" id="r-tope" min="1" step="1" placeholder="Sin tope">`:

```html
        <label class="campo" for="r-criterio">Criterio de reparto</label>
        <select id="r-criterio">
          <option value="cercania">Cercanía</option>
          <option value="parejo_clientes">Parejo en clientes</option>
          <option value="parejo_kilos">Parejo en kilos</option>
          <option value="parejo_visitas">Parejo en visitas</option>
          <option value="mismo_pct">Mismo % de aumento</option>
          <option value="nivelar">Nivelar carteras</option>
        </select>
        <div id="r-medida-campo" hidden>
          <label class="campo" for="r-medida">Medido en</label>
          <select id="r-medida"><option value="clientes">Clientes</option><option value="kilos" selected>Kilos</option><option value="visitas">Visitas</option></select>
        </div>
        <div id="r-radio-campo" hidden>
          <label class="campo" for="r-radio">Radio máximo (km)</label>
          <input type="number" id="r-radio" min="0.1" step="0.5" value="5">
        </div>
        <p class="ayuda" id="r-criterio-ayuda"></p>
```

Script, inmediatamente después de la función `leerTope()`:

```js
  const AYUDA_CRITERIO = {
    cercania: "Cada cliente va al vendedor con más clientes cerca, como hasta ahora.",
    parejo_clientes: "Todos reciben más o menos la misma cantidad de clientes, entre los que tienen clientes dentro del radio.",
    parejo_kilos: "Lo que recibe cada uno suma kilos parecidos; los clientes grandes se reparten primero.",
    parejo_visitas: "Lo que recibe cada uno suma visitas parecidas; los clientes más visitados se reparten primero.",
    mismo_pct: "Todos suben el mismo % sobre su cartera de hoy: el que tiene el doble recibe el doble.",
    nivelar: "El que tiene la cartera más chica recibe primero, para que las carteras queden parejas.",
  };
  const CAMPOS_CRITERIO = ["r-criterio", "r-medida", "r-radio"];
  let criterioPrevio = CAMPOS_CRITERIO.map((id) => document.getElementById(id).value);
  function mostrarCriterio() {
    const c = document.getElementById("r-criterio").value;
    document.getElementById("r-medida-campo").hidden = !(c === "mismo_pct" || c === "nivelar");
    document.getElementById("r-radio-campo").hidden = c === "cercania";
    document.getElementById("r-criterio-ayuda").textContent = AYUDA_CRITERIO[c];
  }
  // Opciones de criterio para calcularReemplazos; undefined si el radio no es válido (marca el campo).
  function leerCriterio() {
    const criterio = document.getElementById("r-criterio").value, medida = document.getElementById("r-medida").value;
    const el = document.getElementById("r-radio");
    el.classList.remove("invalido");
    if (criterio === "cercania") return { criterio, medida };
    const km = Number(el.value);
    if (el.value.trim() === "" || !isFinite(km) || km < 0.1) { el.classList.add("invalido"); return undefined; }
    return { criterio, medida, radio_m: Math.round(km * 1000) };
  }
  for (const id of CAMPOS_CRITERIO) {
    document.getElementById(id).addEventListener(id === "r-radio" ? "input" : "change", () => {
      if (!puedeDescartar()) {
        CAMPOS_CRITERIO.forEach((x, i) => { document.getElementById(x).value = criterioPrevio[i]; });
        mostrarCriterio();
        return;
      }
      criterioPrevio = CAMPOS_CRITERIO.map((x) => document.getElementById(x).value);
      mostrarCriterio();
      leerCriterio();
      invalidar();
    });
  }
  mostrarCriterio();
```

En el handler de `r-calcular`, cambiar:

```js
    const tope = leerTope();
    if (tope === undefined || !ausentes.size) return;
```

por:

```js
    const tope = leerTope();
    const crit = leerCriterio();
    if (tope === undefined || crit === undefined || !ausentes.size) return;
```

y la llamada:

```js
        const r = GDT_REEMPLAZOS.calcularReemplazos(todos, Object.assign({ sucursal: suc, ausentes: lista, tope, reemplazantes: habilitados(suc) }, crit), cfg);
```

En `resumenReemplazos()`, reemplazar la línea de cifras:

```js
      `<div class="cifras"><b>${fmtN(t.n)}</b> clientes · <b>${fmtKg(t.kilos)}</b> kg/12m · <b>${fmtN(t.visitas)}</b> visitas</div>` +
```

por:

```js
      `<div class="cifras"><b>${fmtN(t.n)}</b> clientes · <b>${fmtKg(t.kilos)}</b> kg/12m · <b>${fmtN(t.visitas)}</b> visitas</div>` +
      `<p class="ayuda" style="margin:0 0 8px">Criterio: <b>${esc(reemp.criterio.etiqueta)}</b>` +
      (reemp.criterio.radio_m ? ` · radio ${fmtN(reemp.criterio.radio_m / 1000)} km` : "") + `</p>` +
```

- [ ] **Step 4: Correr los tests**

Run: `python -m pytest tests/test_mapa.py -q`
Expected: todos PASS, incluido `test_script_de_la_plantilla_es_js_valido`.

- [ ] **Step 5: Probar en el navegador**

Run: `python generar_mapa.py --sin-grilla` (~25 s). Después abrir `mapa.html` con Playwright (`browser_navigate` a `file:///C:/Users/fbontje/Desktop/Claude/GDT/mapa.html`) y seguir estos pasos:
1. Marcar un ausente de Rosario y elegir "Parejo en kilos".
2. Ver que aparece "Radio máximo (km)" y que no aparece "Medido en".
3. Tocar Calcular y ver que el resumen dice "Criterio: Parejo en kilos · radio 5 km" y que las barras de las tarjetas quedan más parejas que con Cercanía.
4. Elegir "Nivelar carteras" y ver que aparece "Medido en" y que el cálculo se borra.

Expected: sin errores en `browser_console_messages`.

- [ ] **Step 6: Commit**

```bash
git add static/plantilla.html tests/test_mapa.py
git commit -m "feat(mapa): elegir el criterio de reparto de los reemplazos

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: `reestructura.js` — escenario, destinos e indicadores

**Files:**
- Create: `static/reestructura.js`
- Create: `tests/test_reestructura_js.py`

**Interfaces:**
- Consumes: `haversineM` de `static/asignador.js`.
- Produces (global `GDT_REESTRUCTURA` / `module.exports`). Un "cliente" es un objeto `{cliente, nombre, calle, ciudad, zona, lat, lon, legajo, vendedor, tipo, kilos_12m, frec_visita}`.
  - `nuevoEscenario(sucursal)` → `{ sucursal, movimientos: Map<cliente, {destino, como}> }`.
  - `titularVigente(esc, c)` → legajo.
  - `mover(esc, clientesSuc, codigos, destino, como)` → cantidad de clientes que cambiaron de titular vigente.
  - `quitar(esc, cliente)` → booleano.
  - `destinos(c, clientesSuc, esc)` → `[{ legajo, dist_m }]`, ordenado por distancia al cliente más cercano de la cartera vigente (`dist_m: null` si no tiene clientes) y después por legajo.
  - `grupos(puntos, eps_m)` → `[[punto…]]` (componentes conexas con enlaces ≤ `eps_m`; un punto es cualquier `{lat, lon}`).
  - `indicadores(clientesSuc, vendedores, esc, cfg)` → `{ por: { legajo: { antes, despues } }, afectados: [legajo], totales: { movidos, kilos, visitas, vendedores } }`. Cada estado es `{ n, kilos, visitas, dispersion_km, grupos, desvio: { n, kilos, visitas } }`. `vendedores` es `{ legajo: { tipo, … } }` y `cfg.eps_agrupamiento_m` define los grupos.

- [ ] **Step 1: Escribir los tests que fallan**

`tests/test_reestructura_js.py`:

```python
"""Reestructura de zonas (static/reestructura.js), probada vía Node con clientes sintéticos.
0.001° de latitud ≈ 111 m; 0.001° de longitud ≈ 93 m a la latitud de Rosario."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
JS = RAIZ / "static" / "reestructura.js"
CFG = {"k_vecinos": 15, "umbral_revisar_m": 5000, "suavizado_m": 50, "eps_agrupamiento_m": 3000}
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="requiere node")

V = {"A": dict(nombre="Ana", tipo="MINORISTA PLAZA"), "B": dict(nombre="Beto", tipo="MINORISTA PLAZA"),
     "C": dict(nombre="Ceci", tipo="MINORISTA PLAZA"), "H": dict(nombre="Hugo", tipo="HORECA")}


def cli(cod, lat, lon, legajo, kilos=0.0, frec=0, zona="Z1", nombre=None):
    return dict(cliente=cod, nombre=nombre or f"CLI {cod}", calle=f"CALLE {cod}", ciudad="ROSARIO", zona=zona,
                lat=lat, lon=lon, legajo=legajo, vendedor=V[legajo]["nombre"], tipo=V[legajo]["tipo"],
                sucursal="Rosario", kilos_12m=kilos, frec_visita=frec)


BASE = ([cli(f"a{i}", -32.950, -60.650 + i * 0.001, "A", kilos=100.0, frec=2) for i in range(4)]   # 4 cl, 400 kg
        + [cli(f"b{i}", -32.960, -60.650 + i * 0.001, "B", kilos=50.0, frec=1) for i in range(2)]   # 2 cl, 100 kg
        + [cli("c0", -32.950, -60.640, "C", kilos=300.0, frec=4)]                                    # 1 cl, 300 kg
        + [cli("h0", -32.955, -60.650, "H", kilos=80.0, frec=3)])


def correr(codigo, **datos):
    """Corre `codigo` con R = el módulo y D = los datos; `salida(x)` devuelve x como JSON (los Map como listas)."""
    js = (f"const R = require({json.dumps(str(JS))});\n"
          f"const D = {json.dumps(datos, ensure_ascii=False)};\n"
          "const salida = (x) => process.stdout.write(JSON.stringify(x, (k, v) => v instanceof Map ? [...v] : v));\n"
          + codigo)
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_mover_cambia_el_titular_y_volver_al_original_borra_el_movimiento():
    r = correr("""const e = R.nuevoEscenario("Rosario");
      const n1 = R.mover(e, D.c, ["a0", "a1", "zz"], "B", "area");
      const t1 = D.c.map((c) => R.titularVigente(e, c));
      const n2 = R.mover(e, D.c, ["a0"], "A", "clic");
      const n3 = R.mover(e, D.c, ["a1"], "B", "clic");
      const movs = [...e.movimientos];
      const q = R.quitar(e, "a1");
      salida({ n1, t1, n2, n3, movs, q, quedan: e.movimientos.size });""", c=BASE)
    assert r["n1"] == 2 and r["t1"][:4] == ["B", "B", "A", "A"]
    assert r["n2"] == 1 and r["n3"] == 0
    assert r["movs"] == [["a1", {"destino": "B", "como": "area"}]]
    assert r["q"] is True and r["quedan"] == 0


def test_destinos_ordenados_por_distancia_a_la_cartera_vigente():
    r = correr("""const e = R.nuevoEscenario("Rosario"); R.mover(e, D.c, ["c0"], "B", "clic");
      salida(R.destinos(D.c.find((c) => c.cliente === "a0"), D.c, e));""", c=BASE)
    # A: 0 m (es suyo). H: ~555 m. B: ~934 m (c0, que ahora es suyo). C se quedó sin clientes.
    assert [d["legajo"] for d in r] == ["A", "H", "B", "C"]
    assert r[0]["dist_m"] == 0 and r[-1]["dist_m"] is None


def test_indicadores_antes_y_despues_con_desvio_por_tipo():
    r = correr("""const e = R.nuevoEscenario("Rosario"); R.mover(e, D.c, ["a0", "a1"], "B", "clic");
      salida(R.indicadores(D.c, D.v, e, D.cfg));""", c=BASE, v=V, cfg=CFG)
    a, b, c, h = (r["por"][l] for l in "ABCH")
    assert (a["antes"]["n"], a["despues"]["n"], a["despues"]["kilos"], a["despues"]["visitas"]) == (4, 2, 200.0, 4)
    assert (b["despues"]["n"], b["despues"]["kilos"], b["despues"]["visitas"]) == (4, 300.0, 6)
    # Minoristas antes: 400, 100 y 300 kg (promedio 266,7): A +50 %, B -62,5 %, C +12,5 %. HORECA solo contra HORECA.
    assert (a["antes"]["desvio"]["kilos"], b["antes"]["desvio"]["kilos"], c["antes"]["desvio"]["kilos"]) == (50.0, -62.5, 12.5)
    assert h["antes"]["desvio"] == {"n": 0.0, "kilos": 0.0, "visitas": 0.0}
    # Después: 200, 300 y 300 kg (promedio 266,7): A -25 %, B +12,5 %.
    assert (a["despues"]["desvio"]["kilos"], b["despues"]["desvio"]["kilos"]) == (-25.0, 12.5)
    assert r["afectados"] == ["A", "B"]
    assert r["totales"] == {"movidos": 2, "kilos": 200.0, "visitas": 4, "vendedores": 2}


def test_vendedor_que_queda_sin_clientes():
    r = correr("""const e = R.nuevoEscenario("Rosario"); R.mover(e, D.c, ["b0", "b1"], "A", "zona");
      salida(R.indicadores(D.c, D.v, e, D.cfg).por.B.despues);""", c=BASE, v=V, cfg=CFG)
    assert r["n"] == 0 and r["dispersion_km"] is None and r["grupos"] == 0 and r["desvio"]["kilos"] == -100.0


def test_dispersion_y_grupos_detectan_una_cartera_partida():
    lejos = [cli("x0", -33.100, -60.650, "C", kilos=10.0)]                 # ~16,7 km al sur
    r = correr("""const e = R.nuevoEscenario("Rosario"); R.mover(e, D.c, ["x0"], "A", "clic");
      salida(R.indicadores(D.c, D.v, e, D.cfg).por);""", c=BASE + lejos, v=V, cfg=CFG)
    a, c = r["A"], r["C"]
    assert a["antes"]["dispersion_km"] == 0.1                              # 4 clientes en fila cada ~93 m
    assert (a["antes"]["grupos"], a["despues"]["grupos"]) == (1, 2)
    assert a["despues"]["dispersion_km"] > 3                              # ~5,3 km con el cliente lejano
    assert (c["antes"]["grupos"], c["despues"]["grupos"]) == (2, 1)


def test_grupos_por_cercania():
    pts = [dict(lat=-32.95, lon=-60.65), dict(lat=-32.97, lon=-60.65), dict(lat=-33.00, lon=-60.65)]   # 2,2 km y 3,3 km
    assert correr("salida(R.grupos(D.p, 3000).map((g) => g.length))", p=pts) == [2, 1]
    assert correr("salida(R.grupos([], 3000))") == []
```

- [ ] **Step 2: Correr y ver que fallan**

Run: `python -m pytest tests/test_reestructura_js.py -q`
Expected: FAIL con "Cannot find module …reestructura.js".

- [ ] **Step 3: Implementar**

`static/reestructura.js`:

```js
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

  const API = { nuevoEscenario, titularVigente, mover, quitar, destinos, grupos, indicadores };
  if (esNode) module.exports = API;
  else root.GDT_REESTRUCTURA = API;
})(typeof self !== "undefined" ? self : this);
```

Nota sobre `destinos`: `!(dmin.get(l) <= d)` también es verdadero cuando el valor guardado es `Infinity`. Así, un vendedor que recibe clientes y no tenía cartera original igual entra al mapa.

- [ ] **Step 4: Correr los tests**

Run: `python -m pytest tests/test_reestructura_js.py -q`
Expected: 6 passed.

- [ ] **Step 5: Commit**

```bash
git add static/reestructura.js tests/test_reestructura_js.py
git commit -m "feat(reestructura): escenario de movimientos, destinos e indicadores antes/después

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Contornos de zona y punto en polígono

**Files:**
- Modify: `static/reestructura.js` (funciones nuevas antes de `const API`, y se agregan al `API`)
- Test: `tests/test_reestructura_js.py`

**Interfaces:**
- Consumes: `grupos(puntos, eps_m)` (Task 3).
- Produces:
  - `contornos(puntos, eps_m, margen_m = 120)` → `[[[lat, lon], …], …]`, un anillo por grupo.
  - `puntoEnPoligono(lat, lon, anillo)` → booleano (anillo `[[lat, lon], …]`).

- [ ] **Step 1: Escribir los tests que fallan**

```python
def test_contornos_un_anillo_por_grupo_y_cada_punto_adentro():
    pts = ([dict(lat=-32.950 + i * 0.001, lon=-60.650) for i in range(5)]
           + [dict(lat=-33.100, lon=-60.650 + i * 0.001) for i in range(3)])            # a ~16 km: otro grupo
    r = correr("""const an = R.contornos(D.p, 3000);
      salida({ n: an.length, adentro: D.p.map((p) => an.some((a) => R.puntoEnPoligono(p.lat, p.lon, a))) });""", p=pts)
    assert r == {"n": 2, "adentro": [True] * 8}


def test_contorno_de_un_solo_punto_lo_rodea_con_el_margen():
    r = correr("""const [a] = R.contornos([{ lat: -32.95, lon: -60.65 }], 3000, 120);
      salida({ vertices: a.length, centro: R.puntoEnPoligono(-32.95, -60.65, a),
               a200m: R.puntoEnPoligono(-32.95 + 0.0018, -60.65, a) });""")
    assert r == {"vertices": 8, "centro": True, "a200m": False}


def test_punto_en_poligono():
    cuadrado = [[0, 0], [0, 1], [1, 1], [1, 0]]
    r = correr("salida([R.puntoEnPoligono(0.5, 0.5, D.q), R.puntoEnPoligono(1.5, 0.5, D.q), R.puntoEnPoligono(0.5, -0.1, D.q)])",
               q=cuadrado)
    assert r == [True, False, False]
```

- [ ] **Step 2: Correr y ver que fallan**

Run: `python -m pytest tests/test_reestructura_js.py -q -k "contorno or poligono"`
Expected: FAIL con "R.contornos is not a function".

- [ ] **Step 3: Implementar**

En `static/reestructura.js`, antes de `const API`:

```js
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
```

Y el `API` queda así: `const API = { nuevoEscenario, titularVigente, mover, quitar, destinos, grupos, indicadores, contornos, puntoEnPoligono };`

- [ ] **Step 4: Correr los tests**

Run: `python -m pytest tests/test_reestructura_js.py -q`
Expected: 9 passed.

- [ ] **Step 5: Commit**

```bash
git add static/reestructura.js tests/test_reestructura_js.py
git commit -m "feat(reestructura): contornos de zona aproximados y punto en polígono

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: CSV de ida y vuelta y guardado en el navegador

**Files:**
- Modify: `static/reemplazos.js`: el `API` exporta `celda, celdaCodigo, kilosCSV, enteroCSV`.
- Modify: `static/reestructura.js`
- Test: `tests/test_reestructura_js.py`

**Interfaces:**
- Consumes: `GDT_REEMPLAZOS.celda/celdaCodigo/kilosCSV/enteroCSV` y `mover/titularVigente` (Task 3).
- Produces:
  - `escenarioCSV(esc, clientesSuc, vendedores)` → texto.
  - `leerEscenarioCSV(texto, clientesSuc, sucursal)` → `{ movimientos: [[cliente, destino, como]], avisos: [texto] }`. Lanza `Error` si faltan columnas.
  - `paraGuardar(esc, clientesSuc, generado)` → `{ generado, movimientos: [[cliente, origen, destino, como]] }`.
  - `desdeGuardado(obj, clientesSuc, sucursal)` → igual que `leerEscenarioCSV`.
  - `aplicar(esc, clientesSuc, movimientos)` → cantidad aplicada.
  - `nombreArchivo(sucursal, fecha)` → `reestructura_<suc>_<aaaa-mm-dd>.csv`.
  - `COLUMNAS_CSV`.

- [ ] **Step 1: Escribir los tests que fallan**

```python
def test_csv_ida_y_vuelta_conserva_ceros():
    base = BASE + [cli("0300005244", -32.951, -60.651, "A", zona="0700", kilos=1234.56, frec=3, nombre='BAR "EL; PUNTO"')]
    r = correr("""const e = R.nuevoEscenario("Rosario"); R.mover(e, D.c, ["0300005244", "b0"], "C", "area");
      const csv = R.escenarioCSV(e, D.c, D.v);
      salida({ csv, leido: R.leerEscenarioCSV(csv, D.c, "Rosario") });""", c=base, v=V)
    assert r["csv"].startswith("\ufeff") and r["csv"].endswith("\r\n")
    lineas = r["csv"][1:].split("\r\n")
    assert lineas[0] == ("cliente;nombre;calle;ciudad;zona;kilos_ult12m;frec_visita;legajo_origen;vendedor_origen;"
                         "legajo_destino;vendedor_destino;como")
    assert lineas[1] == '="0300005244";"BAR ""EL; PUNTO""";CALLE 0300005244;ROSARIO;="0700";1234,6;3;="A";Ana;="C";Ceci;area'
    assert lineas[2].startswith('="b0";') and len(lineas) == 4
    assert sorted(r["leido"]["movimientos"]) == [["0300005244", "C", "area"], ["b0", "C", "area"]]
    assert r["leido"]["avisos"] == []


def test_leer_csv_acepta_codigos_sin_ceros_y_avisa_lo_que_no_aplica():
    base = BASE + [cli("0300005244", -32.951, -60.651, "A")]
    texto = ("\ufeffcliente;legajo_origen;legajo_destino;como\r\n"
             "300005244;A;B;clic\r\n"           # Excel le borró los ceros: igual se reconoce
             "zz;A;B;clic\r\n"                  # no existe
             "a1;B;C;clic\r\n"                  # hoy es de A, no de B
             "a2;A;Q;clic\r\n"                  # Q no es de la sucursal
             '="a3";="A";="C";otra\r\n'         # "como" desconocido: clic
             "\r\n")
    r = correr('salida(R.leerEscenarioCSV(D.t, D.c, "Rosario"))', c=base, t=texto)
    assert r["movimientos"] == [["0300005244", "B", "clic"], ["a3", "C", "clic"]]
    assert r["avisos"] == ["cliente zz: no está en Rosario",
                           "cliente a1: cambió de titular en la base (era B, hoy A)",
                           "cliente a2: el vendedor Q no es de Rosario"]


def test_leer_csv_sin_las_columnas_es_error():
    r = correr("""try { R.leerEscenarioCSV("a;b\\r\\n1;2\\r\\n", D.c, "Rosario"); salida("sin error"); }
                  catch (err) { salida(err.message); }""", c=BASE)
    assert "cliente, legajo_origen y legajo_destino" in r


def test_guardado_ida_y_vuelta_y_aplicar():
    r = correr("""const e = R.nuevoEscenario("Rosario"); R.mover(e, D.c, ["a0"], "B", "zona");
      const g = JSON.parse(JSON.stringify(R.paraGuardar(e, D.c, "2026-11-03")));
      const l = R.desdeGuardado(g, D.c, "Rosario");
      const otro = R.nuevoEscenario("Rosario"); const n = R.aplicar(otro, D.c, l.movimientos);
      salida({ g, l, n, movs: [...otro.movimientos] });""", c=BASE)
    assert r["g"] == {"generado": "2026-11-03", "movimientos": [["a0", "A", "B", "zona"]]}
    assert r["l"] == {"movimientos": [["a0", "B", "zona"]], "avisos": []}
    assert r["n"] == 1 and r["movs"] == [["a0", {"destino": "B", "como": "zona"}]]


def test_nombre_de_archivo():
    assert correr('salida(R.nombreArchivo("Bahía Blanca", new Date(2026, 10, 3)))') == "reestructura_Bahía_Blanca_2026-11-03.csv"
```

- [ ] **Step 2: Correr y ver que fallan**

Run: `python -m pytest tests/test_reestructura_js.py -q`
Expected: 5 FAIL ("R.escenarioCSV is not a function", etc.).

- [ ] **Step 3: Implementar**

En `static/reemplazos.js`, cambiar el `API`:

```js
  const API = { calcularReemplazos, aplicarCambioManual, resumir, carteraPropia, filasCSV, nombreArchivo, COLUMNAS_CSV,
                celda, celdaCodigo, kilosCSV, enteroCSV };
```

En `static/reestructura.js`, debajo de `const { haversineM } = …`:

```js
  const REEMP = esNode ? require("./reemplazos.js") : root.GDT_REEMPLAZOS;   // helpers de celdas CSV para Excel
```

y antes de `const API`:

```js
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
    const lista = Array.isArray(obj && obj.movimientos) ? obj.movimientos : [];
    return validar(lista.map(([cliente, origen, destino, como]) => ({ cliente, origen, destino, como })), clientesSuc, sucursal);
  }

  function aplicar(esc, clientesSuc, movimientos) {
    let n = 0;
    for (const [cliente, destino, como] of movimientos) n += mover(esc, clientesSuc, [cliente], destino, como);
    return n;
  }

  function nombreArchivo(sucursal, fecha) {
    const dos = (n) => String(n).padStart(2, "0");
    const dia = `${fecha.getFullYear()}-${dos(fecha.getMonth() + 1)}-${dos(fecha.getDate())}`;
    return `reestructura_${String(sucursal).replace(/[^\p{L}\p{N}]+/gu, "_")}_${dia}.csv`;
  }
```

El `API` final:

```js
  const API = { nuevoEscenario, titularVigente, mover, quitar, destinos, grupos, indicadores, contornos, puntoEnPoligono,
                escenarioCSV, leerEscenarioCSV, paraGuardar, desdeGuardado, aplicar, nombreArchivo, COLUMNAS_CSV };
```

- [ ] **Step 4: Correr los tests**

Run: `python -m pytest tests/test_reestructura_js.py tests/test_reemplazos_js.py -q`
Expected: todos PASS.

- [ ] **Step 5: Commit**

```bash
git add static/reemplazos.js static/reestructura.js tests/test_reestructura_js.py
git commit -m "feat(reestructura): CSV de ida y vuelta y guardado validado contra la base

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Pestaña Reestructura — mapa, clic para mover, tablero y memoria

**Files:**
- Modify: `gdt/mapa.py` (`renderizar`), `generar_mapa.py`
- Modify: `static/plantilla.html`: pestaña y sección nuevas, script nuevo, estado, `dibujar`, `activarPestana`, `cambiarSucursal`, `mapa.on("click")` y CSS.
- Test: `tests/test_mapa.py`

**Interfaces:**
- Consumes: todo `GDT_REESTRUCTURA` (Tasks 3 a 5).
- Produces: estas funciones del script de la plantilla, que usa la Task 7: `escDe(suc)`, `refrescarReestructura(encuadrar)`, `opcionesDestino(select)`, `mostrarAvisos(lista)`, `porSuc` (Map sucursal → clientes como objetos, en el mismo orden que `DATOS.clientes[suc]`), `enReestructura`, `dibujando` (null o lista de vértices) y `GDT_PRUEBAS.reest()`.

- [ ] **Step 1: Escribir los tests que fallan**

En `tests/test_mapa.py`, en `test_armar_y_renderizar`, cambiar la llamada a `renderizar` y los asserts:

```python
    html = renderizar(datos, RAIZ / "static" / "plantilla.html", RAIZ / "static" / "asignador.js",
                      RAIZ / "static" / "reemplazos.js", RAIZ / "static" / "filtros.js", RAIZ / "static" / "reestructura.js")
    assert "__DATOS__" not in html and "__ASIGNADOR_JS__" not in html and "__REEMPLAZOS_JS__" not in html
    assert "__FILTROS_JS__" not in html and "GDT_FILTROS" in html
    assert "__REESTRUCTURA_JS__" not in html and "GDT_REESTRUCTURA" in html
```

y `assert html.count("</script>") == 8   # los 8 cierres de la plantilla`. Agregar:

```python
def test_plantilla_tiene_la_reestructura():
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    assert 'id="t-reest"' in plantilla and 'data-panel="sec-reest"' in plantilla
    for id_ in ["sec-reest", "re-resumen", "re-movs", "re-movs-lista", "re-movs-n", "re-descartar", "re-avisos"]:
        assert f'id="{id_}"' in plantilla
    for f in ["titularVigente", "indicadores", "contornos", "destinos", "paraGuardar", "desdeGuardado"]:
        assert f"RE.{f}(" in plantilla
    assert "gdt-reestructura:" in plantilla and "localStorage" in plantilla
    assert "<script>__REESTRUCTURA_JS__</script>" in plantilla
```

- [ ] **Step 2: Correr y ver que fallan**

Run: `python -m pytest tests/test_mapa.py -q`
Expected: FAIL en `test_armar_y_renderizar` (TypeError: takes 5 positional arguments) y en `test_plantilla_tiene_la_reestructura`.

- [ ] **Step 3: Implementar Python**

`gdt/mapa.py`:

```python
def renderizar(datos, plantilla_path, asignador_js_path, reemplazos_js_path, filtros_js_path, reestructura_js_path):
    plantilla = Path(plantilla_path).read_text(encoding="utf-8")
    js = Path(asignador_js_path).read_text(encoding="utf-8")
    js_reemp = Path(reemplazos_js_path).read_text(encoding="utf-8")
    js_filtros = Path(filtros_js_path).read_text(encoding="utf-8")
    js_reest = Path(reestructura_js_path).read_text(encoding="utf-8")
    # "<\/" es JSON valido y evita que un nombre con "</script>" corte el bloque de datos.
    embebido = json.dumps(datos, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return (plantilla.replace("__ASIGNADOR_JS__", js).replace("__REEMPLAZOS_JS__", js_reemp)
            .replace("__FILTROS_JS__", js_filtros).replace("__REESTRUCTURA_JS__", js_reest)
            .replace("__DATOS__", embebido))
```

`generar_mapa.py`, en la llamada a `renderizar`:

```python
    html = renderizar(armar_datos(clientes, polis, grilla, cfg, sin_coord), RAIZ / "static" / "plantilla.html",
                      RAIZ / "static" / "asignador.js", RAIZ / "static" / "reemplazos.js", RAIZ / "static" / "filtros.js",
                      RAIZ / "static" / "reestructura.js")
```

- [ ] **Step 4: Implementar la plantilla — HTML y CSS**

Script, debajo de `<script>__FILTROS_JS__</script>`:

```html
<script>__REESTRUCTURA_JS__</script>
```

Pestaña, entre `t-capas` y `t-simular` en `<nav id="tabs">`:

```html
    <button type="button" role="tab" id="t-reest" data-panel="sec-reest" aria-selected="false" aria-controls="sec-reest" tabindex="-1">Reestructura</button>
```

Sección, después de `</section>` de `sec-capas`:

```html
    <section id="sec-reest" class="tab" role="tabpanel" aria-labelledby="t-reest" hidden>
      <div class="seccion">
        <p class="ayuda">Pasá clientes de un vendedor a otro y seguí cómo quedan las carteras. Tocá un cliente para moverlo.</p>
        <div id="re-herramientas"></div>
        <div id="re-avisos" class="sin-coord" hidden></div>
        <div id="re-resumen"></div>
        <details id="re-movs" class="sub-det" hidden><summary>Movimientos <span id="re-movs-n" class="sub"></span></summary>
          <div id="re-movs-lista" class="lista-v"></div></details>
        <button type="button" class="enlace re-descartar" id="re-descartar" disabled>Descartar escenario</button>
      </div>
    </section>
```

(`#re-herramientas` lo llena la Task 7).

CSS, al final del bloque de reemplazos (después de `.sin-coord { … }`):

```css
  /* Reestructura: tablero antes → después */
  #re-resumen:not(:empty) { margin-top: 12px; }
  .re-descartar { margin-top: 10px; color: var(--muted); }
  .re-descartar:hover:not(:disabled) { color: var(--alerta); background: #f7e4e4; }
  .re-descartar:disabled { opacity: .45; cursor: default; }
  table.cuenta td.sube { color: var(--navy); }
  table.cuenta td.baja { color: var(--alerta); }
  .re-ind { display: flex; justify-content: space-between; gap: 8px; font-size: 12px; margin-top: 4px; color: var(--muted); }
  .re-ind b { color: var(--tinta); font-weight: 600; }
  .re-ind .mejora { color: var(--ok); font-weight: 700; }
  .re-ind .empeora { color: #b45309; font-weight: 700; }
  .re-mov { display: flex; align-items: center; gap: 6px; padding: 5px 4px 5px 9px; font-size: 12px; }
  .re-mov:nth-child(even) { background: var(--zebra); }
  .re-mov span { flex: 1; min-width: 0; }
  .re-mov small { color: var(--muted); }
```

- [ ] **Step 5: Implementar la plantilla — script**

(a) Al principio del script principal, cambiar el armado de `todos` para guardar también los objetos por sucursal:

```js
  const todos = [];
  const porSuc = new Map();   // sucursal -> clientes como objetos, en el mismo orden que DATOS.clientes[suc]
  for (const suc in DATOS.clientes) {
    const lista = [];
    for (const c of DATOS.clientes[suc]) {
      const v = V[c[2]];
      const o = { lat: c[0], lon: c[1], legajo: c[2], vendedor: v.nombre, tipo: v.tipo, zona: c[3], sucursal: suc,
                  ciudad: c[6] || "", nombre: c[5] || "", cliente: c[7] || "", calle: c[8] || "",
                  kilos_12m: c[9] || 0, frec_visita: c[10] || 0 };
      todos.push(o);
      lista.push(o);
    }
    porSuc.set(suc, lista);
  }
```

(b) Debajo de `let topePrevio = "";`, el estado de la reestructura:

```js
  const RE = GDT_REESTRUCTURA;
  const escenarios = new Map();   // sucursal -> escenario de reestructura (cambiar de sucursal no lo borra)
  let enReestructura = false;     // pestaña Reestructura activa: solo ahí se ve el escenario
  let reInd = null;               // indicadores del escenario vigente (null sin movimientos)
  let reVendedor = null;          // legajo resaltado desde una tarjeta
  let reReabrir = null;           // cliente cuyo popup se reabre después de moverlo
  let dibujando = null;           // vértices del área en curso (Task 7), o null
  const reMarc = new Map();       // cliente -> marcador (reestructura), para reabrir popups y para pruebas
  const restaurados = new Set();  // sucursales cuyo escenario guardado ya se ofreció en esta sesión
  function escDe(suc) {
    if (!escenarios.has(suc)) escenarios.set(suc, RE.nuevoEscenario(suc));
    return escenarios.get(suc);
  }
```

(c) En `dibujar(suc, encuadrar)`, reemplazar el cuerpo desde `const cli = …` hasta `if (reemp) dibujarReemplazos(bounds);` por:

```js
    const cli = DATOS.clientes[suc] || [];
    const objs = porSuc.get(suc) || [];
    calibrarRadio(cli);
    const bounds = L.latLngBounds([]);
    // En la pestaña Reestructura no se muestra el cálculo de reemplazos: se ve el escenario sobre la cartera original.
    const rp = enReestructura ? null : reemp;
    const escn = enReestructura ? escDe(suc) : null;
    const afect = escn && reInd ? new Set(reInd.afectados) : null;   // vendedores con la zona simulada
    const cubiertos = rp ? rp.ausentes : null;
    // Todo va al mismo lienzo (renderer: lienzo) y en este orden: grilla, zonas y recién después los clientes.
    // Con dos lienzos el de arriba se queda con el mouse, y dentro de un lienzo gana lo dibujado último:
    // si las zonas fueran arriba, ni el tooltip ni el popup de un cliente abrirían.
    // La grilla no se recalcula con la reestructura: con un escenario en pantalla no se dibuja.
    if (!afect) for (const g of (DATOS.grilla[suc] || [])) {
      if (ocultos.has(g[2]) || (cubiertos && cubiertos.has(g[2])) || !F.vendedorPasa(filtros, V[g[2]])) continue;
      const v = V[g[2]];
      L.polygon(hexagono(g[0], g[1], cfg.hex_m), { renderer: lienzo, stroke: false, fillColor: v.color,
        fillOpacity: 0.25 + 0.35 * g[3], interactive: false }).addTo(capas.grilla);
    }
    for (const p of (DATOS.poligonos[suc] || [])) {
      if (ocultos.has(p.legajo) || (cubiertos && cubiertos.has(p.legajo))) continue;   // la zona del ausente no compite
      if (afect && afect.has(p.legajo)) continue;                                      // se redibuja abajo, simulada
      const v = V[p.legajo];
      if (!F.vendedorPasa(filtros, v)) continue;
      L.geoJSON(p.geometry, { renderer: lienzo, style: { color: v.color, weight: 1.5, fillColor: v.color, fillOpacity: 0.18 } })
        .bindTooltip(`<b>${v.nombre}</b><br>${tipoCorto(v.tipo)} · ${p.n} clientes`, { sticky: true })
        .addTo(capas[v.tipo]);
    }
    if (afect) {
      const vig = new Map();
      for (const o of objs) {
        const t = RE.titularVigente(escn, o);
        if (!afect.has(t)) continue;
        if (!vig.has(t)) vig.set(t, []);
        vig.get(t).push(o);
      }
      for (const [l, pts] of vig) {
        const v = V[l];
        if (ocultos.has(l) || !F.vendedorPasa(filtros, v)) continue;
        for (const anillo of RE.contornos(pts, cfg.eps_agrupamiento_m)) {
          L.polygon(anillo, { renderer: lienzo, color: v.color, weight: 2, dashArray: "6 4", fillColor: v.color, fillOpacity: 0.18 })
            .bindTooltip(`<b>${v.nombre}</b><br>${tipoCorto(v.tipo)} · zona simulada · ${fmtN(pts.length)} clientes`, { sticky: true })
            .addTo(capas[v.tipo]);
        }
      }
    }
    reMarc.clear();
    let abrir = null;
    for (let i = 0; i < cli.length; i++) {
      const c = cli[i], o = objs[i];
      const tit = escn ? RE.titularVigente(escn, o) : c[2];
      if (ocultos.has(tit) || (cubiertos && cubiertos.has(tit))) continue;
      const v = V[tit];
      if (!F.clientePasa(filtros, c, v)) continue;
      bounds.extend([c[0], c[1]]);
      const movido = tit !== c[2];
      // Atenuados: la cartera propia con un cálculo de reemplazos, o el resto con un vendedor resaltado en la reestructura.
      const atenuar = !!rp || (escn && reVendedor && tit !== reVendedor);
      const m = L.circleMarker([c[0], c[1]], { renderer: lienzo, radius: radioDe(c[9] || 0) + (movido ? 1 : 0),
        color: movido ? "#0D1F6B" : v.color, fillColor: v.color, fillOpacity: atenuar ? 0.15 : 0.85, opacity: atenuar ? 0.25 : 1,
        weight: movido ? 2 : 0.5, dashArray: movido ? "3 2" : null,
        // Dibujando un área, los clientes no toman el clic (lo recibe el mapa para marcar vértices).
        interactive: !dibujando, bubblingMouseEvents: !escn })
        .bindTooltip(tooltipCliente(c, v) + (movido ? `<br>Movido desde ${V[c[2]].nombre}` : ""))
        .addTo(capas.clientes);
      if (escn) {
        m.bindPopup(() => popupMover(o), { maxWidth: 360 });
        reMarc.set(o.cliente, m);
        if (reReabrir === o.cliente) abrir = m;
      }
    }
    if (abrir) abrir.openPopup();
    reReabrir = null;
    if (rp) dibujarReemplazos(bounds);
```

Lo que viene después en `dibujar` (`if (encuadrar && …)`, `leyenda`, `estadoFiltros`, `pie`) queda igual.

(d) Debajo de `cambiarManual`, las funciones de la reestructura:

```js
  // ---- Reestructura ------------------------------------------------------------------------------
  const esHorecaT = (t) => t === "HORECA";
  function opcionesDestino(select) {
    select.innerHTML = "";
    for (const l of legajosDe(sucursalActual)) select.add(new Option(`${V[l].nombre} · ${tipoCorto(V[l].tipo)}`, l));
  }
  function moverA(codigos, destino, como, reabrirCliente) {
    const n = RE.mover(escDe(sucursalActual), porSuc.get(sucursalActual) || [], codigos, destino, como);
    reReabrir = reabrirCliente || null;
    if (n || reabrirCliente) refrescarReestructura(false);
    return n;
  }
  function popupMover(o) {
    const escn = escDe(sucursalActual), actual = RE.titularVigente(escn, o);
    const div = document.createElement("div");
    div.className = "popup";
    const lugar = [o.calle, o.ciudad].filter(Boolean).join(" · ");
    const titular = actual === o.legajo ? `Titular: <b>${esc(V[actual].nombre)}</b>`
      : `Titular original: ${esc(V[o.legajo].nombre)} · ahora: <b>${esc(V[actual].nombre)}</b>`;
    div.innerHTML = `<b>${esc(o.nombre)}</b> <span class="tt-cod">${esc(o.cliente)}</span>` + (lugar ? `<br>${esc(lugar)}` : "") +
      `<br>${titular}<br>${fmtKg(o.kilos_12m)} kg/12m · frec. visita ${o.frec_visita} · zona ${esc(o.zona)}` +
      '<div class="campo">Pasar a <small style="font-weight:400;color:#6B7280">· tocá un vendedor</small></div>';
    const lista = document.createElement("div");
    lista.className = "cands";
    for (const d of RE.destinos(o, porSuc.get(sucursalActual) || [], escn)) {
      const v = V[d.legajo], b = document.createElement("button");
      b.type = "button";
      const es = d.legajo === actual;
      b.className = "cand" + (es ? " actual" : "");
      const avisos = [];
      if (esHorecaT(v.tipo) !== esHorecaT(V[o.legajo].tipo)) avisos.push("mezcla minorista y HORECA");
      if (d.dist_m == null || d.dist_m > cfg.umbral_revisar_m) avisos.push(`sin clientes a menos de ${fmtN(cfg.umbral_revisar_m / 1000)} km`);
      if (avisos.length) b.title = avisos.join(" · ");
      b.innerHTML = `<span class="sw" style="background:${v.color}"></span><span>${avisos.length ? "⚠ " : ""}${esc(v.nombre)}</span>` +
        (d.legajo === o.legajo && !es ? `<span class="cand-prop">original</span>` : "") +
        `<small>${tipoCorto(v.tipo)}${d.dist_m == null ? "" : ` · ${fmtN(d.dist_m)} m`}</small>`;
      if (!es) b.onclick = () => moverA([o.cliente], d.legajo, "clic", o.cliente);
      lista.appendChild(b);
    }
    div.appendChild(lista);
    return div;
  }
  const fmtPct = (x) => (x == null ? "—" : `${x > 0 ? "+" : ""}${fmtN(x)} %`);
  const fmtKm = (x) => (x == null ? "—" : `${fmtN(x)} km`);
  function filaCuenta(nombre, a, d, fmt) {
    const dif = d - a, signo = dif > 0 ? "+" : "";
    const pct = a ? ` (${signo}${fmtN(Math.round((1000 * dif) / a) / 10)} %)` : "";
    return `<tr><td>${nombre}</td><td>${fmt(a)}</td><td>${fmt(d)}</td>` +
      `<td class="${dif > 0 ? "sube" : dif < 0 ? "baja" : ""}">${signo}${fmt(dif)}${pct}</td></tr>`;
  }
  function panelReestructura() {
    const cont = document.getElementById("re-resumen"), escn = escDe(sucursalActual);
    const n = escn.movimientos.size;
    document.getElementById("re-descartar").disabled = !n;
    const descargar = document.getElementById("re-descargar");
    if (descargar) descargar.disabled = !n;   // lo agrega la Task 7
    const movs = document.getElementById("re-movs");
    movs.hidden = !n;
    document.getElementById("re-movs-n").textContent = n ? fmtN(n) : "";
    if (!n) {
      cont.innerHTML = `<p class="ayuda">Todavía no moviste clientes en ${esc(sucursalActual)}.</p>`;
      document.getElementById("re-movs-lista").innerHTML = "";
      return;
    }
    const t = reInd.totales;
    cont.innerHTML = `<div class="total"><span class="ojal">Escenario</span>` +
      `<div class="cifras"><b>${fmtN(t.movidos)}</b> clientes movidos · <b>${fmtKg(t.kilos)}</b> kg · <b>${fmtN(t.visitas)}</b> visitas · <b>${fmtN(t.vendedores)}</b> vendedores</div>` +
      `<p class="ayuda" style="margin:0">La grilla de dominio no se recalcula con la reestructura: queda apagada mientras haya movimientos. Las zonas punteadas son simuladas.</p></div>`;
    const dk = (l) => reInd.por[l].despues.kilos - reInd.por[l].antes.kilos;
    const orden = reInd.afectados.slice().sort((a, b) => Math.abs(dk(b)) - Math.abs(dk(a)) || V[a].nombre.localeCompare(V[b].nombre));
    for (const l of orden) {
      const { antes: a, despues: d } = reInd.por[l], v = V[l];
      const da = a.desvio.kilos, dd = d.desvio.kilos;
      const clase = da == null || dd == null || Math.abs(dd) === Math.abs(da) ? "" : Math.abs(dd) < Math.abs(da) ? "mejora" : "empeora";
      const div = document.createElement("div");
      div.className = "carga" + (reVendedor === l ? " activa" : "");
      div.innerHTML = `<div class="carga-cab"><span class="sw" style="background:${v.color}"></span>` +
        `<span class="nombre">${esc(v.nombre)}</span><small>${tipoCorto(v.tipo)}</small></div>` +
        `<table class="cuenta"><tr><th></th><th>antes</th><th>después</th><th>cambio</th></tr>` +
        filaCuenta("clientes", a.n, d.n, fmtN) + filaCuenta("kg 12m", a.kilos, d.kilos, fmtKg) +
        filaCuenta("visitas", a.visitas, d.visitas, fmtN) + `</table>` +
        `<div class="re-ind"><span>Desvío vs promedio ${tipoCorto(v.tipo)} (kg)</span><b>${fmtPct(da)} → <span class="${clase}">${fmtPct(dd)}</span></b></div>` +
        `<div class="re-ind"><span>Dispersión</span><b>${fmtKm(a.dispersion_km)} → ${fmtKm(d.dispersion_km)}</b></div>` +
        (d.grupos > a.grupos ? `<div class="nota alerta">Cartera partida en ${d.grupos} grupos</div>` : "");
      div.onclick = () => { reVendedor = reVendedor === l ? null : l; panelReestructura(); dibujar(sucursalActual, false); };
      cont.appendChild(div);
    }
    const lista = document.getElementById("re-movs-lista");
    lista.innerHTML = "";
    for (const o of porSuc.get(sucursalActual) || []) {
      const mv = escn.movimientos.get(o.cliente);
      if (!mv) continue;
      const fila = document.createElement("div");
      fila.className = "re-mov";
      fila.innerHTML = `<span><b>${esc(o.nombre)}</b><br><small>${esc(V[o.legajo].nombre)} → ${esc(V[mv.destino].nombre)} · ${mv.como}</small></span>`;
      const x = document.createElement("button");
      x.type = "button";
      x.className = "chip-x";
      x.textContent = "×";
      x.setAttribute("aria-label", `Deshacer el movimiento de ${o.nombre}`);
      x.onclick = () => { RE.quitar(escn, o.cliente); refrescarReestructura(false); };
      fila.appendChild(x);
      lista.appendChild(fila);
    }
  }
  const claveGuardado = (suc) => "gdt-reestructura:" + suc;
  function guardarEscenario(suc) {
    try {
      const escn = escDe(suc);
      if (!escn.movimientos.size) localStorage.removeItem(claveGuardado(suc));
      else localStorage.setItem(claveGuardado(suc), JSON.stringify(RE.paraGuardar(escn, porSuc.get(suc) || [], DATOS.generado)));
    } catch (err) { /* sin almacenamiento (ventana privada, archivo bloqueado): la herramienta sigue sin memoria */ }
  }
  function mostrarAvisos(lista) {
    const el = document.getElementById("re-avisos");
    el.hidden = !lista.length;
    el.innerHTML = lista.length ? `No se aplicaron ${fmtN(lista.length)} movimientos:<br>` +
      lista.slice(0, 10).map(esc).join("<br>") + (lista.length > 10 ? `<br>y ${fmtN(lista.length - 10)} más` : "") : "";
  }
  // Escenario guardado en esta compu: con los mismos datos se aplica solo; con datos nuevos, se pregunta.
  function restaurarEscenario(suc) {
    if (restaurados.has(suc)) return;
    restaurados.add(suc);
    let g = null;
    try { g = JSON.parse(localStorage.getItem(claveGuardado(suc)) || "null"); } catch (err) { return; }
    if (!g || !Array.isArray(g.movimientos) || !g.movimientos.length) return;
    if (g.generado !== DATOS.generado &&
        !confirm(`Hay una reestructura de ${suc} guardada con datos del ${g.generado}. ¿Aplicarla a los datos actuales?`)) return;
    const r = RE.desdeGuardado(g, porSuc.get(suc) || [], suc);
    RE.aplicar(escDe(suc), porSuc.get(suc) || [], r.movimientos);
    mostrarAvisos(r.avisos);
  }
  function refrescarReestructura(encuadrar) {
    const escn = escDe(sucursalActual);
    reInd = escn.movimientos.size ? RE.indicadores(porSuc.get(sucursalActual) || [], V, escn, cfg) : null;
    if (reVendedor && !(reInd && reInd.afectados.includes(reVendedor))) reVendedor = null;
    guardarEscenario(sucursalActual);
    panelReestructura();
    dibujar(sucursalActual, encuadrar);
  }
  document.getElementById("re-descartar").addEventListener("click", () => {
    const n = escDe(sucursalActual).movimientos.size;
    if (!n || !confirm(`Se descartan ${fmtN(n)} movimientos de ${sucursalActual}. ¿Continuar?`)) return;
    escenarios.set(sucursalActual, RE.nuevoEscenario(sucursalActual));
    mostrarAvisos([]);
    refrescarReestructura(false);
  });
```

(e) En `GDT_PRUEBAS`, agregar:

```js
                         reest: () => ({ escenario: escDe(sucursalActual), ind: reInd, enReestructura }),
                         abrirMover: (cliente) => { const m = reMarc.get(cliente); if (m) m.openPopup(); return !!m; },
```

(f) En `cambiarSucursal(suc)`, después de `invalidar();` y antes de `dibujar(suc);`, cambiar así: se quita `dibujar(suc);` y en su lugar va:

```js
    reVendedor = null;
    mostrarAvisos([]);
    sucursalActual = suc;
    if (enReestructura) restaurarEscenario(suc);
    refrescarReestructura(true);
```

(`refrescarReestructura` ya llama a `dibujar(suc, true)`.)

(g) En `mapa.on("click", (e) => {`, al principio del handler:

```js
    if (dibujando) return;          // lo maneja el dibujo del área (Task 7)
    if (enReestructura) return;     // en Reestructura el clic en el mapa vacío no simula
```

(h) En `activarPestana(t)`, después del `for`:

```js
    const ahora = t.dataset.panel === "sec-reest";
    if (ahora !== enReestructura) {
      enReestructura = ahora;
      if (marcador) { marcador.remove(); marcador = null; }
      if (ahora) restaurarEscenario(sucursalActual);
      refrescarReestructura(false);
    }
```

`marcador` está declarado con `let marcador = null;` antes de `mapa.on("click")`, más arriba que `activarPestana`, así que ya está en scope.

- [ ] **Step 6: Correr los tests**

Run: `python -m pytest -q`
Expected: todos PASS (incluido `test_script_de_la_plantilla_es_js_valido`).

- [ ] **Step 7: Probar en el navegador**

Run: `python generar_mapa.py --sin-grilla`. Con Playwright, abrir `file:///C:/Users/fbontje/Desktop/Claude/GDT/mapa.html`, ir a la pestaña Reestructura y seguir estos pasos:
1. Con `GDT_PRUEBAS.abrirMover("<código de un cliente de Rosario>")`, abrir el popup y tocar otro vendedor.
2. Ver que el cliente queda con borde punteado y el color del nuevo, que aparecen dos tarjetas con antes → después y que la zona de los dos se ve punteada.
3. Recargar la página, volver a la pestaña y ver que el movimiento sigue.
4. Ir a la pestaña Reemplazos y ver que el mapa vuelve a la cartera original.
5. Tocar "Descartar escenario" y confirmar.

Expected: sin errores en `browser_console_messages`. Sacar una captura (`browser_take_screenshot`) para revisar cómo se ve.

- [ ] **Step 8: Commit**

```bash
git add gdt/mapa.py generar_mapa.py static/plantilla.html tests/test_mapa.py
git commit -m "feat(mapa): pestaña Reestructura con clic para mover, tablero antes/después y memoria

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Reestructura — dibujar área, zona entera y CSV

**Files:**
- Modify: `static/plantilla.html`
- Test: `tests/test_mapa.py`

**Interfaces:**
- Consumes: de la Task 6, `escDe`, `refrescarReestructura`, `opcionesDestino`, `moverA`, `mostrarAvisos`, `porSuc`, `dibujando`, `enReestructura` y `legajosDe`. De los módulos, `RE.puntoEnPoligono`, `RE.titularVigente`, `RE.escenarioCSV`, `RE.nombreArchivo`, `RE.leerEscenarioCSV` y `RE.aplicar`.
- Produces: el helper `descargarTexto(texto, nombre)`, que también usa el botón de reemplazos.

- [ ] **Step 1: Escribir el test que falla**

```python
def test_reestructura_tiene_area_zona_y_csv():
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    for id_ in ["re-area", "re-area-panel", "re-zona-btn", "re-zona-panel", "re-zona-buscar", "re-zona-lista",
                "re-zona-dest", "re-zona-mover", "re-descargar", "re-cargar", "re-archivo"]:
        assert f'id="{id_}"' in plantilla
    for f in ["puntoEnPoligono", "escenarioCSV", "leerEscenarioCSV", "nombreArchivo", "aplicar"]:
        assert f"RE.{f}(" in plantilla
    assert "doubleClickZoom.disable()" in plantilla and "descargarTexto(" in plantilla
```

- [ ] **Step 2: Correr y ver que falla**

Run: `python -m pytest tests/test_mapa.py::test_reestructura_tiene_area_zona_y_csv -q`
Expected: FAIL.

- [ ] **Step 3: Implementar el HTML**

Reemplazar `<div id="re-herramientas"></div>` por:

```html
        <div class="acciones"><button type="button" id="re-area" class="btn">Dibujar área</button><button type="button" id="re-zona-btn" class="btn">Zona entera</button></div>
        <div id="re-area-panel" class="re-bloque" hidden></div>
        <div id="re-zona-panel" class="re-bloque" hidden>
          <label class="campo" for="re-zona-buscar">Zona</label>
          <input type="search" id="re-zona-buscar" placeholder="Buscar por código, vendedor o ciudad">
          <div id="re-zona-lista" class="lista-v"></div>
          <label class="campo" for="re-zona-dest">Pasar a</label>
          <select id="re-zona-dest"></select>
          <div class="acciones"><button type="button" id="re-zona-mover" class="btn primario" disabled>Mover</button><button type="button" id="re-zona-cancelar" class="btn">Cancelar</button></div>
        </div>
        <div class="acciones"><button type="button" id="re-descargar" class="btn" disabled>Descargar CSV</button><button type="button" id="re-cargar" class="btn">Cargar CSV</button></div>
        <input type="file" id="re-archivo" accept=".csv,text/csv" hidden>
```

CSS (junto al de la reestructura):

```css
  .re-bloque { margin-top: 10px; padding: 8px 10px 10px; border: 1px solid var(--peri); border-radius: 8px; background: var(--peri-suave); }
  .re-bloque[hidden] { display: none; }
  .re-bloque .lista-v { background: var(--sup); }
  .lista-v .fila.elegida { background: var(--amarillo-suave); font-weight: 600; }
```

- [ ] **Step 4: Implementar el script**

(a) Helper de descarga. Debajo de `mostrarAvisos`:

```js
  function descargarTexto(texto, nombre) {
    const blob = new Blob([texto], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = nombre;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
```

y el handler de `r-descargar` queda así:

```js
  document.getElementById("r-descargar").addEventListener("click", () => {
    if (!reemp) return;
    descargarTexto(GDT_REEMPLAZOS.filasCSV(reemp.filas), GDT_REEMPLAZOS.nombreArchivo(reemp.sucursal, new Date()));
  });
```

(b) Área:

```js
  let areaCapa = null;   // línea o polígono del área en el mapa
  function cancelarArea() {
    const habia = dibujando !== null;
    dibujando = null;
    if (areaCapa) { areaCapa.remove(); areaCapa = null; }
    mapa.doubleClickZoom.enable();
    mapa.getContainer().style.cursor = "";
    document.getElementById("re-area").textContent = "Dibujar área";
    const panel = document.getElementById("re-area-panel");
    panel.hidden = true;
    panel.innerHTML = "";
    if (habia) dibujar(sucursalActual, false);   // devuelve el clic a los clientes
  }
  function empezarArea() {
    cancelarArea();
    document.getElementById("re-zona-panel").hidden = true;
    dibujando = [];
    mapa.doubleClickZoom.disable();
    mapa.getContainer().style.cursor = "crosshair";
    document.getElementById("re-area").textContent = "Cancelar área";
    const panel = document.getElementById("re-area-panel");
    panel.hidden = false;
    panel.innerHTML = `<p class="ayuda" style="margin:0">Tocá el mapa para marcar los vértices y hacé doble clic para cerrar el área. Esc cancela.</p>`;
    dibujar(sucursalActual, false);   // los clientes dejan de tomar el clic mientras se dibuja
  }
  function agregarVertice(ll) {
    const u = dibujando[dibujando.length - 1];
    if (u && u.lat === ll.lat && u.lng === ll.lng) return;   // el doble clic manda dos clics en el mismo punto
    dibujando.push(ll);
    if (areaCapa) areaCapa.remove();
    areaCapa = L.polyline(dibujando, { color: "#0D1F6B", weight: 2, dashArray: "6 4", interactive: false }).addTo(mapa);
  }
  function cerrarArea() {
    if (!dibujando || dibujando.length < 3) return;
    const anillo = dibujando.map((p) => [p.lat, p.lng]);
    const vertices = dibujando;
    dibujando = null;
    mapa.doubleClickZoom.enable();
    mapa.getContainer().style.cursor = "";
    if (areaCapa) areaCapa.remove();
    areaCapa = L.polygon(vertices, { color: "#0D1F6B", weight: 2, dashArray: "6 4", fillColor: "#FFD400", fillOpacity: 0.12, interactive: false }).addTo(mapa);
    document.getElementById("re-area").textContent = "Dibujar área";
    // Solo los clientes que se ven (pasan los filtros y no están ocultos), con su titular vigente.
    const escn = escDe(sucursalActual), cli = DATOS.clientes[sucursalActual] || [], objs = porSuc.get(sucursalActual) || [];
    const adentro = [];
    for (let i = 0; i < cli.length; i++) {
      const t = RE.titularVigente(escn, objs[i]);
      if (ocultos.has(t) || !F.clientePasa(filtros, cli[i], V[t])) continue;
      if (RE.puntoEnPoligono(cli[i][0], cli[i][1], anillo)) adentro.push(objs[i]);
    }
    panelArea(adentro);
    dibujar(sucursalActual, false);
  }
  function panelArea(adentro) {
    const panel = document.getElementById("re-area-panel"), escn = escDe(sucursalActual);
    const cuenta = new Map();
    for (const o of adentro) { const t = RE.titularVigente(escn, o); cuenta.set(t, (cuenta.get(t) || 0) + 1); }
    if (!adentro.length) {
      panel.innerHTML = `<p class="ayuda" style="margin:0">No hay clientes visibles adentro del área.</p>` +
        `<div class="acciones"><button type="button" class="btn" id="re-area-cancelar">Cerrar</button></div>`;
      panel.querySelector("#re-area-cancelar").onclick = cancelarArea;
      return;
    }
    panel.innerHTML = `<div class="campo" style="margin-top:0">${fmtN(adentro.length)} clientes adentro</div>` +
      `<p class="ayuda" style="margin:0 0 4px">Tomarlos de:</p><div class="lista-v" id="re-area-origen"></div>` +
      `<label class="campo" for="re-area-dest">Pasar a</label><select id="re-area-dest"></select>` +
      `<div class="acciones"><button type="button" class="btn primario" id="re-area-mover">Mover</button><button type="button" class="btn" id="re-area-cancelar">Cancelar</button></div>`;
    const marcados = new Set(cuenta.keys());
    const origen = panel.querySelector("#re-area-origen");
    for (const [l, n] of [...cuenta].sort((a, b) => V[a[0]].nombre.localeCompare(V[b[0]].nombre))) {
      const lab = document.createElement("label");
      lab.className = "fila";
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.checked = true;
      cb.onchange = () => { cb.checked ? marcados.add(l) : marcados.delete(l); };
      const nota = document.createElement("small");
      nota.textContent = fmtN(n);
      lab.append(cb, Object.assign(document.createElement("span"), { innerHTML: `<span class="sw" style="background:${V[l].color}"></span>${esc(V[l].nombre)}` }), nota);
      origen.appendChild(lab);
    }
    opcionesDestino(panel.querySelector("#re-area-dest"));
    panel.querySelector("#re-area-cancelar").onclick = cancelarArea;
    panel.querySelector("#re-area-mover").onclick = () => {
      const destino = panel.querySelector("#re-area-dest").value;
      const codigos = adentro.filter((o) => marcados.has(RE.titularVigente(escn, o))).map((o) => o.cliente);
      cancelarArea();
      moverA(codigos, destino, "area");
    };
  }
  document.getElementById("re-area").addEventListener("click", () => (dibujando ? cancelarArea() : empezarArea()));
  mapa.on("click", (e) => { if (dibujando) agregarVertice(e.latlng); });
  mapa.on("dblclick", () => { if (dibujando) cerrarArea(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && dibujando) cancelarArea(); });
```

(c) Zona entera:

```js
  let zonaElegida = null;
  function listaZonas() {
    const cont = document.getElementById("re-zona-lista");
    const q = document.getElementById("re-zona-buscar").value.trim().toUpperCase();
    // Zona -> clientes, titular original más frecuente y ciudad más frecuente.
    const zonas = new Map();
    for (const o of porSuc.get(sucursalActual) || []) {
      if (!o.zona) continue;
      if (!zonas.has(o.zona)) zonas.set(o.zona, { n: 0, tit: new Map(), ciu: new Map() });
      const z = zonas.get(o.zona);
      z.n++;
      z.tit.set(o.legajo, (z.tit.get(o.legajo) || 0) + 1);
      z.ciu.set(o.ciudad, (z.ciu.get(o.ciudad) || 0) + 1);
    }
    const masFrecuente = (m) => [...m].sort((a, b) => b[1] - a[1])[0][0];
    cont.innerHTML = "";
    for (const [zona, z] of [...zonas].sort((a, b) => (a[0] < b[0] ? -1 : 1))) {
      const tit = V[masFrecuente(z.tit)].nombre, ciu = masFrecuente(z.ciu);
      if (q && ![zona, tit, ciu].some((x) => String(x).toUpperCase().includes(q))) continue;
      const fila = document.createElement("div");
      fila.className = "fila" + (zonaElegida === zona ? " elegida" : "");
      fila.innerHTML = `${esc(zona)} · ${esc(tit)}<small>${esc(titulo(ciu))} · ${fmtN(z.n)}</small>`;
      fila.onclick = () => { zonaElegida = zona; document.getElementById("re-zona-mover").disabled = false; listaZonas(); };
      cont.appendChild(fila);
    }
    if (!cont.children.length) cont.innerHTML = `<div class="vacio">${q ? "Ninguna zona coincide." : "No hay zonas en esta sucursal."}</div>`;
  }
  function cerrarZona() {
    zonaElegida = null;
    document.getElementById("re-zona-panel").hidden = true;
    document.getElementById("re-zona-mover").disabled = true;
    document.getElementById("re-zona-buscar").value = "";
  }
  document.getElementById("re-zona-btn").addEventListener("click", () => {
    const panel = document.getElementById("re-zona-panel");
    if (!panel.hidden) { cerrarZona(); return; }
    cancelarArea();
    panel.hidden = false;
    opcionesDestino(document.getElementById("re-zona-dest"));
    listaZonas();
    document.getElementById("re-zona-buscar").focus();
  });
  document.getElementById("re-zona-buscar").addEventListener("input", listaZonas);
  document.getElementById("re-zona-cancelar").addEventListener("click", cerrarZona);
  document.getElementById("re-zona-mover").addEventListener("click", () => {
    if (!zonaElegida) return;
    const destino = document.getElementById("re-zona-dest").value;
    const codigos = (porSuc.get(sucursalActual) || []).filter((o) => o.zona === zonaElegida).map((o) => o.cliente);
    cerrarZona();
    moverA(codigos, destino, "zona");
  });
```

(d) CSV:

```js
  document.getElementById("re-descargar").addEventListener("click", () => {
    const escn = escDe(sucursalActual);
    if (!escn.movimientos.size) return;
    descargarTexto(RE.escenarioCSV(escn, porSuc.get(sucursalActual) || [], V), RE.nombreArchivo(sucursalActual, new Date()));
  });
  document.getElementById("re-cargar").addEventListener("click", () => document.getElementById("re-archivo").click());
  document.getElementById("re-archivo").addEventListener("change", (e) => {
    const archivo = e.target.files[0];
    e.target.value = "";   // así se puede volver a cargar el mismo archivo
    if (!archivo) return;
    const lector = new FileReader();
    lector.onload = () => {
      const suc = sucursalActual, lista = porSuc.get(suc) || [];
      let r;
      try { r = RE.leerEscenarioCSV(String(lector.result), lista, suc); }
      catch (err) { alert(`No se pudo leer ${archivo.name}: ${err.message}.`); return; }
      const actual = escDe(suc).movimientos.size;
      if (actual && !confirm(`Ya hay ${fmtN(actual)} movimientos en ${suc}. Cargar el archivo los reemplaza. ¿Continuar?`)) return;
      escenarios.set(suc, RE.nuevoEscenario(suc));
      RE.aplicar(escDe(suc), lista, r.movimientos);
      mostrarAvisos(r.avisos);
      refrescarReestructura(false);
    };
    lector.readAsText(archivo, "utf-8");
  });
```

(e) Cuando se cambia de sucursal o de pestaña, el área y la zona se cierran. En `cambiarSucursal`, antes de `reVendedor = null;`:

```js
    cancelarArea();
    cerrarZona();
```

En `activarPestana`, dentro de `if (ahora !== enReestructura) {`, al principio:

```js
      cancelarArea();
      cerrarZona();
```

Como `cancelarArea` y `cerrarZona` son declaraciones de función, ya existen aunque se definan más abajo en el script. `activarPestana` y `cambiarSucursal` recién se ejecutan cuando el script terminó de cargar.

- [ ] **Step 5: Correr los tests**

Run: `python -m pytest -q`
Expected: todos PASS.

- [ ] **Step 6: Probar en el navegador**

Run: `python generar_mapa.py --sin-grilla`. Con Playwright, en la pestaña Reestructura de Rosario, seguir estos pasos:
1. Tocar "Dibujar área", hacer 4 clics en el mapa sobre un barrio y un doble clic. Ver que el panel dice "N clientes adentro" con casilleros por vendedor.
2. Elegir un destino y tocar Mover. Ver que el tablero se actualiza.
3. Tocar "Zona entera", buscar una zona, elegirla, poner un destino y tocar Mover.
4. Descargar el CSV y ver que el nombre es `reestructura_Rosario_<fecha>.csv`.
5. Descartar el escenario, cargar el CSV descargado y ver que vuelven los mismos movimientos.
6. Apretar Esc mientras se dibuja un área y ver que se cancela.

Expected: sin errores de consola. Sacar una captura del tablero.

- [ ] **Step 7: Commit**

```bash
git add static/plantilla.html tests/test_mapa.py
git commit -m "feat(mapa): reestructura por área dibujada, zona entera y CSV de ida y vuelta

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: README y verificación final

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Documentar**

En `README.md`:

1. **"Cómo usar el mapa":** la frase sobre las pestañas pasa a decir que el panel tiene cuatro: Reemplazos (la del inicio), Capas, Reestructura y Simular.
2. **"Cómo armar reemplazos":** en el paso 2, mencionar el **Criterio de reparto**. Agregar después de "Cómo se elige el reemplazo, en criollo" una subsección nueva:

```markdown
### Criterios de reparto

Debajo del tope se elige cómo repartir:

- **Cercanía** (el de siempre): cada cliente va al vendedor con más clientes cerca.
- **Parejo en clientes / kilos / visitas**: todos reciben más o menos lo mismo en esa medida. Se reparten primero los clientes más grandes y cada uno va al que menos recibió hasta ese momento (si empatan, al más cercano).
- **Mismo % de aumento**: todos suben el mismo % sobre su cartera de hoy (el que tiene el doble recibe el doble). Se elige si se mide en clientes, kilos o visitas.
- **Nivelar carteras**: el que tiene la cartera más chica recibe primero, para que las carteras finales queden parejas. También se elige la medida.

Con cualquier criterio que no sea Cercanía aparece el **Radio máximo** (5 km por defecto): solo compiten los vendedores con algún cliente a esa distancia o menos. Si no hay nadie con cupo en el radio, el cliente va al vendedor más cercano y queda REVISAR. La regla HORECA no cambia: si el ausente es HORECA, primero se reparte entre los HORECA de su ciudad (a esos no se les aplica el radio). El CSV suma la columna **criterio**.
```

3. Una sección nueva, **"Cómo reestructurar zonas"**, después de la de reemplazos:

```markdown
## Cómo reestructurar zonas

En la pestaña **Reestructura** se arma un escenario de cambios de cartera sin tocar la base: qué clientes pasarían de un vendedor a otro de la misma sucursal y cómo quedaría cada uno.

- **Mover un cliente**: tocalo en el mapa y elegí el nuevo vendedor en la lista (ordenada por cercanía). Un ⚠ avisa si el cambio mezcla minorista y HORECA o si ese vendedor no tiene clientes a menos de 5 km. Volver a elegir al titular original deshace el movimiento.
- **Dibujar área**: marcá los vértices con clics y cerrá con doble clic (Esc cancela). Se toman los clientes visibles de adentro (respetando los filtros); podés destildar de qué vendedores tomarlos y elegir a quién pasarlos.
- **Zona entera**: buscá una zona de ventas y pasala completa a otro vendedor.

El mapa pinta cada cliente con su vendedor nuevo (los movidos con borde punteado) y redibuja en vivo, punteadas, las zonas de los vendedores afectados. Esas zonas son aproximadas (un contorno convexo por grupo de clientes, un poco más grande que el del mapa). La grilla de dominio no se recalcula y queda apagada mientras haya movimientos.

El tablero muestra los totales del escenario y una tarjeta por vendedor afectado: clientes, kilos 12m y visitas **antes → después** con su cambio; el **desvío** de sus kilos contra el promedio de los vendedores de su mismo tipo en la sucursal (verde si se acerca al promedio, ámbar si se aleja); la **dispersión** (distancia promedio de sus clientes al centro de su cartera); y un aviso si la cartera queda **partida** en más grupos que antes. Tocar una tarjeta resalta a ese vendedor. La lista **Movimientos** permite deshacer movimientos sueltos, y **Descartar escenario** los borra todos.

**Guardar y retomar:**
- El escenario se recuerda solo en esa computadora y ese navegador, uno por sucursal. Si el mapa se regeneró con datos nuevos, al abrir la pestaña pregunta antes de aplicarlo.
- **Descargar CSV** baja `reestructura_<sucursal>_<fecha>.csv` (separado por `;`, para Excel) con columnas cliente, nombre, calle, ciudad, zona, kilos_ult12m, frec_visita, legajo_origen, vendedor_origen, legajo_destino, vendedor_destino y como (clic, área o zona).
- **Cargar CSV** retoma ese archivo, aunque Excel les haya borrado los ceros a los códigos. Avisa y saltea los clientes que ya no están, los que cambiaron de titular en la base y los destinos que no son de la sucursal.

Reemplazos y Reestructura son independientes: Reemplazos siempre calcula sobre la cartera original.
```

4. **"Cómo correr los tests":** actualizar el número de tests con el que dé `python -m pytest -q` y sumar "criterios de reparto y reestructura" a la lista de lo que cubren.
5. **"Limitaciones":** la última viñeta pasa a decir: "Entre Plaza, Campaña y Especial, el asignador de negocios nuevos decide solo por cercanía; los criterios parejos existen solo en Reemplazos."

- [ ] **Step 2: Verificación completa**

Run: `python -m pytest -q`
Expected: todos PASS. Anotar el número y ponerlo en el README.

Run: `python generar_mapa.py --sin-grilla` y abrir `mapa.html` con Playwright. Recorrer una vez las tres funciones (criterio parejo, mover por clic y área). Expected: sin errores de consola.

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: criterios de reparto y reestructura de zonas

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

- [ ] **Step 4: Regenerar el mapa completo (con grilla)**

Run (en segundo plano, ~10 a 18 min): `python -u generar_mapa.py`
Expected: termina con `-> mapa.html (… MB, … s)`.
