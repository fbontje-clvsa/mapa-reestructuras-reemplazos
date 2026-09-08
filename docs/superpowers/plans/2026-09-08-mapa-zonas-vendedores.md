# Mapa y asignador de zonas de vendedores — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Construir `mapa.html` (zonas aproximadas por vendedor + clic para asignar) y `asignar.py` (asignación masiva de negocios nuevos a un legajo de vendedor) a partir de `base_clientes.csv` y `zonas_vendedores.csv`.

**Architecture:** Un paquete Python `gdt/` carga y limpia los datos, implementa la regla de asignación (kNN ponderado + prioridad HORECA por radio) y genera polígonos por vendedor y una grilla hexagonal de dominio. `gdt/mapa.py` embebe todo en un HTML autónomo con Leaflet; la misma regla de asignación está reimplementada en `static/asignador.js` para el clic en el mapa, y una prueba de paridad (Node) garantiza que ambas dan el mismo legajo.

**Tech Stack:** Python 3.12, pandas, numpy, scipy (cKDTree), shapely 2 (concave_hull), pytest. Leaflet 1.9 desde CDN (cdnjs). Node 24 solo para la prueba de paridad.

**Spec:** `docs/superpowers/specs/2026-09-08-mapa-zonas-vendedores-design.md`

## Global Constraints

- Los CSV de entrada están en `latin-1`; nunca se modifican.
- Coordenadas válidas: lat en `[-56, -21]`, lon en `[-74, -53]`.
- Tipos asignables: `MINORISTA PLAZA`, `MINORISTA CAMPA`, `ESPECIAL`. `HORECA` solo en la regla de bares. `DIRECTO`, `EJEC DE CUENTAS` y vacío se excluyen.
- Config por defecto: `radio_horeca_m=1500`, `k_vecinos=15`, `umbral_revisar_m=5000`, `suavizado_m=50`, `eps_agrupamiento_m=3000`, `hex_m=500`.
- Peso de un vecino: `1 / (dist_m + suavizado_m)`.
- Salida CSV: separador `;`, codificación `utf-8-sig` (abre bien en Excel en español).
- Los CSV de salida y `mapa.html` se generan en la raíz de `GDT/`.
- El join clientes→zonas es `zona_ventas == NOMBRE_ZONA`; el legajo se toma SIEMPRE de la tabla de zonas.
- Todos los comandos se corren desde `C:\Users\fbontje\Desktop\Claude\GDT` con `python` (3.12) y `python -m pytest`.

---

## Estructura de archivos

| Archivo | Responsabilidad |
|---|---|
| `config.json` | Parámetros numéricos de la regla y del mapa |
| `rubros.csv` | Tabla editable `rubro;es_horeca` |
| `gdt/__init__.py` | Paquete |
| `gdt/datos.py` | Carga, limpieza de coordenadas, join con zonas, carga de config y rubros |
| `gdt/geo.py` | Haversine, proyección local a metros, conversión lat/lon ↔ vector unitario |
| `gdt/asignador.py` | Clase `Asignador`: regla de asignación y lote |
| `gdt/zonas.py` | Agrupamiento por cercanía, polígonos cóncavos por vendedor, grilla de dominio |
| `gdt/mapa.py` | Arma el JSON de datos y renderiza `static/plantilla.html` → `mapa.html` |
| `static/asignador.js` | Regla de asignación en JS (navegador y Node) |
| `static/plantilla.html` | Leaflet + UI; placeholders `__DATOS__` y `__ASIGNADOR_JS__` |
| `asignar.py` | CLI de asignación masiva |
| `generar_mapa.py` | CLI que genera `mapa.html` |
| `tests/conftest.py` | Fixtures sintéticas |
| `tests/test_*.py` | Pruebas por módulo |

---

### Task 1: Scaffold del proyecto, config y rubros

**Files:**
- Create: `.gitignore`, `config.json`, `rubros.csv`, `gdt/__init__.py`, `tests/__init__.py`, `tests/conftest.py`, `tests/test_config.py`

**Interfaces:**
- Produces: `config.json` con las claves exactas `radio_horeca_m`, `k_vecinos`, `umbral_revisar_m`, `suavizado_m`, `eps_agrupamiento_m`, `hex_m`. `rubros.csv` con encabezado `rubro;es_horeca`.

- [ ] **Step 1: Inicializar git e ignorar datos pesados**

```bash
git init
```

`.gitignore`:
```
base_clientes.csv
zonas_vendedores.csv
*_asignados.csv
mapa.html
__pycache__/
.pytest_cache/
*.pyc
```

- [ ] **Step 2: Crear `config.json`**

```json
{
  "radio_horeca_m": 1500,
  "k_vecinos": 15,
  "umbral_revisar_m": 5000,
  "suavizado_m": 50,
  "eps_agrupamiento_m": 3000,
  "hex_m": 500
}
```

- [ ] **Step 3: Crear `rubros.csv`** (utf-8-sig, separador `;`)

```
rubro;es_horeca
bar;SI
cafe;SI
café;SI
cafeteria;SI
cafetería;SI
restaurante;SI
restaurant;SI
pizzeria;SI
pizzería;SI
heladeria;SI
heladería;SI
confiteria;SI
confitería;SI
cerveceria;SI
cervecería;SI
pub;SI
parrilla;SI
comedor;SI
cantina;SI
hotel;SI
hostel;SI
resto bar;SI
bar de tapas;SI
casa de te;SI
casa de té;SI
panaderia;NO
panadería;NO
rotiseria;NO
rotisería;NO
kiosco;NO
kiosko;NO
maxikiosco;NO
almacen;NO
almacén;NO
despensa;NO
minimercado;NO
autoservicio;NO
supermercado;NO
mercado;NO
dietetica;NO
dietética;NO
farmacia;NO
verduleria;NO
verdulería;NO
carniceria;NO
carnicería;NO
fiambreria;NO
fiambrería;NO
mayorista;NO
distribuidora;NO
estacion de servicio;NO
estación de servicio;NO
oficina;NO
escuela;NO
club;NO
hospital;NO
clinica;NO
clínica;NO
```

- [ ] **Step 4: Escribir la prueba de config**

`tests/__init__.py` vacío. `tests/test_config.py`:
```python
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

def test_config_tiene_claves():
    cfg = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
    assert set(cfg) == {"radio_horeca_m", "k_vecinos", "umbral_revisar_m",
                        "suavizado_m", "eps_agrupamiento_m", "hex_m"}
    assert cfg["radio_horeca_m"] == 1500 and cfg["k_vecinos"] == 15

def test_rubros_encabezado():
    primera = (RAIZ / "rubros.csv").read_text(encoding="utf-8-sig").splitlines()[0]
    assert primera == "rubro;es_horeca"
```

- [ ] **Step 5: Crear `gdt/__init__.py`** (vacío) y `tests/conftest.py` con la fixture sintética que usan las tareas siguientes:

```python
import pandas as pd
import pytest

# Ciudad ficticia centrada en (-32.95, -60.65) ~ Rosario. 0.001° lat ≈ 111 m; 0.001° lon ≈ 93 m.
def _fila(cli, lat, lon, legajo, vendedor, tipo, zona, tipo_cliente="TRADICIONAL", suc="Rosario"):
    return dict(cliente=cli, nombre=f"CLI {cli}", tipo_cliente=tipo_cliente, lat=lat, lon=lon,
                zona=zona, legajo=legajo, vendedor=vendedor, tipo=tipo, sucursal=suc)

@pytest.fixture
def clientes_sinteticos():
    filas = []
    # Vendedor PLAZA "P1" con 10 clientes alrededor de (-32.950, -60.650)
    for i in range(10):
        filas.append(_fila(f"P{i}", -32.950 + i * 0.0003, -60.650 + (i % 3) * 0.0003,
                           "0001", "PLAZA UNO", "MINORISTA PLAZA", "Z-P1"))
    # Vendedor CAMPA "C1" con 10 clientes 1.1 km al este (-60.638)
    for i in range(10):
        filas.append(_fila(f"C{i}", -32.950 + i * 0.0003, -60.638 + (i % 3) * 0.0003,
                           "0002", "CAMPA UNO", "MINORISTA CAMPA", "Z-C1"))
    # Vendedor HORECA "H1" con 5 bares cerca de P1 (a ~300 m)
    for i in range(5):
        filas.append(_fila(f"H{i}", -32.9527 + i * 0.0002, -60.650, "0009", "HORECA UNO",
                           "HORECA", "Z-H1", tipo_cliente="BAR PUBLICO"))
    # Un cliente DIRECTO pegado a P1 que NO debe votar
    filas.append(_fila("D0", -32.9500, -60.6500, "0099", "DIRECTO", "DIRECTO", "Z-D"))
    return pd.DataFrame(filas)

@pytest.fixture
def config():
    return {"radio_horeca_m": 1500, "k_vecinos": 15, "umbral_revisar_m": 5000,
            "suavizado_m": 50, "eps_agrupamiento_m": 3000, "hex_m": 500}

@pytest.fixture
def rubros():
    return {"bar": True, "restaurante": True, "kiosco": False, "almacen": False}
```

- [ ] **Step 6: Correr y confirmar que pasa**

Run: `python -m pytest tests/test_config.py -v`
Expected: 2 PASS

- [ ] **Step 7: Commit**

```bash
git add .gitignore config.json rubros.csv gdt/__init__.py tests/
git commit -m "chore: scaffold, config y tabla de rubros"
```

---

### Task 2: `gdt/geo.py` — utilidades geométricas

**Files:**
- Create: `gdt/geo.py`, `tests/test_geo.py`

**Interfaces:**
- Produces:
  - `haversine_m(lat1, lon1, lat2, lon2) -> float | np.ndarray` (acepta escalares o arrays numpy; metros)
  - `a_unitario(lat, lon) -> np.ndarray` de forma `(n, 3)` (vectores unitarios sobre esfera de radio 1)
  - `cuerda_a_arco_m(cuerda) -> np.ndarray` (convierte distancia euclídea entre unitarios a metros de gran círculo)
  - `arco_a_cuerda(metros) -> float`
  - `Proyector(lat0, lon0)` con `.a_metros(lat, lon) -> (x, y)` y `.a_grados(x, y) -> (lat, lon)`; equirectangular local
  - `RADIO_TIERRA_M = 6371000.0`

