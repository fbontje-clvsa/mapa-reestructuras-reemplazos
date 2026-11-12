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


def directos_de(zonas):
    """{sucursal: [{legajo, nombre}]} con los vendedores DIRECTO de la planilla de zonas (sin legajos repetidos,
    por legajo). Acepta el DataFrame de cargar_zonas o el dict ya armado."""
    if zonas is None:
        return {}
    if isinstance(zonas, dict):
        return zonas
    d = zonas[zonas["tipo"] == "DIRECTO"].drop_duplicates(["sucursal", "legajo"]).sort_values("legajo")
    out = {}
    for r in d.itertuples():
        out.setdefault(r.sucursal, []).append(dict(legajo=r.legajo, nombre=r.vendedor))
    return out


def armar_datos(clientes, poligonos, grilla, config, sin_coord=None, planes=None, planes_info=None, zonas=None):
    # Solo vendedores que van al mapa: los asignables mas HORECA. DIRECTO/EJEC nunca participan.
    clientes = clientes[clientes.tipo.isin(TIPOS_ASIGNABLES | {TIPO_HORECA})]
    sucursales = sorted(clientes.sucursal.unique())
    if "supervisor" not in clientes.columns:
        clientes = clientes.assign(supervisor="")
    vend = (clientes.groupby("legajo").agg(nombre=("vendedor", "first"), tipo=("tipo", "first"),
                                           sucursal=("sucursal", "first"), supervisor=("supervisor", "first"))
            .reset_index().sort_values(["sucursal", "legajo"]))
    # El indice de color es la posicion DENTRO de la sucursal, no la global: en el mapa se compara
    # un vendedor contra los de su misma sucursal, asi que ahi es donde los colores deben separarse.
    vend["idx"] = vend.groupby("sucursal").cumcount()
    vendedores = {r.legajo: dict(nombre=r.nombre, tipo=r.tipo, sucursal=r.sucursal,
                                 supervisor=r.supervisor or "", color=color_para(int(r.idx)))
                  for r in vend.itertuples()}
    plan_de = {}
    if planes is not None and len(planes):
        plan_de = {c: (d, int(i)) for c, d, i in zip(planes["cliente"], planes["dias"], planes["intervalo"])}
    por_suc = {}
    for suc, g in clientes.groupby("sucursal"):
        # fillna en todo texto: un NaN se serializaria como el literal NaN, que no es JSON valido.
        ciudad = g.ciudad.fillna("") if "ciudad" in g.columns else [""] * len(g)
        calle = g.calle.fillna("") if "calle" in g.columns else [""] * len(g)
        kilos = g.kilos_12m.fillna(0) if "kilos_12m" in g.columns else [0.0] * len(g)
        frec = g.frec_visita.fillna(0) if "frec_visita" in g.columns else [0] * len(g)
        pc = g.plaza_campana.fillna("") if "plaza_campana" in g.columns else [""] * len(g)
        # Plan de visitas por codigo de cliente: dias (lista de enteros) e intervalo en semanas (0 = sin plan).
        dias = [[int(d) for d in plan[0].split(";")] if plan else [] for plan in (plan_de.get(c) for c in g.cliente)]
        interv = [plan[1] if plan else 0 for plan in (plan_de.get(c) for c in g.cliente)]
        # Posiciones 7 a 10 (codigo, calle, kilos 12 meses, frecuencia) las usa el modulo de reemplazos, la 11
        # (plaza o campana del cliente) los filtros, y la 12 y 13 (dias de visita, intervalo) el plan de visitas;
        # van al final para no mover los indices de la plantilla.
        por_suc[suc] = [[round(float(a), 6), round(float(b), 6), l, z, t, n, ci, cod, ca, round(float(kg), 1), int(fr), p, di, iv]
                        for a, b, l, z, t, n, ci, cod, ca, kg, fr, p, di, iv in
                        zip(g.lat, g.lon, g.legajo.fillna(""), g.zona.fillna(""), g.tipo_cliente.fillna(""),
                            g.nombre.fillna(""), ciudad, g.cliente.fillna(""), calle, kilos, frec, pc, dias, interv)]
    polis = {}
    for p in poligonos:
        polis.setdefault(p["sucursal"], []).append(dict(legajo=p["legajo"], n=p["n"], geometry=p["geometry"]))
    gr = {}
    for c in grilla:
        suc = vendedores[c["legajo"]]["sucursal"]
        gr.setdefault(suc, []).append([c["lat"], c["lon"], c["legajo"], c["pct"]])
    return dict(config=config, sucursales=sucursales, vendedores=vendedores, clientes=por_suc,
                poligonos=polis, grilla=gr, sin_coord=dict(sin_coord or {}), generado=date.today().isoformat(),
                planes_info=dict(planes_info or {"fuente": "sin datos", "fecha": ""}), directos=directos_de(zonas))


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
