import json
from pathlib import Path

from gdt.asignador import Asignador
from gdt.mapa import armar_datos, color_para, renderizar
from gdt.zonas import grilla_dominio, poligonos_por_vendedor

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
    json.loads(html.split("const DATOS = ", 1)[1].split(";\n", 1)[0])   # el JSON embebido es valido