- [ ] **Step 1: Prueba**

```python
import numpy as np
from gdt.geo import haversine_m, a_unitario, cuerda_a_arco_m, arco_a_cuerda, Proyector, RADIO_TIERRA_M

def test_haversine_un_grado_lat():
    d = haversine_m(-32.0, -60.0, -33.0, -60.0)
    assert abs(d - 111195) < 50

def test_haversine_vectorizado():
    d = haversine_m(-32.0, -60.0, np.array([-32.0, -33.0]), np.array([-60.0, -60.0]))
    assert d.shape == (2,) and d[0] == 0

def test_cuerda_arco_ida_y_vuelta():
    u = a_unitario(np.array([-32.0, -33.0]), np.array([-60.0, -60.0]))
    cuerda = np.linalg.norm(u[0] - u[1])
    assert abs(cuerda_a_arco_m(cuerda) - haversine_m(-32.0, -60.0, -33.0, -60.0)) < 1e-3
    assert abs(arco_a_cuerda(cuerda_a_arco_m(cuerda)) - cuerda) < 1e-12

def test_proyector_ida_y_vuelta():
    p = Proyector(-32.95, -60.65)
    x, y = p.a_metros(-32.96, -60.64)
    assert 900 < x < 960 and -1120 < y < -1100
    lat, lon = p.a_grados(x, y)
    assert abs(lat + 32.96) < 1e-9 and abs(lon + 60.64) < 1e-9
```

- [ ] **Step 2: Correr, ver fallar** — `python -m pytest tests/test_geo.py -v` → ImportError.

- [ ] **Step 3: Implementar `gdt/geo.py`**

```python
import numpy as np

RADIO_TIERRA_M = 6371000.0

def haversine_m(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
    return 2 * RADIO_TIERRA_M * np.arcsin(np.sqrt(a))

def a_unitario(lat, lon):
    lat = np.radians(np.asarray(lat, dtype=float))
    lon = np.radians(np.asarray(lon, dtype=float))
    return np.column_stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)])

def cuerda_a_arco_m(cuerda):
    c = np.clip(np.asarray(cuerda, dtype=float) / 2.0, 0.0, 1.0)
    return 2 * RADIO_TIERRA_M * np.arcsin(c)

def arco_a_cuerda(metros):
    return 2 * np.sin(metros / (2 * RADIO_TIERRA_M))

class Proyector:
    """Proyección equirectangular local en metros alrededor de (lat0, lon0)."""
    def __init__(self, lat0, lon0):
        self.lat0 = lat0
        self.lon0 = lon0
        self.kx = np.radians(1.0) * RADIO_TIERRA_M * np.cos(np.radians(lat0))
        self.ky = np.radians(1.0) * RADIO_TIERRA_M

    def a_metros(self, lat, lon):
        return (np.asarray(lon) - self.lon0) * self.kx, (np.asarray(lat) - self.lat0) * self.ky

    def a_grados(self, x, y):
        return self.lat0 + np.asarray(y) / self.ky, self.lon0 + np.asarray(x) / self.kx
```

- [ ] **Step 4: Correr** — `python -m pytest tests/test_geo.py -v` → 4 PASS.
- [ ] **Step 5: Commit** — `git add gdt/geo.py tests/test_geo.py && git commit -m "feat: utilidades geométricas"`

---

### Task 3: `gdt/datos.py` — carga y limpieza

**Files:**
- Create: `gdt/datos.py`, `tests/test_datos.py`

**Interfaces:**
- Produces:
  - `TIPOS_ASIGNABLES = {"MINORISTA PLAZA", "MINORISTA CAMPA", "ESPECIAL"}`, `TIPO_HORECA = "HORECA"`
  - `cargar_config(path) -> dict`
  - `cargar_rubros(path) -> dict[str, bool]` (claves normalizadas con `normalizar_rubro`)
  - `normalizar_rubro(texto) -> str` (minúsculas, sin tildes, sin espacios extra)
  - `cargar_zonas(path) -> pd.DataFrame` columnas `nombre_zona, zona, legajo, vendedor, tipo, sucursal`
  - `limpiar_coordenadas(df, col_lat="latitud", col_lon="longitud") -> (ok: pd.DataFrame, descartados: pd.DataFrame)`; `ok` tiene columnas float `lat`, `lon`
  - `cargar_clientes(path_clientes, path_zonas) -> (clientes: pd.DataFrame, descartados: pd.DataFrame)`; `clientes` columnas exactas: `cliente, nombre, tipo_cliente, lat, lon, zona, legajo, vendedor, tipo, sucursal`, solo tipos asignables + HORECA

- [ ] **Step 1: Prueba**

```python
import pandas as pd
from gdt.datos import (limpiar_coordenadas, normalizar_rubro, cargar_rubros, cargar_zonas,
                       cargar_clientes, TIPOS_ASIGNABLES)

def test_limpiar_coordenadas_descarta_ceros_y_sin_decimal():
    df = pd.DataFrame({"latitud": ["-32.95", "0.000000000", "-346808446", "", "-32.9"],
                       "longitud": ["-60.65", "0.000000000", "-585009467", "-60.6", "abc"]})
    ok, desc = limpiar_coordenadas(df)
    assert len(ok) == 1 and ok.iloc[0]["lat"] == -32.95 and ok.iloc[0]["lon"] == -60.65
    assert len(desc) == 4

def test_normalizar_rubro():
    assert normalizar_rubro("  Cafetería ") == "cafeteria"
    assert normalizar_rubro("BAR") == "bar"

def test_cargar_rubros(tmp_path):
    p = tmp_path / "rubros.csv"
    p.write_text("rubro;es_horeca\nBar;SI\nkiosco;NO\nCafé;si\n", encoding="utf-8-sig")
    r = cargar_rubros(p)
    assert r == {"bar": True, "kiosco": False, "cafe": True}

def test_cargar_zonas_y_clientes(tmp_path):
    zonas = tmp_path / "zonas.csv"
    zonas.write_text(
        "ZONA,NOMBRE_ZONA,LEGAJO_VENDEDOR,NOMBRE_VENDEDOR,TIPO_VENDEDOR,LEGAJO_SUPERVISOR,NOMBRE_SUPERVISOR,CODIGO_SUCURSAL,SUCURSAL\n"
        "002110,ZONA 021-10,0000003035,JORGE ROMERO,MINORISTA PLAZA,1,SUP,0200,Rosario\n"
        "002142,ZONA 021-42,0020000428,JONATAN CASALES,HORECA,1,SUP,0200,Rosario\n"
        "001103,ZONA 011-03,0000001894,FERNANDO RIVERA,EJEC DE CUENTAS,1,SUP,0100,Casa Central\n",
        encoding="latin-1")
    z = cargar_zonas(zonas)
    assert list(z.columns) == ["nombre_zona", "zona", "legajo", "vendedor", "tipo", "sucursal"]
    assert z.loc[z.zona == "002110", "legajo"].item() == "0000003035"

    cols = ["cliente", "nombre", "tipo_cliente", "latitud", "longitud", "zona_ventas", "sucursal", "estado"]
    filas = [["1", "A", "TRADICIONAL", "-32.95", "-60.65", "ZONA 021-10", "Rosario", "ACTIVO"],
             ["2", "B", "BAR PUBLICO", "-32.96", "-60.66", "ZONA 021-42", "Rosario", "ACTIVO"],
             ["3", "C", "SUPERMERCADO", "-34.60", "-58.40", "ZONA 011-03", "Casa Central", "ACTIVO"],
             ["4", "D", "TRADICIONAL", "0.000000000", "0.000000000", "ZONA 021-10", "Rosario", "ACTIVO"]]
    cli = tmp_path / "clientes.csv"
    cli.write_text("\n".join([",".join(cols)] + [",".join(f) for f in filas]) + "\n", encoding="latin-1")
    clientes, desc = cargar_clientes(cli, zonas)
    assert list(clientes.columns) == ["cliente", "nombre", "tipo_cliente", "lat", "lon", "zona",
                                      "legajo", "vendedor", "tipo", "sucursal"]
    assert set(clientes.cliente) == {"1", "2"}          # 3 es EJEC DE CUENTAS, 4 sin geo
    assert clientes.loc[clientes.cliente == "2", "tipo"].item() == "HORECA"
    assert clientes.loc[clientes.cliente == "1", "zona"].item() == "002110"
    assert len(desc) == 1 and desc.iloc[0]["sucursal"] == "Rosario"
```

- [ ] **Step 2: Correr, ver fallar** — `python -m pytest tests/test_datos.py -v` → ImportError.

- [ ] **Step 3: Implementar `gdt/datos.py`**

