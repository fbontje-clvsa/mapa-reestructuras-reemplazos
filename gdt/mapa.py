"""Arma la estructura de datos del mapa y la inyecta en la plantilla HTML."""
import colorsys
import json
from datetime import date
from pathlib import Path

from gdt.datos import TIPOS_ASIGNABLES, TIPO_HORECA


def color_para(indice):
    """Color estable para el vendedor numero `indice` DENTRO de su sucursal.

    El angulo aureo separa los tonos y la escalera de luminosidad de 4 pasos evita que dos
    vendedores vecinos en el orden queden casi identicos (el mapa se mira de a una sucursal).
    """
    h = (indice * 137.508) % 360 / 360
    s = 0.65 if indice % 2 == 0 else 0.8
    l = (0.35, 0.45, 0.55, 0.65)[indice % 4]
    r, g, b = colorsys.hls_to_rgb(h, l, s)
    return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))


def armar_datos(clientes, poligonos, grilla, config, sin_coord=None):
    # Solo vendedores que van al mapa: los asignables mas HORECA. DIRECTO/EJEC nunca participan.
    clientes = clientes[clientes.tipo.isin(TIPOS_ASIGNABLES | {TIPO_HORECA})]
    sucursales = sorted(clientes.sucursal.unique())
    vend = (clientes.groupby("legajo").agg(nombre=("vendedor", "first"), tipo=("tipo", "first"),
                                           sucursal=("sucursal", "first"))
            .reset_index().sort_values(["sucursal", "legajo"]))
    # El indice de color es la posicion DENTRO de la sucursal, no la global: en el mapa se compara
    # un vendedor contra los de su misma sucursal, asi que ahi es donde los colores deben separarse.
    vend["idx"] = vend.groupby("sucursal").cumcount()
    vendedores = {r.legajo: dict(nombre=r.nombre, tipo=r.tipo, sucursal=r.sucursal,
                                 color=color_para(int(r.idx)))
                  for r in vend.itertuples()}
    por_suc = {}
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
    polis = {}
    for p in poligonos:
        polis.setdefault(p["sucursal"], []).append(dict(legajo=p["legajo"], n=p["n"], geometry=p["geometry"]))
    gr = {}
    for c in grilla:
        suc = vendedores[c["legajo"]]["sucursal"]
        gr.setdefault(suc, []).append([c["lat"], c["lon"], c["legajo"], c["pct"]])
    return dict(config=config, sucursales=sucursales, vendedores=vendedores, clientes=por_suc,
                poligonos=polis, grilla=gr, sin_coord=dict(sin_coord or {}), generado=date.today().isoformat())


def renderizar(datos, plantilla_path, asignador_js_path, reemplazos_js_path):
    plantilla = Path(plantilla_path).read_text(encoding="utf-8")
    js = Path(asignador_js_path).read_text(encoding="utf-8")
    js_reemp = Path(reemplazos_js_path).read_text(encoding="utf-8")
    # "<\/" es JSON valido y evita que un nombre con "</script>" corte el bloque de datos.
    embebido = json.dumps(datos, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return (plantilla.replace("__ASIGNADOR_JS__", js).replace("__REEMPLAZOS_JS__", js_reemp)
            .replace("__DATOS__", embebido))
