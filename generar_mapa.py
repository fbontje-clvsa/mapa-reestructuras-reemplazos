"""Genera mapa.html con zonas por vendedor, grilla de dominio y asignador interactivo."""
import argparse
import sys
import time
from pathlib import Path

from gdt.asignador import Asignador
from gdt.datos import cargar_clientes, cargar_config, cargar_rubros, cargar_zonas, contar_sin_coordenadas
from gdt.mapa import armar_datos, renderizar
from gdt.planes import cargar_planes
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
    ap.add_argument("--sin-planes", action="store_true", help="no consulta BigQuery ni lee la copia del plan de visitas")
    ap.add_argument("--planes-cache", default="planes_cache.csv", help="copia local del plan de visitas")
    a = ap.parse_args(argv)

    t0 = time.time()
    cfg = cargar_config(a.config)
    clientes, descartados = cargar_clientes(a.clientes, a.zonas)
    print(f"{len(clientes)} clientes geolocalizados; {len(descartados)} descartados sin coordenadas válidas")
    print(descartados.groupby("sucursal").size().sort_values(ascending=False).to_string())
    sin_coord = contar_sin_coordenadas(descartados, a.zonas)
    # Conteo barato de filas del CSV (una linea por cliente) para saber cuantos con coordenadas
    # validas quedaron afuera por el tipo de vendedor (DIRECTO, EJEC DE CUENTAS o sin tipo).
    total_filas = sum(1 for _ in open(a.clientes, encoding="utf-8-sig")) - 1
    print(f"{total_filas - len(descartados) - len(clientes)} clientes con coordenadas válidas "
          f"quedaron fuera por el tipo de vendedor (DIRECTO, EJEC DE CUENTAS o sin tipo)")
    asg = Asignador(clientes, cfg, cargar_rubros(a.rubros))
    polis = poligonos_por_vendedor(clientes, cfg["eps_agrupamiento_m"])
    print(f"{len(polis)} polígonos ({time.time()-t0:.0f} s)")
    grilla = [] if a.sin_grilla else grilla_dominio(clientes, asg, cfg["hex_m"])
    print(f"{len(grilla)} celdas de grilla ({time.time()-t0:.0f} s)")
    if a.sin_planes:
        planes, info = None, {"fuente": "sin datos", "fecha": ""}
    else:
        planes, info = cargar_planes(a.planes_cache)
        con_plan = int(clientes.cliente.isin(planes.cliente).sum())
        print(f"Plan de visitas ({info['fuente']}{' al ' + info['fecha'] if info['fecha'] else ''}): "
              f"{con_plan} de {len(clientes)} clientes del mapa tienen plan")
    datos = armar_datos(clientes, polis, grilla, cfg, sin_coord, planes, info, cargar_zonas(a.zonas))
    html = renderizar(datos, RAIZ / "static" / "plantilla.html",
                      RAIZ / "static" / "asignador.js", RAIZ / "static" / "reemplazos.js", RAIZ / "static" / "filtros.js",
                      RAIZ / "static" / "reestructura.js")
    Path(a.salida).write_text(html, encoding="utf-8")
    print(f"-> {a.salida} ({Path(a.salida).stat().st_size/1e6:.1f} MB, {time.time()-t0:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
