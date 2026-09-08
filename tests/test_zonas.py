import numpy as np
from shapely.geometry import shape, Point

from gdt.asignador import Asignador
from gdt.zonas import agrupar_por_cercania, poligonos_por_vendedor, grilla_dominio


def test_agrupar_dos_grupos():
    x = np.array([0, 100, 200, 5000, 5100])
    y = np.zeros(5)
    lab = agrupar_por_cercania(x, y, eps_m=1000)
    assert lab[0] == lab[1] == lab[2] and lab[3] == lab[4] and lab[0] != lab[3]


def test_poligonos_por_vendedor(clientes_sinteticos):
    polis = poligonos_por_vendedor(clientes_sinteticos, eps_m=3000)
    legajos = {p["legajo"] for p in polis}
    assert legajos == {"0001", "0002", "0009"}          # DIRECTO excluido
    p1 = next(p for p in polis if p["legajo"] == "0001")
    assert p1["n"] == 10 and p1["tipo"] == "MINORISTA PLAZA"
    geom = shape(p1["geometry"])
    assert geom.is_valid and geom.contains(Point(-60.6500, -32.9505))
    # el polígono de P1 no debe abarcar a los clientes de C1 (1.1 km al este)
    assert not geom.contains(Point(-60.638, -32.951))


def test_grupos_separados_no_se_unen(clientes_sinteticos):
    # Con eps chico, P1 y C1 son del mismo vendedor ficticio -> deben salir 2 polígonos
    df = clientes_sinteticos.copy()
    df.loc[df.legajo == "0002", ["legajo", "vendedor", "tipo"]] = ["0001", "PLAZA UNO", "MINORISTA PLAZA"]
    polis = [p for p in poligonos_por_vendedor(df, eps_m=500) if p["legajo"] == "0001"]
    assert len(polis) == 2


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