```python
import json
import unicodedata
from pathlib import Path

import pandas as pd

TIPOS_ASIGNABLES = {"MINORISTA PLAZA", "MINORISTA CAMPA", "ESPECIAL"}
TIPO_HORECA = "HORECA"
LAT_MIN, LAT_MAX = -56.0, -21.0
LON_MIN, LON_MAX = -74.0, -53.0
COLUMNAS_CLIENTES = ["cliente", "nombre", "tipo_cliente", "lat", "lon", "zona",
                     "legajo", "vendedor", "tipo", "sucursal"]

def cargar_config(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))

def normalizar_rubro(texto) -> str:
    if texto is None or (isinstance(texto, float) and pd.isna(texto)):
        return ""
    s = unicodedata.normalize("NFKD", str(texto))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.lower().split())

def cargar_rubros(path) -> dict:
    df = pd.read_csv(path, sep=";", dtype=str, encoding="utf-8-sig").fillna("")
    return {normalizar_rubro(r): str(h).strip().upper() == "SI"
            for r, h in zip(df["rubro"], df["es_horeca"]) if normalizar_rubro(r)}

def cargar_zonas(path) -> pd.DataFrame:
    z = pd.read_csv(path, dtype=str, encoding="latin-1").fillna("")
    z = z.rename(columns={"NOMBRE_ZONA": "nombre_zona", "ZONA": "zona", "LEGAJO_VENDEDOR": "legajo",
                          "NOMBRE_VENDEDOR": "vendedor", "TIPO_VENDEDOR": "tipo", "SUCURSAL": "sucursal"})
    for c in ["nombre_zona", "zona", "legajo", "vendedor", "tipo", "sucursal"]:
        z[c] = z[c].str.strip()
    return z[["nombre_zona", "zona", "legajo", "vendedor", "tipo", "sucursal"]]

def limpiar_coordenadas(df, col_lat="latitud", col_lon="longitud"):
    lat = pd.to_numeric(df[col_lat], errors="coerce")
    lon = pd.to_numeric(df[col_lon], errors="coerce")
    ok = lat.between(LAT_MIN, LAT_MAX) & lon.between(LON_MIN, LON_MAX)
    limpio = df[ok].copy()
    limpio["lat"] = lat[ok].astype(float)
    limpio["lon"] = lon[ok].astype(float)
    return limpio, df[~ok].copy()

def cargar_clientes(path_clientes, path_zonas):
    c = pd.read_csv(path_clientes, dtype=str, encoding="latin-1", low_memory=False)
    ok, descartados = limpiar_coordenadas(c)
    z = cargar_zonas(path_zonas)
    m = ok.merge(z, left_on="zona_ventas", right_on="nombre_zona", how="left", suffixes=("", "_zona"))
    m["sucursal"] = m["sucursal_zona"].where(m["sucursal_zona"].notna() & (m["sucursal_zona"] != ""),
                                             m["sucursal"])
    m = m[m["tipo"].isin(TIPOS_ASIGNABLES | {TIPO_HORECA})]
    clientes = m[COLUMNAS_CLIENTES].reset_index(drop=True)
    return clientes, descartados
```

Nota: `sucursal_zona` existe porque la base de clientes también tiene una columna `sucursal`; se prefiere la de la tabla de zonas.

- [ ] **Step 4: Correr** — `python -m pytest tests/test_datos.py -v` → 4 PASS.
- [ ] **Step 5: Verificar contra datos reales** (sin test, solo chequeo):

```bash
python -c "from gdt.datos import cargar_clientes; c,d=cargar_clientes('base_clientes.csv','zonas_vendedores.csv'); print(len(c), len(d)); print(c.tipo.value_counts()); print(d.sucursal.value_counts().head())"
```
Expected: ~36.000 clientes (solo tipos asignables + HORECA), ~5.000 descartados (0,0 + vacíos + decimal perdido).

- [ ] **Step 6: Commit** — `git add gdt/datos.py tests/test_datos.py && git commit -m "feat: carga y limpieza de clientes y zonas"`

---

### Task 4: `gdt/asignador.py` — regla de asignación

**Files:**
- Create: `gdt/asignador.py`, `tests/test_asignador.py`

**Interfaces:**
- Consumes: `gdt.geo` (`a_unitario`, `arco_a_cuerda`, `haversine_m`), `gdt.datos` (`TIPOS_ASIGNABLES`, `TIPO_HORECA`, `normalizar_rubro`).
- Produces:
  - `class Asignador(clientes: pd.DataFrame, config: dict, rubros: dict[str, bool])`
  - `.es_horeca(rubro) -> tuple[bool, bool]` → `(es_horeca, rubro_conocido)`
  - `.asignar(lat, lon, rubro=None, es_horeca=None) -> dict` con claves exactas:
    `legajo, vendedor, tipo_vendedor, zona, sucursal, dist_vecino_m, pct_ganador, segundo_legajo, segundo_vendedor, confianza, motivo, vecinos`
    donde `vecinos` es `list[dict(legajo, vendedor, zona, dist_m)]` y `confianza ∈ {"OK", "REVISAR", "SIN DATOS"}`.
    Si `es_horeca` se pasa explícito, ignora `rubro`.
  - `.asignar_lote(df, col_lat, col_lon, col_rubro) -> pd.DataFrame` = `df` + las columnas anteriores salvo `vecinos`.
  - `COLUMNAS_SALIDA = ["legajo","vendedor","tipo_vendedor","zona","sucursal","dist_vecino_m","pct_ganador","segundo_legajo","segundo_vendedor","confianza","motivo"]`

- [ ] **Step 1: Prueba**

```python
import pandas as pd
import pytest
from gdt.asignador import Asignador, COLUMNAS_SALIDA

@pytest.fixture
def asg(clientes_sinteticos, config, rubros):
    return Asignador(clientes_sinteticos, config, rubros)

def test_kiosco_cerca_de_plaza_va_a_plaza(asg):
    r = asg.asignar(-32.9505, -60.6500, "kiosco")
    assert r["legajo"] == "0001" and r["tipo_vendedor"] == "MINORISTA PLAZA"
    assert r["zona"] == "Z-P1" and r["confianza"] == "OK"
    assert r["segundo_legajo"] == "0002"
    assert 0.5 < r["pct_ganador"] <= 1.0
    assert r["motivo"].endswith("de 15 vecinos")

def test_directo_no_vota(asg):
    r = asg.asignar(-32.9500, -60.6500, "kiosco")
    assert all(v["legajo"] != "0099" for v in r["vecinos"])

def test_bar_cerca_de_horeca_va_a_horeca(asg):
    r = asg.asignar(-32.9520, -60.6500, "bar")
    assert r["legajo"] == "0009" and r["tipo_vendedor"] == "HORECA"
    assert r["motivo"].startswith("HORECA a ")

def test_bar_lejos_de_horeca_va_a_minorista(asg):
    # cerca de CAMPA, a ~1.2 km del HORECA más cercano; radio 1500 → sigue siendo HORECA
    assert asg.asignar(-32.9520, -60.6380, "bar")["legajo"] == "0009"
    # con radio 500 no alcanza → minorista CAMPA
    asg.cfg["radio_horeca_m"] = 500
    r = asg.asignar(-32.9520, -60.6380, "bar")
    assert r["legajo"] == "0002"

def test_es_horeca_explicito_pisa_rubro(asg):
    r = asg.asignar(-32.9520, -60.6500, "kiosco", es_horeca=True)
    assert r["legajo"] == "0009"

def test_rubro_desconocido(asg):
    r = asg.asignar(-32.9505, -60.6500, "peluquería")
    assert r["legajo"] == "0001" and "rubro desconocido" in r["motivo"]

def test_punto_aislado_revisar(asg):
    r = asg.asignar(-33.10, -60.65, "kiosco")   # ~16 km al sur
    assert r["confianza"] == "REVISAR" and r["dist_vecino_m"] > 5000

def test_sin_datos(config, rubros):
    vacio = pd.DataFrame(columns=["cliente","nombre","tipo_cliente","lat","lon","zona","legajo","vendedor","tipo","sucursal"])
    r = Asignador(vacio, config, rubros).asignar(-32.95, -60.65, "kiosco")
    assert r["confianza"] == "SIN DATOS" and r["legajo"] == ""

def test_lote(asg):
    df = pd.DataFrame({"nombre": ["a", "b"], "lat": [-32.9505, -32.9520], "lon": [-60.65, -60.65],
                       "rubro": ["kiosco", "bar"]})
    out = asg.asignar_lote(df, "lat", "lon", "rubro")
    assert list(out.columns) == ["nombre", "lat", "lon", "rubro"] + COLUMNAS_SALIDA
    assert list(out.legajo) == ["0001", "0009"]
```

- [ ] **Step 2: Correr, ver fallar** — `python -m pytest tests/test_asignador.py -v` → ImportError.

- [ ] **Step 3: Implementar `gdt/asignador.py`**

