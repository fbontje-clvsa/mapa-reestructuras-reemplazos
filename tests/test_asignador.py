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
    assert r["motivo"].endswith("de 15 clientes cercanos son de este vendedor")
    assert r["ciudad"] == "ROSARIO"


def test_directo_no_vota(asg):
    r = asg.asignar(-32.9500, -60.6500, "kiosco")
    assert all(v["legajo"] != "0099" for v in r["vecinos"])


def test_bar_en_ciudad_con_horeca_va_a_horeca(asg):
    r = asg.asignar(-32.9520, -60.6500, "bar")
    assert r["legajo"] == "0009" and r["tipo_vendedor"] == "HORECA"
    assert r["motivo"].startswith("HORECA atiende ROSARIO (5 clientes)")
    assert r["ciudad"] == "ROSARIO"


def test_bar_lejos_pero_en_ciudad_con_horeca_va_a_horeca(asg):
    # 3 km al sur de todo, pero los clientes más cercanos son de ROSARIO, donde hay HORECA:
    # la ciudad manda, no la distancia.
    r = asg.asignar(-32.98, -60.65, "bar")
    assert r["legajo"] == "0009" and r["ciudad"] == "ROSARIO"


def test_bar_en_ciudad_sin_horeca_va_a_minorista(asg):
    # cerca de CAMPA (FUNES, sin HORECA) aunque el HORECA de ROSARIO esté a solo 1.1 km
    r = asg.asignar(-32.9520, -60.6380, "bar")
    assert r["legajo"] == "0002" and r["tipo_vendedor"] == "MINORISTA CAMPA"
    assert r["ciudad"] == "FUNES" and "sin HORECA en FUNES" in r["motivo"]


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
                                   "legajo", "vendedor", "tipo", "sucursal", "ciudad"])
    r = Asignador(vacio, config, rubros).asignar(-32.95, -60.65, "kiosco")
    assert r["confianza"] == "SIN DATOS" and r["legajo"] == ""


def test_lote(asg):
    df = pd.DataFrame({"nombre": ["a", "b"], "lat": [-32.9505, -32.9520], "lon": [-60.65, -60.65],
                        "rubro": ["kiosco", "bar"]})
    out = asg.asignar_lote(df, "lat", "lon", "rubro")
    assert list(out.columns) == ["nombre", "lat", "lon", "rubro"] + COLUMNAS_SALIDA
    assert list(out.legajo) == ["0001", "0009"]


def test_lote_columnas_colisionan_con_salida(asg):
    # El df de entrada ya trae "legajo" y "zona": no deben chocar con las columnas de salida.
    df = pd.DataFrame({"nombre": ["a", "b"], "lat": [-32.9505, -32.9520], "lon": [-60.65, -60.65],
                        "rubro": ["kiosco", "bar"], "legajo": ["ENT-1", "ENT-2"],
                        "zona": ["ZONA-ENTRADA-1", "ZONA-ENTRADA-2"]})
    out = asg.asignar_lote(df, "lat", "lon", "rubro")
    assert list(out.columns) == ["nombre", "lat", "lon", "rubro", "legajo_entrada",
                                  "zona_entrada"] + COLUMNAS_SALIDA
    assert isinstance(out.legajo, pd.Series)
    assert list(out.legajo) == ["0001", "0009"]
    assert list(out.legajo_entrada) == ["ENT-1", "ENT-2"]
    assert list(out.zona_entrada) == ["ZONA-ENTRADA-1", "ZONA-ENTRADA-2"]


def test_desempate_determinista_por_legajo(config, rubros):
    # Dos vendedores distintos con un cliente cada uno exactamente en el punto consultado:
    # mismo peso, mismo puntaje total → debe ganar el legajo menor lexicográficamente.
    lat, lon = -32.9000, -60.9000
    filas = [
        dict(cliente="X1", nombre="X1", tipo_cliente="TRADICIONAL", lat=lat, lon=lon,
             zona="Z-Y", legajo="0005", vendedor="V5", tipo="MINORISTA PLAZA", sucursal="Rosario"),
        dict(cliente="X2", nombre="X2", tipo_cliente="TRADICIONAL", lat=lat, lon=lon,
             zona="Z-X", legajo="0003", vendedor="V3", tipo="MINORISTA PLAZA", sucursal="Rosario"),
    ]
    df = pd.DataFrame(filas)
    r = Asignador(df, config, rubros).asignar(lat, lon, "kiosco")
    assert r["legajo"] == "0003"
    assert r["segundo_legajo"] == "0005"


def test_zona_mayoria_gana(config, rubros):
    # Un único vendedor (0007) con 3 vecinos en Z-A y 2 en Z-B → gana Z-A por mayoría.
    lat0, lon0 = -32.800, -60.800
    zonas = ["Z-A", "Z-A", "Z-A", "Z-B", "Z-B"]
    filas = [dict(cliente=f"A{i}", nombre=f"A{i}", tipo_cliente="TRADICIONAL",
                  lat=lat0 + (i + 1) * 0.0001, lon=lon0, zona=z, legajo="0007", vendedor="V7",
                  tipo="MINORISTA PLAZA", sucursal="Rosario") for i, z in enumerate(zonas)]
    df = pd.DataFrame(filas)
    r = Asignador(df, config, rubros).asignar(lat0, lon0, "kiosco")
    assert r["legajo"] == "0007" and r["zona"] == "Z-A"


def test_zona_empate_gana_la_del_vecino_mas_cercano(config, rubros):
    # Mismo vendedor (0008), 2 vecinos en Z-A y 2 en Z-B, empate 2-2 → gana la zona
    # del vecino más cercano (Z-B, a 0.0001 de distancia).
    lat0, lon0 = -32.800, -60.800
    zonas = ["Z-B", "Z-A", "Z-A", "Z-B"]
    filas = [dict(cliente=f"B{i}", nombre=f"B{i}", tipo_cliente="TRADICIONAL",
                  lat=lat0 + (i + 1) * 0.0001, lon=lon0, zona=z, legajo="0008", vendedor="V8",
                  tipo="MINORISTA PLAZA", sucursal="Rosario") for i, z in enumerate(zonas)]
    df = pd.DataFrame(filas)
    r = Asignador(df, config, rubros).asignar(lat0, lon0, "kiosco")
    assert r["legajo"] == "0008" and r["zona"] == "Z-B"


def test_coordenadas_fuera_de_argentina(asg):
    # lat/lon invertidas: (-60.65, -32.95) cae fuera del recuadro de Argentina.
    r = asg.asignar(-60.65, -32.95, "kiosco")
    assert r["confianza"] == "SIN DATOS" and r["legajo"] == ""
    assert "fuera de Argentina" in r["motivo"]
    assert r["dist_vecino_m"] is None and r["vecinos"] == []


def test_lote_coordenadas_invalidas(asg):
    # None, texto y NaN caen en el except (TypeError, ValueError) de asignar_lote.
    df = pd.DataFrame({"lat": [None, "abc", float("nan")], "lon": [-60.65, -60.65, -60.65],
                       "rubro": ["kiosco", "kiosco", "kiosco"]})
    out = asg.asignar_lote(df, "lat", "lon", "rubro")
    assert list(out.confianza) == ["SIN DATOS"] * 3
    assert list(out.motivo) == ["coordenadas inválidas"] * 3
    assert list(out.legajo) == ["", "", ""]
