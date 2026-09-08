"""Asigna un vendedor (legajo) a cada negocio nuevo de un CSV/Excel con lat, lon y rubro.

Uso:  python asignar.py nuevos.csv [salida.csv] [--lat COL --lon COL --rubro COL]
"""
import argparse
import re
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
SEPARADORES = (";", ",", "\t")
COMA_DECIMAL = re.compile(r"^\s*-?\d+,\d+\s*$")

def detectar_columna(df, candidatos):
    por_nombre = {c.strip().lower(): c for c in df.columns}
    for cand in candidatos:
        if cand in por_nombre:
            return por_nombre[cand]
    raise SystemExit(f"No encuentro una columna para {candidatos}. Columnas: {list(df.columns)}. "
                     f"Usá --lat/--lon/--rubro para indicarla.")

def validar_columna(df, nombre):
    """Resuelve una columna pedida a mano con --lat/--lon/--rubro (sin distinguir mayúsculas)."""
    por_nombre = {c.strip().lower(): c for c in df.columns}
    real = por_nombre.get(str(nombre).strip().lower())
    if real is None:
        raise SystemExit(f"No encuentro la columna '{nombre}' en el archivo. "
                         f"Columnas: {list(df.columns)}")
    return real

def leer_entrada(path):
    path = Path(path)
    ilegible = f"No pude leer {path}: archivo vacío o separador no reconocido (usá ; o ,)"
    try:
        if path.suffix.lower() in (".xlsx", ".xlsm", ".xls"):
            return pd.read_excel(path, dtype=str)
        for enc in ("utf-8-sig", "latin-1"):
            try:
                # Separador acotado a ; , y tab: el sniffer automático inventa separadores raros.
                for sep in SEPARADORES:
                    try:
                        df = pd.read_csv(path, sep=sep, dtype=str, encoding=enc)
                    except (pd.errors.EmptyDataError, pd.errors.ParserError):
                        continue
                    if len(df.columns) > 1:
                        return df
            except UnicodeDecodeError:
                continue        # el archivo no es utf-8: probamos latin-1
            raise SystemExit(ilegible)
    except FileNotFoundError:
        raise SystemExit(f"No existe el archivo {path}")
    raise SystemExit(ilegible)

def normalizar_decimales(df, columnas):
    """Devuelve una copia con la coma decimal ('-32,9442') pasada a punto en esas columnas."""
    salida = df.copy()
    for c in columnas:
        salida[c] = df[c].map(lambda v: v.strip().replace(",", ".")
                              if isinstance(v, str) and COMA_DECIMAL.match(v) else v)
    return salida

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
    col_lat = validar_columna(df, a.lat) if a.lat else detectar_columna(df, CANDIDATOS["lat"])
    col_lon = validar_columna(df, a.lon) if a.lon else detectar_columna(df, CANDIDATOS["lon"])
    col_rubro = validar_columna(df, a.rubro) if a.rubro else detectar_columna(df, CANDIDATOS["rubro"])
    df = normalizar_decimales(df, [col_lat, col_lon])

    clientes, _ = cargar_clientes(a.clientes, a.zonas)
    asg = Asignador(clientes, cargar_config(a.config), cargar_rubros(a.rubros))
    out = asg.asignar_lote(df, col_lat, col_lon, col_rubro)

    salida = Path(a.salida) if a.salida else Path(a.entrada).with_name(Path(a.entrada).stem + "_asignados.csv")
    out.to_csv(salida, sep=";", index=False, encoding="utf-8-sig")
    print(f"{len(out)} filas -> {salida}")
    print(out["confianza"].value_counts().to_string())
    sin_datos = out.loc[out["confianza"] == "SIN DATOS", "motivo"]
    n_invalidas = int((sin_datos == "coordenadas inválidas").sum())
    n_fuera = int((sin_datos == "coordenadas fuera de Argentina").sum())
    print(f"Coordenadas inválidas: {n_invalidas}; fuera de Argentina: {n_fuera}")
    if n_invalidas or n_fuera:
        print("Revisá el separador decimal (se aceptan '.' o ',', no el separador de miles) "
              "y que las columnas de latitud y longitud no estén invertidas.")
    print("Por vendedor:"); print(out.groupby(["legajo", "vendedor"]).size().sort_values(ascending=False).head(20).to_string())
    return 0

if __name__ == "__main__":
    sys.exit(main())