```python
from collections import Counter, defaultdict

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from gdt.datos import TIPOS_ASIGNABLES, TIPO_HORECA, normalizar_rubro
from gdt.geo import a_unitario, arco_a_cuerda, haversine_m

COLUMNAS_SALIDA = ["legajo", "vendedor", "tipo_vendedor", "zona", "sucursal", "dist_vecino_m",
                   "pct_ganador", "segundo_legajo", "segundo_vendedor", "confianza", "motivo"]

def _vacio(motivo):
    return dict(legajo="", vendedor="", tipo_vendedor="", zona="", sucursal="", dist_vecino_m=None,
                pct_ganador=None, segundo_legajo="", segundo_vendedor="", confianza="SIN DATOS",
                motivo=motivo, vecinos=[])

class _Indice:
    """KD-tree sobre vectores unitarios de un subconjunto de clientes."""
    def __init__(self, df):
        self.df = df.reset_index(drop=True)
        self.n = len(self.df)
        self.tree = cKDTree(a_unitario(self.df.lat.values, self.df.lon.values)) if self.n else None

    def vecinos_k(self, lat, lon, k):
        if not self.n:
            return np.array([], dtype=int)
        k = min(k, self.n)
        _, idx = self.tree.query(a_unitario([lat], [lon])[0], k=k)
        return np.atleast_1d(idx)

    def vecinos_radio(self, lat, lon, radio_m):
        if not self.n:
            return np.array([], dtype=int)
        idx = self.tree.query_ball_point(a_unitario([lat], [lon])[0], r=arco_a_cuerda(radio_m))
        return np.array(idx, dtype=int)

class Asignador:
    def __init__(self, clientes, config, rubros):
        self.cfg = dict(config)
        self.rubros = {normalizar_rubro(k): bool(v) for k, v in rubros.items()}
        self.min = _Indice(clientes[clientes.tipo.isin(TIPOS_ASIGNABLES)])
        self.hor = _Indice(clientes[clientes.tipo == TIPO_HORECA])

    def es_horeca(self, rubro):
        clave = normalizar_rubro(rubro)
        if clave in self.rubros:
            return self.rubros[clave], True
        return False, False

    def _votar(self, indice, idx, lat, lon):
        """Devuelve (ranking, vecinos). ranking: lista de (legajo, puntaje, dist_min) ordenada."""
        sub = indice.df.iloc[idx]
        dist = haversine_m(lat, lon, sub.lat.values, sub.lon.values)
        orden = np.argsort(dist, kind="stable")
        sub, dist = sub.iloc[orden], dist[orden]
        peso = 1.0 / (dist + self.cfg["suavizado_m"])
        puntaje, dmin = defaultdict(float), {}
        for leg, p, d in zip(sub.legajo.values, peso, dist):
            puntaje[leg] += p
            dmin.setdefault(leg, d)
        ranking = sorted(puntaje.items(), key=lambda kv: (-kv[1], dmin[kv[0]]))
        vecinos = [dict(legajo=l, vendedor=v, zona=z, dist_m=round(float(d), 1))
                   for l, v, z, d in zip(sub.legajo.values, sub.vendedor.values, sub.zona.values, dist)]
        return ranking, vecinos, sub, dist

    def _resultado(self, ranking, vecinos, sub, dist, motivo):
        legajo, total = ranking[0][0], sum(p for _, p in ranking)
        fila = sub[sub.legajo == legajo].iloc[0]
        zonas = Counter(sub.legajo.eq(legajo).values * 1 and z for z in sub.loc[sub.legajo == legajo, "zona"])
        zona = max(zonas.items(), key=lambda kv: (kv[1], -list(sub.loc[sub.legajo == legajo, "zona"]).index(kv[0])))[0]
        segundo = ranking[1][0] if len(ranking) > 1 else ""
        seg_nombre = sub[sub.legajo == segundo].iloc[0].vendedor if segundo else ""
        dmin = float(dist.min())
        return dict(legajo=legajo, vendedor=fila.vendedor, tipo_vendedor=fila.tipo, zona=zona,
                    sucursal=fila.sucursal, dist_vecino_m=round(dmin, 1),
                    pct_ganador=round(ranking[0][1] / total, 3), segundo_legajo=segundo,
                    segundo_vendedor=seg_nombre,
                    confianza="REVISAR" if dmin > self.cfg["umbral_revisar_m"] else "OK",
                    motivo=motivo, vecinos=vecinos)

    def asignar(self, lat, lon, rubro=None, es_horeca=None):
        lat, lon = float(lat), float(lon)
        notas = []
        if es_horeca is None:
            es_horeca, conocido = self.es_horeca(rubro)
            if not conocido:
                notas.append("rubro desconocido")
        if es_horeca:
            idx = self.hor.vecinos_radio(lat, lon, self.cfg["radio_horeca_m"])
            if len(idx):
                ranking, vecinos, sub, dist = self._votar(self.hor, idx, lat, lon)
                motivo = "; ".join([f"HORECA a {dist.min():.0f} m"] + notas)
                return self._resultado(ranking, vecinos, sub, dist, motivo)
            notas.append(f"sin HORECA a {self.cfg['radio_horeca_m']} m")
        idx = self.min.vecinos_k(lat, lon, self.cfg["k_vecinos"])
        if not len(idx):
            return _vacio("; ".join(["sin clientes de referencia"] + notas))
        ranking, vecinos, sub, dist = self._votar(self.min, idx, lat, lon)
        n_gan = int((sub.legajo == ranking[0][0]).sum())
        motivo = "; ".join(notas + [f"{n_gan} de {len(idx)} vecinos"])
        return self._resultado(ranking, vecinos, sub, dist, motivo)

    def asignar_lote(self, df, col_lat, col_lon, col_rubro):
        filas = []
        for lat, lon, rubro in zip(df[col_lat], df[col_lon], df[col_rubro]):
            try:
                r = self.asignar(lat, lon, rubro)
            except (TypeError, ValueError):
                r = _vacio("coordenadas inválidas")
            filas.append({k: r[k] for k in COLUMNAS_SALIDA})
        return pd.concat([df.reset_index(drop=True), pd.DataFrame(filas, columns=COLUMNAS_SALIDA)], axis=1)
```

**Simplificar la elección de zona** (la línea con `Counter` de arriba es rebuscada; usar esto en su lugar dentro de `_resultado`):

```python
        zonas_gan = list(sub.loc[sub.legajo == legajo, "zona"])   # ya ordenadas por distancia
        cuenta = Counter(zonas_gan)
        zona = max(cuenta, key=lambda z: (cuenta[z], -zonas_gan.index(z)))
```

- [ ] **Step 4: Correr** — `python -m pytest tests/test_asignador.py -v` → 9 PASS. Si `test_bar_lejos_de_horeca_va_a_minorista` falla en la primera aserción, verificar la distancia real entre `(-32.9520,-60.6380)` y los HORECA con `haversine_m` y ajustar la coordenada del test para que quede entre 500 y 1500 m.

- [ ] **Step 5: Commit** — `git add gdt/asignador.py tests/test_asignador.py && git commit -m "feat: regla de asignación kNN + prioridad HORECA"`

---

### Task 5: `asignar.py` — CLI de asignación masiva

**Files:**
- Create: `asignar.py`, `tests/test_cli_asignar.py`

**Interfaces:**
- Consumes: `cargar_clientes`, `cargar_config`, `cargar_rubros`, `Asignador`.
- Produces: `python asignar.py ENTRADA [SALIDA] [--lat COL] [--lon COL] [--rubro COL] [--clientes base_clientes.csv] [--zonas zonas_vendedores.csv] [--config config.json] [--rubros rubros.csv]`. Funciones importables: `detectar_columna(df, candidatos) -> str`, `leer_entrada(path) -> pd.DataFrame`, `main(argv=None) -> int`.

- [ ] **Step 1: Prueba**

```python
import pandas as pd
from asignar import detectar_columna, leer_entrada, main

def test_detectar_columna():
    df = pd.DataFrame(columns=["Nombre", "Latitude", "LNG", "Categoria"])
    assert detectar_columna(df, ["lat", "latitud", "latitude"]) == "Latitude"
    assert detectar_columna(df, ["lon", "lng", "longitud", "longitude"]) == "LNG"
    assert detectar_columna(df, ["rubro", "categoria", "category", "tipo"]) == "Categoria"

def test_leer_entrada_csv_punto_y_coma(tmp_path):
    p = tmp_path / "in.csv"
    p.write_text("nombre;lat;lon;rubro\nA;-32.95;-60.65;bar\n", encoding="utf-8-sig")
    df = leer_entrada(p)
    assert list(df.columns) == ["nombre", "lat", "lon", "rubro"] and len(df) == 1

def test_leer_entrada_xlsx(tmp_path):
    p = tmp_path / "in.xlsx"
    pd.DataFrame({"nombre": ["A"], "lat": [-32.95], "lon": [-60.65], "rubro": ["bar"]}).to_excel(p, index=False)
    assert len(leer_entrada(p)) == 1

def test_main_end_to_end(tmp_path, clientes_sinteticos, config, rubros, monkeypatch):
    import asignar as mod
    monkeypatch.setattr(mod, "cargar_clientes", lambda c, z: (clientes_sinteticos, clientes_sinteticos.iloc[0:0]))
    monkeypatch.setattr(mod, "cargar_config", lambda p: config)
    monkeypatch.setattr(mod, "cargar_rubros", lambda p: rubros)
    entrada = tmp_path / "nuevos.csv"
    entrada.write_text("nombre;lat;lon;rubro\nK;-32.9505;-60.65;kiosco\nB;-32.952;-60.65;bar\n", encoding="utf-8-sig")
    assert main([str(entrada)]) == 0
    salida = tmp_path / "nuevos_asignados.csv"
    out = pd.read_csv(salida, sep=";", dtype=str, encoding="utf-8-sig")
    assert list(out.legajo) == ["0001", "0009"]
```

- [ ] **Step 2: Correr, ver fallar** — `python -m pytest tests/test_cli_asignar.py -v`.

- [ ] **Step 3: Implementar `asignar.py`**

