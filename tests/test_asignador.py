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
    vacio = pd.DataFrame(columns=["cliente", "nombre", "tipo_cliente", "lat", "lon", "zona",
                                   "legajo", "vendedor", "tipo", "sucursal"])
    r = Asignador(vacio, config, rubros).asignar(-32.95, -60.65, "kiosco")
    assert r["confianza"] == "SIN DATOS" and r["legajo"] == ""


def test_lote(asg):
    df = pd.DataFrame({"nombre": ["a", "b"], "lat": [-32.9505, -32.9520], "lon": [-60.65, -60.65],
                        "rubro": ["kiosco", "bar"]})
    out = asg.asignar_lote(df, "lat", "lon", "rubro")
    assert list(out.columns) == ["nombre", "lat", "lon", "rubro"] + COLUMNAS_SALIDA
    assert list(out.legajo) == ["0001", "0009"]
