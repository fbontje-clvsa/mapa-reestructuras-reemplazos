import json
import unicodedata
from pathlib import Path

import pandas as pd

TIPOS_ASIGNABLES = {"MINORISTA PLAZA", "MINORISTA CAMPA", "ESPECIAL"}
TIPO_HORECA = "HORECA"
LAT_MIN, LAT_MAX = -56.0, -21.0
LON_MIN, LON_MAX = -74.0, -53.0
COLUMNAS_CLIENTES = ["cliente", "nombre", "tipo_cliente", "lat", "lon", "zona",
                     "legajo", "vendedor", "tipo", "sucursal", "ciudad", "calle", "kilos_12m", "frec_visita",
                     "plaza_campana", "supervisor"]
SIN_SUPERVISOR = "Sin supervisor asignado"   # la planilla de zonas trae "Apellido Nombre" como relleno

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
    z = pd.read_csv(path, dtype=str, encoding="utf-8-sig").fillna("")
    z = z.rename(columns={"NOMBRE_ZONA": "nombre_zona", "ZONA": "zona", "LEGAJO_VENDEDOR": "legajo",
                          "NOMBRE_VENDEDOR": "vendedor", "TIPO_VENDEDOR": "tipo", "SUCURSAL": "sucursal",
                          "NOMBRE_SUPERVISOR": "supervisor"})
    if "supervisor" not in z.columns:
        z["supervisor"] = ""
    for c in ["nombre_zona", "zona", "legajo", "vendedor", "tipo", "sucursal", "supervisor"]:
        z[c] = z[c].str.strip()
    z.loc[z["supervisor"].isin(["", "Apellido Nombre"]), "supervisor"] = SIN_SUPERVISOR
    return z[["nombre_zona", "zona", "legajo", "vendedor", "tipo", "sucursal", "supervisor"]]

def limpiar_coordenadas(df, col_lat="latitud", col_lon="longitud"):
    lat = pd.to_numeric(df[col_lat], errors="coerce")
    lon = pd.to_numeric(df[col_lon], errors="coerce")
    ok = lat.between(LAT_MIN, LAT_MAX) & lon.between(LON_MIN, LON_MAX)
    limpio = df[ok].copy()
    limpio["lat"] = lat[ok].astype(float)
    limpio["lon"] = lon[ok].astype(float)
    return limpio, df[~ok].copy()

def cargar_clientes(path_clientes, path_zonas):
    c = pd.read_csv(path_clientes, dtype=str, encoding="utf-8-sig", low_memory=False)
    ok, descartados = limpiar_coordenadas(c)
    z = cargar_zonas(path_zonas)
    m = ok.merge(z, left_on="zona_ventas", right_on="nombre_zona", how="left", suffixes=("", "_zona"))
    m["sucursal"] = m["sucursal_zona"].where(m["sucursal_zona"].notna() & (m["sucursal_zona"] != ""),
                                             m["sucursal"])
    if "vendedor_zona" in m.columns:
        # zonas es la unica fuente confiable para vendedor: en base_clientes.csv las columnas
        # "vendedor" y "legajo_vendedor" estan cruzadas (vendedor trae un legajo), asi que nunca
        # se debe usar el valor propio del cliente.
        m["vendedor"] = m["vendedor_zona"]
    if "ciudad" not in m.columns:
        m["ciudad"] = ""
    # La ciudad define la regla HORECA: normalizada para comparar (mayúsculas, sin espacios).
    m["ciudad"] = m["ciudad"].fillna("").astype(str).str.strip().str.upper()
    # La calle solo viaja al export de reemplazos; se conserva tal cual viene.
    m["calle"] = m["calle"].fillna("").astype(str).str.strip() if "calle" in m.columns else ""
    # Datos comerciales que muestra el módulo de reemplazos: kilos de 12 meses (negativos = devoluciones,
    # se conservan) y frecuencia de visita.
    kilos = m["VENTAS_KILOS_ULT12_MESES"] if "VENTAS_KILOS_ULT12_MESES" in m.columns else pd.Series(0.0, index=m.index)
    m["kilos_12m"] = pd.to_numeric(kilos, errors="coerce").fillna(0.0).astype(float)
    frec = m["frec_visita"] if "frec_visita" in m.columns else pd.Series(0, index=m.index)
    m["frec_visita"] = pd.to_numeric(frec, errors="coerce").fillna(0).astype(int)
    # Plaza o Campaña del cliente (no confundir con el tipo de su vendedor).
    pc = m["plaza_campana"] if "plaza_campana" in m.columns else pd.Series("", index=m.index)
    m["plaza_campana"] = pc.fillna("").astype(str).str.strip().str.upper()
    if "supervisor" not in m.columns:
        m["supervisor"] = SIN_SUPERVISOR
    m["supervisor"] = m["supervisor"].fillna(SIN_SUPERVISOR)
    m = m[m["tipo"].isin(TIPOS_ASIGNABLES | {TIPO_HORECA})]
    clientes = m[COLUMNAS_CLIENTES].reset_index(drop=True)
    return clientes, descartados


def contar_sin_coordenadas(descartados, path_zonas) -> dict:
    """Clientes sin coordenadas válidas por legajo. El legajo sale de zonas_vendedores vía
    zona_ventas == NOMBRE_ZONA (las columnas vendedor/legajo_vendedor de la base están cruzadas)."""
    if descartados.empty or "zona_ventas" not in descartados.columns:
        return {}
    z = cargar_zonas(path_zonas)
    m = descartados[["zona_ventas"]].merge(z[["nombre_zona", "legajo"]], left_on="zona_ventas",
                                           right_on="nombre_zona", how="inner")
    return {str(k): int(v) for k, v in m.groupby("legajo").size().items()}