```python
"""Asigna un vendedor (legajo) a cada negocio nuevo de un CSV/Excel con lat, lon y rubro.

Uso:  python asignar.py nuevos.csv [salida.csv] [--lat COL --lon COL --rubro COL]
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

from gdt.asignador import Asignador
from gdt.datos import cargar_clientes, cargar_config, cargar_rubros

CANDIDATOS = {
    "lat": ["lat", "latitud", "latitude", "y"],
    "lon": ["lon", "lng", "long", "longitud", "longitude", "x"],
    "rubro": ["rubro", "categoria", "categoría", "category", "tipo", "tipo_negocio", "types"],
}

def detectar_columna(df, candidatos):
    por_nombre = {c.strip().lower(): c for c in df.columns}
    for cand in candidatos:
        if cand in por_nombre:
            return por_nombre[cand]
    raise SystemExit(f"No encuentro una columna para {candidatos}. Columnas: {list(df.columns)}. "
                     f"Usá --lat/--lon/--rubro para indicarla.")

def leer_entrada(path):
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xlsm", ".xls"):
        return pd.read_excel(path, dtype=str)
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return pd.read_csv(path, sep=None, engine="python", dtype=str, encoding=enc)
        except UnicodeDecodeError:
            continue
    raise SystemExit(f"No pude leer {path}")

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("entrada")
    ap.add_argument("salida", nargs="?")
    ap.add_argument("--lat"); ap.add_argument("--lon"); ap.add_argument("--rubro")
    ap.add_argument("--clientes", default="base_clientes.csv")
    ap.add_argument("--zonas", default="zonas_vendedores.csv")
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--rubros", default="rubros.csv")
    a = ap.parse_args(argv)

    df = leer_entrada(a.entrada)
    col_lat = a.lat or detectar_columna(df, CANDIDATOS["lat"])
    col_lon = a.lon or detectar_columna(df, CANDIDATOS["lon"])
    col_rubro = a.rubro or detectar_columna(df, CANDIDATOS["rubro"])

    clientes, _ = cargar_clientes(a.clientes, a.zonas)
    asg = Asignador(clientes, cargar_config(a.config), cargar_rubros(a.rubros))
    out = asg.asignar_lote(df, col_lat, col_lon, col_rubro)

    salida = Path(a.salida) if a.salida else Path(a.entrada).with_name(Path(a.entrada).stem + "_asignados.csv")
    out.to_csv(salida, sep=";", index=False, encoding="utf-8-sig")
    print(f"{len(out)} filas -> {salida}")
    print(out["confianza"].value_counts().to_string())
    print("Por vendedor:"); print(out.groupby(["legajo", "vendedor"]).size().sort_values(ascending=False).head(20).to_string())
    return 0

if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Correr** — `python -m pytest tests/test_cli_asignar.py -v` → 4 PASS.
- [ ] **Step 5: Commit** — `git add asignar.py tests/test_cli_asignar.py && git commit -m "feat: CLI de asignación masiva"`

---

### Task 6: `static/asignador.js` + prueba de paridad con Node

**Files:**
- Create: `static/asignador.js`, `tests/test_paridad_js.py`

**Interfaces:**
- Produces (JS, global `GDT` en navegador; `module.exports` en Node):
  - `GDT.haversineM(lat1, lon1, lat2, lon2) -> number`
  - `GDT.crearAsignador(clientes, cfg)` donde `clientes` es array de `{lat, lon, legajo, vendedor, tipo, zona, sucursal}` y `cfg` tiene las claves de `config.json`. Devuelve `{ asignar(lat, lon, esHoreca) -> resultado }` con las mismas claves que Python (`legajo, vendedor, tipo_vendedor, zona, sucursal, dist_vecino_m, pct_ganador, segundo_legajo, segundo_vendedor, confianza, motivo, vecinos`). `motivo` en JS no incluye la nota "rubro desconocido" (el navegador usa un tilde, no rubro).
  - Modo CLI Node: `node static/asignador.js datos.json consultas.json` → imprime JSON array de resultados. `datos.json = {clientes: [...], cfg: {...}}`, `consultas.json = [{lat, lon, esHoreca}, ...]`.

- [ ] **Step 1: Prueba de paridad** (usa datos reales; se salta si faltan los CSV o Node)

```python
import json, shutil, subprocess
from pathlib import Path
import numpy as np
import pytest
from gdt.asignador import Asignador
from gdt.datos import cargar_clientes, cargar_config, cargar_rubros

RAIZ = Path(__file__).resolve().parents[1]

@pytest.mark.skipif(not shutil.which("node") or not (RAIZ / "base_clientes.csv").exists(),
                    reason="requiere node y los CSV reales")
def test_paridad_python_js(tmp_path):
    clientes, _ = cargar_clientes(RAIZ / "base_clientes.csv", RAIZ / "zonas_vendedores.csv")
    cfg = cargar_config(RAIZ / "config.json")
    asg = Asignador(clientes, cfg, cargar_rubros(RAIZ / "rubros.csv"))
    rng = np.random.default_rng(7)
    base = clientes.sample(200, random_state=7)
    consultas = [dict(lat=float(r.lat + rng.normal(0, 0.003)), lon=float(r.lon + rng.normal(0, 0.003)),
                      esHoreca=bool(i % 3 == 0)) for i, r in enumerate(base.itertuples())]
    py = [asg.asignar(q["lat"], q["lon"], es_horeca=q["esHoreca"]) for q in consultas]

    datos = dict(clientes=clientes[["lat", "lon", "legajo", "vendedor", "tipo", "zona", "sucursal"]]
                 .to_dict(orient="records"), cfg=cfg)
    (tmp_path / "datos.json").write_text(json.dumps(datos), encoding="utf-8")
    (tmp_path / "consultas.json").write_text(json.dumps(consultas), encoding="utf-8")
    out = subprocess.run(["node", str(RAIZ / "static" / "asignador.js"), str(tmp_path / "datos.json"),
                          str(tmp_path / "consultas.json")], capture_output=True, text=True, check=True)
    js = json.loads(out.stdout)
    assert len(js) == 200
    difs = [(p["legajo"], j["legajo"]) for p, j in zip(py, js) if p["legajo"] != j["legajo"]]
    assert difs == [], f"{len(difs)} diferencias: {difs[:5]}"
    for p, j in zip(py, js):
        assert p["zona"] == j["zona"] and p["confianza"] == j["confianza"]
        assert abs(p["dist_vecino_m"] - j["dist_vecino_m"]) < 0.5
