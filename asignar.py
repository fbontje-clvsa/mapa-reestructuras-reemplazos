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
