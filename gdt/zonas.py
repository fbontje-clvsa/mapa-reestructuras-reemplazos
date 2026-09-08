import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from shapely import concave_hull
from shapely.geometry import MultiPoint, mapping
from shapely.ops import transform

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