```

- [ ] **Step 2: Correr, ver fallar** — `python -m pytest tests/test_paridad_js.py -v` → falla porque `static/asignador.js` no existe.

- [ ] **Step 3: Implementar `static/asignador.js`**

```javascript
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

  function crearAsignador(clientes, cfg) {
    const min = clientes.filter((c) => TIPOS_ASIGNABLES.has(c.tipo));
    const hor = clientes.filter((c) => c.tipo === "HORECA");

    function conDistancias(lista, lat, lon) {
      return lista.map((c) => ({ c, d: haversineM(lat, lon, c.lat, c.lon) }));
    }

    function votar(pares) {
      pares.sort((a, b) => a.d - b.d);
      const puntaje = new Map(), dmin = new Map();
      for (const { c, d } of pares) {
        puntaje.set(c.legajo, (puntaje.get(c.legajo) || 0) + 1 / (d + cfg.suavizado_m));
        if (!dmin.has(c.legajo)) dmin.set(c.legajo, d);
      }
      const ranking = [...puntaje.entries()].sort((a, b) => (b[1] - a[1]) || (dmin.get(a[0]) - dmin.get(b[0])));
      const vecinos = pares.map(({ c, d }) => ({ legajo: c.legajo, vendedor: c.vendedor, zona: c.zona, dist_m: Math.round(d * 10) / 10 }));
      return { ranking, vecinos, pares };
    }

    function resultado({ ranking, vecinos, pares }, motivo) {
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
        legajo, vendedor: fila.vendedor, tipo_vendedor: fila.tipo, zona, sucursal: fila.sucursal,
        dist_vecino_m: Math.round(dmin * 10) / 10, pct_ganador: Math.round((ranking[0][1] / total) * 1000) / 1000,
        segundo_legajo: segundo, segundo_vendedor: segNombre,
        confianza: dmin > cfg.umbral_revisar_m ? "REVISAR" : "OK", motivo, vecinos,
      };
    }

    function asignar(lat, lon, esHoreca) {
      const notas = [];
      if (esHoreca) {
        const cerca = conDistancias(hor, lat, lon).filter((p) => p.d <= cfg.radio_horeca_m);
        if (cerca.length) {
          const v = votar(cerca);
          return resultado(v, `HORECA a ${Math.round(v.pares[0].d)} m`);
        }
        notas.push(`sin HORECA a ${cfg.radio_horeca_m} m`);
      }
      if (!min.length) {
        return { legajo: "", vendedor: "", tipo_vendedor: "", zona: "", sucursal: "", dist_vecino_m: null,
                 pct_ganador: null, segundo_legajo: "", segundo_vendedor: "", confianza: "SIN DATOS",
                 motivo: ["sin clientes de referencia", ...notas].join("; "), vecinos: [] };
      }
      const pares = conDistancias(min, lat, lon).sort((a, b) => a.d - b.d).slice(0, Math.min(cfg.k_vecinos, min.length));
      const v = votar(pares);
      const nGan = pares.filter((p) => p.c.legajo === v.ranking[0][0]).length;
      return resultado(v, [...notas, `${nGan} de ${pares.length} vecinos`].join("; "));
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
```

Nota de paridad: Python obtiene los k vecinos con cKDTree (distancia de cuerda, monótona con la de arco) y luego recalcula haversine; JS ordena por haversine directo. El conjunto de k vecinos coincide salvo empates exactos en el k-ésimo, que en datos reales no ocurren. Si el test muestra 1-2 diferencias, imprimir las consultas y verificar si son empates de puntaje; en ese caso ajustar el desempate en ambos lados a `(puntaje desc, dist_min asc, legajo asc)`.

- [ ] **Step 4: Correr** — `python -m pytest tests/test_paridad_js.py -v` → PASS (tarda unos segundos: JS hace fuerza bruta sobre 36k puntos × 200 consultas).
- [ ] **Step 5: Commit** — `git add static/asignador.js tests/test_paridad_js.py && git commit -m "feat: asignador en JS con prueba de paridad"`

---

### Task 7: `gdt/zonas.py` — polígonos por vendedor

**Files:**
- Create: `gdt/zonas.py`, `tests/test_zonas.py`

**Interfaces:**
- Consumes: `gdt.geo.Proyector`, `gdt.datos.TIPOS_ASIGNABLES/TIPO_HORECA`.
- Produces:
  - `agrupar_por_cercania(x, y, eps_m) -> np.ndarray[int]` etiquetas de componentes conexas (enlace simple: dos puntos están en el mismo grupo si hay una cadena de saltos ≤ eps).
  - `poligonos_por_vendedor(clientes, eps_m, ratio=0.3, margen_m=120) -> list[dict]` cada dict: `{legajo, vendedor, tipo, sucursal, n, geometry}` con `geometry` GeoJSON (`Polygon` o `MultiPolygon`, coordenadas `[lon, lat]` redondeadas a 6 decimales). Uno por (vendedor, grupo). Grupos con < 3 puntos o hull degenerado → buffer circular de `margen_m` alrededor de los puntos.

- [ ] **Step 1: Prueba**

```python
import numpy as np
from shapely.geometry import shape, Point
from gdt.zonas import agrupar_por_cercania, poligonos_por_vendedor

def test_agrupar_dos_grupos():
    x = np.array([0, 100, 200, 5000, 5100]); y = np.zeros(5)
    lab = agrupar_por_cercania(x, y, eps_m=1000)
    assert lab[0] == lab[1] == lab[2] and lab[3] == lab[4] and lab[0] != lab[3]

def test_poligonos_por_vendedor(clientes_sinteticos):
    polis = poligonos_por_vendedor(clientes_sinteticos, eps_m=3000)
    legajos = {p["legajo"] for p in polis}
    assert legajos == {"0001", "0002", "0009"}          # DIRECTO excluido
    p1 = next(p for p in polis if p["legajo"] == "0001")
    assert p1["n"] == 10 and p1["tipo"] == "MINORISTA PLAZA"
    geom = shape(p1["geometry"])
    assert geom.is_valid and geom.contains(Point(-60.6500, -32.9510))
    # el polígono de P1 no debe abarcar a los clientes de C1 (1.1 km al este)
    assert not geom.contains(Point(-60.638, -32.951))

def test_grupos_separados_no_se_unen(clientes_sinteticos):
    # Con eps chico, P1 y C1 son del mismo vendedor ficticio -> deben salir 2 polígonos
    df = clientes_sinteticos.copy()
    df.loc[df.legajo == "0002", ["legajo", "vendedor", "tipo"]] = ["0001", "PLAZA UNO", "MINORISTA PLAZA"]
    polis = [p for p in poligonos_por_vendedor(df, eps_m=500) if p["legajo"] == "0001"]
    assert len(polis) == 2
```

- [ ] **Step 2: Correr, ver fallar** — `python -m pytest tests/test_zonas.py -v`.

- [ ] **Step 3: Implementar `gdt/zonas.py`**

```python
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from shapely import concave_hull
from shapely.geometry import MultiPoint, mapping
from shapely.ops import transform, unary_union

from gdt.datos import TIPOS_ASIGNABLES, TIPO_HORECA
from gdt.geo import Proyector

def agrupar_por_cercania(x, y, eps_m):
    pts = np.column_stack([x, y])
    n = len(pts)
    if n == 0:
        return np.array([], dtype=int)
    pares = cKDTree(pts).query_pairs(r=eps_m, output_type="ndarray")
    if len(pares) == 0:
        return np.arange(n)
    m = coo_matrix((np.ones(len(pares)), (pares[:, 0], pares[:, 1])), shape=(n, n))
    _, etiquetas = connected_components(m, directed=False)
    return etiquetas

def _a_geojson(geom_m, proyector):
    def inv(x, y, z=None):
        lat, lon = proyector.a_grados(np.asarray(x), np.asarray(y))
        return np.round(lon, 6), np.round(lat, 6)
    return mapping(transform(inv, geom_m))

def _hull(xs, ys, ratio, margen_m):
    mp = MultiPoint(list(zip(xs, ys)))
    if len(xs) < 3:
        return mp.buffer(margen_m)
    h = concave_hull(mp, ratio=ratio)
    if h.is_empty or h.area == 0:
        h = mp.convex_hull
    if h.area == 0:                       # colineales
        return h.buffer(margen_m)
    return h.buffer(margen_m).simplify(10)

def poligonos_por_vendedor(clientes, eps_m, ratio=0.3, margen_m=120):
    df = clientes[clientes.tipo.isin(TIPOS_ASIGNABLES | {TIPO_HORECA})]
    salida = []
    for (legajo, vendedor, tipo, sucursal), g in df.groupby(["legajo", "vendedor", "tipo", "sucursal"], sort=True):
        proy = Proyector(g.lat.mean(), g.lon.mean())
        x, y = proy.a_metros(g.lat.values, g.lon.values)
        etiquetas = agrupar_por_cercania(x, y, eps_m)
        for et in np.unique(etiquetas):
            sel = etiquetas == et
            geom = _hull(x[sel], y[sel], ratio, margen_m)
            salida.append(dict(legajo=legajo, vendedor=vendedor, tipo=tipo, sucursal=sucursal,
                               n=int(sel.sum()), geometry=_a_geojson(geom, proy)))
    return salida
```

- [ ] **Step 4: Correr** — `python -m pytest tests/test_zonas.py -v` → 3 PASS.
- [ ] **Step 5: Chequeo real de tiempo**: `python -c "import time;from gdt.datos import *;from gdt.zonas import *;c,_=cargar_clientes('base_clientes.csv','zonas_vendedores.csv');t=time.time();p=poligonos_por_vendedor(c,3000);print(len(p),'poligonos',round(time.time()-t,1),'s')"` → esperado < 60 s, ~300-600 polígonos.
- [ ] **Step 6: Commit** — `git add gdt/zonas.py tests/test_zonas.py && git commit -m "feat: polígonos cóncavos por vendedor"`

---

### Task 8: `gdt/zonas.py` — grilla hexagonal de dominio

**Files:**
- Modify: `gdt/zonas.py` (agregar función), `tests/test_zonas.py` (agregar prueba)

**Interfaces:**
- Consumes: `Asignador.asignar(lat, lon, es_horeca=False)`.
- Produces: `grilla_dominio(clientes, asignador, hex_m, radio_cobertura_m=None) -> list[dict]` con dicts `{lat, lon, legajo, pct}`; un centro por celda hexagonal (empaquetado hexagonal con separación `hex_m` entre centros). Solo celdas con al menos un cliente asignable a menos de `radio_cobertura_m` (por defecto `1.5 * hex_m`). Calculada por sucursal para acotar el bounding box. `lat/lon` redondeados a 5 decimales, `pct` a 2.

- [ ] **Step 1: Prueba** (agregar a `tests/test_zonas.py`)

```python
from gdt.asignador import Asignador
from gdt.zonas import grilla_dominio

def test_grilla_dominio(clientes_sinteticos, config, rubros):
    asg = Asignador(clientes_sinteticos, config, rubros)
    celdas = grilla_dominio(clientes_sinteticos, asg, hex_m=300)
    assert len(celdas) > 10
    legajos = {c["legajo"] for c in celdas}
    assert legajos <= {"0001", "0002"}                     # nunca HORECA ni DIRECTO
    assert all(set(c) == {"lat", "lon", "legajo", "pct"} for c in celdas)
    # la celda más cercana al centro de P1 es de P1
    mas_cerca = min(celdas, key=lambda c: (c["lat"] + 32.9513) ** 2 + (c["lon"] + 60.6503) ** 2)
    assert mas_cerca["legajo"] == "0001"
```

- [ ] **Step 2: Correr, ver fallar**.

- [ ] **Step 3: Implementar** (agregar al final de `gdt/zonas.py`)

```python
def grilla_dominio(clientes, asignador, hex_m, radio_cobertura_m=None):
    radio = radio_cobertura_m or 1.5 * hex_m
    df = clientes[clientes.tipo.isin(TIPOS_ASIGNABLES)]
    celdas = []
    for sucursal, g in df.groupby("sucursal"):
        proy = Proyector(g.lat.mean(), g.lon.mean())
        x, y = proy.a_metros(g.lat.values, g.lon.values)
        arbol = cKDTree(np.column_stack([x, y]))
        dx, dy = hex_m, hex_m * np.sqrt(3) / 2
        xs = np.arange(x.min() - radio, x.max() + radio + dx, dx)
        ys = np.arange(y.min() - radio, y.max() + radio + dy, dy)
        cx, cy = np.meshgrid(xs, ys)
        cx = cx + (np.arange(len(ys))[:, None] % 2) * dx / 2   # desplaza filas impares
        cx, cy = cx.ravel(), cy.ravel()
        cerca = np.array([len(v) > 0 for v in arbol.query_ball_point(np.column_stack([cx, cy]), r=radio)])
        lat, lon = proy.a_grados(cx[cerca], cy[cerca])
        for la, lo in zip(lat, lon):
            r = asignador.asignar(la, lo, es_horeca=False)
            if r["legajo"]:
                celdas.append(dict(lat=round(float(la), 5), lon=round(float(lo), 5),
                                   legajo=r["legajo"], pct=round(r["pct_ganador"], 2)))
    return celdas
```

- [ ] **Step 4: Correr** — `python -m pytest tests/test_zonas.py -v` → 4 PASS.
- [ ] **Step 5: Chequeo real**: mismo one-liner que en Task 7 pero llamando `grilla_dominio(c, Asignador(c, cfg, {}), 500)`; anotar cantidad de celdas y tiempo. Esperado: 30k–80k celdas, < 3 min. Si supera 5 min, subir `hex_m` a 700 en `config.json`.
- [ ] **Step 6: Commit** — `git add gdt/zonas.py tests/test_zonas.py && git commit -m "feat: grilla hexagonal de dominio"`

---

### Task 9: `gdt/mapa.py`, `static/plantilla.html`, `generar_mapa.py`

**Files:**
- Create: `gdt/mapa.py`, `static/plantilla.html`, `generar_mapa.py`, `tests/test_mapa.py`

**Interfaces:**
- Consumes: `cargar_*`, `Asignador`, `poligonos_por_vendedor`, `grilla_dominio`.
- Produces:
  - `armar_datos(clientes, poligonos, grilla, config) -> dict` con claves: `config`, `sucursales` (lista ordenada), `vendedores` (`{legajo: {nombre, tipo, sucursal, color}}`), `clientes` (`{sucursal: [[lat, lon, legajo, zona, tipo_cliente, nombre], ...]}`), `poligonos` (`{sucursal: [{legajo, n, geometry}]}`), `grilla` (`{sucursal: [[lat, lon, legajo, pct]]}`), `generado` (fecha ISO).
  - `color_para(indice) -> str` hex estable (ángulo dorado sobre HSL).
  - `renderizar(datos, plantilla_path, asignador_js_path) -> str` reemplaza `__DATOS__` y `__ASIGNADOR_JS__`.
  - `generar_mapa.py`: `python generar_mapa.py [--salida mapa.html] [--sin-grilla]`.

- [ ] **Step 1: Prueba**

```python
import json
from pathlib import Path
from gdt.mapa import armar_datos, color_para, renderizar
from gdt.asignador import Asignador
from gdt.zonas import poligonos_por_vendedor, grilla_dominio

RAIZ = Path(__file__).resolve().parents[1]

def test_color_para_estable_y_distinto():
    assert color_para(0) == color_para(0) and color_para(0) != color_para(1)
    assert color_para(3).startswith("#") and len(color_para(3)) == 7

def test_armar_y_renderizar(clientes_sinteticos, config, rubros):
    asg = Asignador(clientes_sinteticos, config, rubros)
    polis = poligonos_por_vendedor(clientes_sinteticos, config["eps_agrupamiento_m"])
    grilla = grilla_dominio(clientes_sinteticos, asg, 300)
    datos = armar_datos(clientes_sinteticos, polis, grilla, config)
    assert datos["sucursales"] == ["Rosario"]
    assert set(datos["vendedores"]) == {"0001", "0002", "0009"}
    assert len(datos["clientes"]["Rosario"]) == 25
    assert datos["clientes"]["Rosario"][0][2] in datos["vendedores"]
    html = renderizar(datos, RAIZ / "static" / "plantilla.html", RAIZ / "static" / "asignador.js")
    assert "__DATOS__" not in html and "__ASIGNADOR_JS__" not in html
    assert "crearAsignador" in html and "L.map" in html and "PLAZA UNO" in html
    json.loads(html.split("const DATOS = ", 1)[1].split(";\n", 1)[0])   # el JSON embebido es válido
```

- [ ] **Step 2: Correr, ver fallar**.

- [ ] **Step 3: Implementar `gdt/mapa.py`**

```python
import colorsys
import json
from datetime import date
from pathlib import Path

def color_para(indice):
    h = (indice * 137.508) % 360 / 360
    s = 0.65 if indice % 2 == 0 else 0.8
    l = 0.45 if indice % 3 else 0.55
    r, g, b = colorsys.hls_to_rgb(h, l, s)
    return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))

def armar_datos(clientes, poligonos, grilla, config):
    sucursales = sorted(clientes.sucursal.unique())
    vend = (clientes.groupby("legajo").agg(nombre=("vendedor", "first"), tipo=("tipo", "first"),
                                          sucursal=("sucursal", "first")).sort_index())
    vendedores = {leg: dict(nombre=r.nombre, tipo=r.tipo, sucursal=r.sucursal, color=color_para(i))
                  for i, (leg, r) in enumerate(vend.iterrows())}
    por_suc = {}
    for suc, g in clientes.groupby("sucursal"):
        por_suc[suc] = [[round(float(a), 6), round(float(b), 6), l, z, t, n] for a, b, l, z, t, n in
                        zip(g.lat, g.lon, g.legajo, g.zona, g.tipo_cliente, g.nombre.fillna(""))]
    polis = {}
    for p in poligonos:
        polis.setdefault(p["sucursal"], []).append(dict(legajo=p["legajo"], n=p["n"], geometry=p["geometry"]))
    gr = {}
    for c in grilla:
        suc = vendedores[c["legajo"]]["sucursal"]
        gr.setdefault(suc, []).append([c["lat"], c["lon"], c["legajo"], c["pct"]])
    return dict(config=config, sucursales=sucursales, vendedores=vendedores, clientes=por_suc,
                poligonos=polis, grilla=gr, generado=date.today().isoformat())

def renderizar(datos, plantilla_path, asignador_js_path):
    plantilla = Path(plantilla_path).read_text(encoding="utf-8")
    js = Path(asignador_js_path).read_text(encoding="utf-8")
    return plantilla.replace("__ASIGNADOR_JS__", js).replace(
        "__DATOS__", json.dumps(datos, ensure_ascii=False, separators=(",", ":")))
```

- [ ] **Step 4: Crear `static/plantilla.html`**

```html
<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GDT · Zonas de vendedores</title>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css">
<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"></script>
<style>
  :root { --panel: #ffffff; --texto: #1f2937; --borde: #e5e7eb; --acento: #2563eb; }
  html, body { margin: 0; height: 100%; font: 13px/1.4 system-ui, Segoe UI, Roboto, sans-serif; color: var(--texto); }
  #mapa { position: absolute; inset: 0; }
  #panel { position: absolute; top: 10px; left: 10px; z-index: 1000; width: 300px; max-height: calc(100% - 20px);
           overflow: auto; background: var(--panel); border: 1px solid var(--borde); border-radius: 8px;
           box-shadow: 0 2px 8px rgba(0,0,0,.15); padding: 10px 12px; }
  #panel h1 { font-size: 15px; margin: 0 0 8px; }
  #panel label { display: block; margin: 6px 0 2px; font-weight: 600; }
  #panel select, #panel input[type=number] { width: 100%; box-sizing: border-box; padding: 4px 6px; }
  .fila { display: flex; gap: 8px; align-items: center; margin: 4px 0; }
  .fila input[type=checkbox] { margin: 0; }
  .sw { display: inline-block; width: 12px; height: 12px; border-radius: 2px; margin-right: 6px; vertical-align: -2px; }
  #leyenda { margin-top: 8px; border-top: 1px solid var(--borde); padding-top: 6px; }
  #leyenda .v { display: flex; align-items: center; gap: 6px; padding: 2px 0; cursor: pointer; }
  #leyenda .v small { color: #6b7280; margin-left: auto; }
  .capas { display: grid; grid-template-columns: 1fr 1fr; gap: 2px 8px; margin: 6px 0; }
  .popup { min-width: 260px; }
  .popup h3 { margin: 0 0 4px; font-size: 14px; }
  .popup table { width: 100%; border-collapse: collapse; font-size: 12px; }
  .popup td { padding: 1px 4px; border-bottom: 1px solid #f1f5f9; }
  .tag { display: inline-block; padding: 0 6px; border-radius: 10px; font-size: 11px; font-weight: 600; color: #fff; }
  .tag.OK { background: #16a34a; } .tag.REVISAR { background: #d97706; } .tag.SIN { background: #6b7280; }
  #pie { position: absolute; bottom: 4px; left: 10px; z-index: 1000; font-size: 11px; color: #4b5563;
         background: rgba(255,255,255,.8); padding: 2px 6px; border-radius: 4px; }
</style>
</head>
<body>
<div id="mapa"></div>
<div id="panel">
  <h1>Zonas de vendedores</h1>
  <label for="sucursal">Sucursal</label>
  <select id="sucursal"></select>
  <label>Capas</label>
  <div class="capas">
    <label class="fila"><input type="checkbox" id="c-clientes" checked> Clientes</label>
    <label class="fila"><input type="checkbox" id="c-grilla"> Grilla dominio</label>
    <label class="fila"><input type="checkbox" id="c-MINORISTA PLAZA" checked> Zonas Plaza</label>
    <label class="fila"><input type="checkbox" id="c-MINORISTA CAMPA" checked> Zonas Campaña</label>
    <label class="fila"><input type="checkbox" id="c-ESPECIAL" checked> Zonas Especial</label>
    <label class="fila"><input type="checkbox" id="c-HORECA"> Zonas HORECA</label>
  </div>
  <label>Simular cliente nuevo (clic en el mapa)</label>
  <div class="fila"><input type="checkbox" id="es-horeca"> <span>Es bar / HORECA</span></div>
  <div class="fila"><span>Radio HORECA (m)</span><input type="number" id="radio" step="100" min="100" style="width:90px"></div>
  <div id="leyenda"></div>
</div>
<div id="pie"></div>

<script>__ASIGNADOR_JS__</script>
<script>
const DATOS = __DATOS__;
</script>
<script>
(function () {
  const cfg = Object.assign({}, DATOS.config);
  const V = DATOS.vendedores;
  const todos = [];
  for (const suc in DATOS.clientes) for (const c of DATOS.clientes[suc]) {
    const v = V[c[2]];
    todos.push({ lat: c[0], lon: c[1], legajo: c[2], vendedor: v.nombre, tipo: v.tipo, zona: c[3], sucursal: suc });
  }
  let asignador = GDT.crearAsignador(todos, cfg);

  const mapa = L.map("mapa", { preferCanvas: true }).setView([-34.0, -61.0], 5);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, attribution: "&copy; OpenStreetMap" }).addTo(mapa);
  const lienzo = L.canvas({ padding: 0.5 });

  const capas = { clientes: L.layerGroup(), grilla: L.layerGroup(), "MINORISTA PLAZA": L.layerGroup(),
                  "MINORISTA CAMPA": L.layerGroup(), "ESPECIAL": L.layerGroup(), "HORECA": L.layerGroup() };
  const ocultos = new Set();   // legajos apagados desde la leyenda
  let sucursalActual = null;

  const sel = document.getElementById("sucursal");
  for (const s of DATOS.sucursales) sel.add(new Option(s, s));

  function hexagono(lat, lon, m) {
    const kx = 111320 * Math.cos(lat * Math.PI / 180), ky = 110540, r = m / Math.sqrt(3);
    const pts = [];
    for (let i = 0; i < 6; i++) {
      const a = Math.PI / 6 + i * Math.PI / 3;
      pts.push([lat + r * Math.sin(a) / ky, lon + r * Math.cos(a) / kx]);
    }
    return pts;
  }

  function dibujar(suc) {
    sucursalActual = suc;
    for (const k in capas) capas[k].clearLayers();
    const cli = DATOS.clientes[suc] || [];
    const bounds = L.latLngBounds([]);
    for (const c of cli) {
      if (ocultos.has(c[2])) continue;
      const v = V[c[2]];
      bounds.extend([c[0], c[1]]);
      L.circleMarker([c[0], c[1]], { renderer: lienzo, radius: 3, color: v.color, fillColor: v.color,
        fillOpacity: 0.85, weight: 0.5 })
        .bindTooltip(`${c[5]}<br>${c[4]}<br>${v.nombre} (${v.tipo}) · ${c[3]}`)
        .addTo(capas.clientes);
    }
    for (const p of (DATOS.poligonos[suc] || [])) {
      if (ocultos.has(p.legajo)) continue;
      const v = V[p.legajo];
      L.geoJSON(p.geometry, { style: { color: v.color, weight: 1.5, fillColor: v.color, fillOpacity: 0.18 } })
        .bindTooltip(`${v.nombre}<br>${v.tipo} · ${p.n} clientes`, { sticky: true })
        .addTo(capas[v.tipo]);
    }
    for (const g of (DATOS.grilla[suc] || [])) {
      if (ocultos.has(g[2])) continue;
      const v = V[g[2]];
      L.polygon(hexagono(g[0], g[1], cfg.hex_m), { renderer: lienzo, stroke: false, fillColor: v.color,
        fillOpacity: 0.25 + 0.35 * g[3], interactive: false }).addTo(capas.grilla);
    }
    if (bounds.isValid()) mapa.fitBounds(bounds.pad(0.05));
    leyenda(suc);
    document.getElementById("pie").textContent =
      `${cli.length} clientes · generado ${DATOS.generado} · k=${cfg.k_vecinos}, HORECA ${cfg.radio_horeca_m} m`;
  }

  function leyenda(suc) {
    const cont = document.getElementById("leyenda");
    const cuenta = {};
    for (const c of DATOS.clientes[suc] || []) cuenta[c[2]] = (cuenta[c[2]] || 0) + 1;
    const legajos = Object.keys(cuenta).sort((a, b) => V[a].tipo.localeCompare(V[b].tipo) || V[a].nombre.localeCompare(V[b].nombre));
    cont.innerHTML = "<b>Vendedores</b> <small>(clic para ocultar/mostrar)</small>";
    for (const l of legajos) {
      const v = V[l];
      const d = document.createElement("div");
      d.className = "v";
      d.style.opacity = ocultos.has(l) ? 0.35 : 1;
      d.innerHTML = `<span class="sw" style="background:${v.color}"></span>${v.nombre}<small>${v.tipo.replace("MINORISTA ", "")} · ${cuenta[l]}</small>`;
      d.onclick = () => { ocultos.has(l) ? ocultos.delete(l) : ocultos.add(l); dibujar(suc); };
      cont.appendChild(d);
    }
  }

  function sincronizarCapas() {
    for (const k in capas) {
      const on = document.getElementById("c-" + k).checked;
      if (on && !mapa.hasLayer(capas[k])) capas[k].addTo(mapa);
      if (!on && mapa.hasLayer(capas[k])) mapa.removeLayer(capas[k]);
    }
  }
  for (const k in capas) document.getElementById("c-" + k).addEventListener("change", sincronizarCapas);
  sel.addEventListener("change", () => dibujar(sel.value));
  document.getElementById("radio").value = cfg.radio_horeca_m;
  document.getElementById("radio").addEventListener("change", (e) => {
    cfg.radio_horeca_m = Number(e.target.value) || cfg.radio_horeca_m;
    asignador = GDT.crearAsignador(todos, cfg);
  });

  let marcador = null;
  mapa.on("click", (e) => {
    const esHoreca = document.getElementById("es-horeca").checked;
    const r = asignador.asignar(e.latlng.lat, e.latlng.lng, esHoreca);
    if (marcador) marcador.remove();
    const tag = r.confianza === "SIN DATOS" ? "SIN" : r.confianza;
    const vecinos = r.vecinos.slice(0, 15).map(v =>
      `<tr><td><span class="sw" style="background:${(V[v.legajo]||{}).color||'#999'}"></span>${v.vendedor}</td><td>${v.zona}</td><td style="text-align:right">${Math.round(v.dist_m)} m</td></tr>`).join("");
    const html = `<div class="popup">
      <h3>${r.vendedor || "Sin asignar"} <span class="tag ${tag}">${r.confianza}</span></h3>
      <div>Legajo <b>${r.legajo}</b> · ${r.tipo_vendedor} · Zona <b>${r.zona}</b> · ${r.sucursal}</div>
      <div>${r.motivo} · ${r.pct_ganador != null ? Math.round(r.pct_ganador * 100) + "% del puntaje" : ""}</div>
      ${r.segundo_legajo ? `<div>2º: ${r.segundo_vendedor} (${r.segundo_legajo})</div>` : ""}
      <div style="margin-top:4px;color:#6b7280">${e.latlng.lat.toFixed(6)}, ${e.latlng.lng.toFixed(6)}${esHoreca ? " · simulado como HORECA" : ""}</div>
      <details><summary>Vecinos que votaron</summary><table>${vecinos}</table></details></div>`;
    marcador = L.marker(e.latlng).addTo(mapa).bindPopup(html, { maxWidth: 360 }).openPopup();
  });

  sincronizarCapas();
  sel.value = DATOS.sucursales.includes("Rosario") ? "Rosario" : DATOS.sucursales[0];
  dibujar(sel.value);
})();
</script>
</body>
</html>
```

- [ ] **Step 5: Crear `generar_mapa.py`**

```python
"""Genera mapa.html con zonas por vendedor, grilla de dominio y asignador interactivo."""
import argparse
import sys
import time
from pathlib import Path

from gdt.asignador import Asignador
from gdt.datos import cargar_clientes, cargar_config, cargar_rubros
from gdt.mapa import armar_datos, renderizar
from gdt.zonas import grilla_dominio, poligonos_por_vendedor

RAIZ = Path(__file__).resolve().parent

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--salida", default="mapa.html")
    ap.add_argument("--sin-grilla", action="store_true", help="omite la grilla de dominio (más rápido)")
    ap.add_argument("--clientes", default="base_clientes.csv")
    ap.add_argument("--zonas", default="zonas_vendedores.csv")
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--rubros", default="rubros.csv")
    a = ap.parse_args(argv)

    t0 = time.time()
    cfg = cargar_config(a.config)
    clientes, descartados = cargar_clientes(a.clientes, a.zonas)
    print(f"{len(clientes)} clientes geolocalizados; {len(descartados)} descartados sin coordenadas válidas")
    print(descartados.groupby("sucursal").size().sort_values(ascending=False).to_string())
    asg = Asignador(clientes, cfg, cargar_rubros(a.rubros))
    polis = poligonos_por_vendedor(clientes, cfg["eps_agrupamiento_m"])
    print(f"{len(polis)} polígonos ({time.time()-t0:.0f} s)")
    grilla = [] if a.sin_grilla else grilla_dominio(clientes, asg, cfg["hex_m"])
    print(f"{len(grilla)} celdas de grilla ({time.time()-t0:.0f} s)")
    html = renderizar(armar_datos(clientes, polis, grilla, cfg), RAIZ / "static" / "plantilla.html",
                      RAIZ / "static" / "asignador.js")
    Path(a.salida).write_text(html, encoding="utf-8")
    print(f"-> {a.salida} ({Path(a.salida).stat().st_size/1e6:.1f} MB, {time.time()-t0:.0f} s)")
    return 0

if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 6: Correr pruebas** — `python -m pytest tests/test_mapa.py -v` → 2 PASS. Luego toda la suite: `python -m pytest -q`.

- [ ] **Step 7: Generar el mapa real**

```bash
python generar_mapa.py
```
Expected: `mapa.html` de 10–25 MB. Abrirlo en el navegador (`start mapa.html`): selector de sucursal, puntos, polígonos por tipo, grilla al tildar, clic muestra popup con vendedor. Si el archivo supera 40 MB o el navegador se traba, subir `hex_m` a 700 y regenerar.

- [ ] **Step 8: Commit** — `git add gdt/mapa.py static/plantilla.html generar_mapa.py tests/test_mapa.py && git commit -m "feat: mapa Leaflet con zonas, grilla y asignador interactivo"`

---

### Task 10: Verificación end-to-end y README

**Files:**
- Create: `README.md`, `ejemplo_nuevos.csv`

- [ ] **Step 1: Crear `ejemplo_nuevos.csv`** con 5 casos reales de prueba (utf-8-sig, `;`):

```
nombre;direccion;lat;lon;rubro
Bar Centro Rosario;Córdoba 1200, Rosario;-32.9442;-60.6395;bar
Kiosco Pichincha;Ov. Lagos 300, Rosario;-32.9350;-60.6560;kiosco
Autoservicio Palermo;Thames 1500, CABA;-34.5890;-58.4310;autoservicio
Peluquería desconocida;Alsina 100, Bahía Blanca;-38.7180;-62.2660;peluqueria
Bar aislado;Ruta 33 km 500;-33.6000;-62.2000;bar
```

- [ ] **Step 2: Correr el CLI y revisar la salida**

```bash
python asignar.py ejemplo_nuevos.csv
```
Expected: `ejemplo_nuevos_asignados.csv` con 5 filas; el bar de Rosario centro → vendedor HORECA de Rosario; el kiosco → MINORISTA PLAZA/CAMPA de Rosario; el autoservicio de Palermo → ESPECIAL o PLAZA de Buenos Aires; la peluquería → motivo contiene "rubro desconocido"; el bar aislado → `REVISAR`. Anotar los resultados reales en el README.

- [ ] **Step 3: Escribir `README.md`** (uso: regenerar mapa, asignar CSV, editar `rubros.csv` y `config.json`, qué significa cada columna de salida, limitaciones).

- [ ] **Step 4: Suite completa** — `python -m pytest -q` → todo PASS.
- [ ] **Step 5: Commit** — `git add README.md ejemplo_nuevos.csv && git commit -m "docs: README y ejemplo de asignación"`

---

## Self-review

- **Cobertura del spec**: limpieza (T3), regla 1–4 (T4), salida CSV (T5), JS + paridad (T6), polígonos con agrupamiento (T7), grilla (T8), mapa con capas/leyenda/popup/tilde HORECA/radio (T9), rubros editable y config (T1), reporte de descartes por sucursal (T9 `generar_mapa.py`). Fuera de alcance respetado.
- **Tipos consistentes**: `Asignador.asignar` devuelve `dist_vecino_m`, `pct_ganador`, etc. usados igual en `asignar_lote`, `grilla_dominio`, `asignador.js` y la plantilla. `poligonos_por_vendedor` devuelve `sucursal`, consumido por `armar_datos`. `grilla_dominio` devuelve `{lat, lon, legajo, pct}`, consumido por `armar_datos` como `[lat, lon, legajo, pct]` y por la plantilla como `g[0..3]`.
- **Sin placeholders**: todos los pasos tienen código o comando concreto.
