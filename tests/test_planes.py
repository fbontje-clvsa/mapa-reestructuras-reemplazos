"""Plan de visitas (gdt/planes.py), sin red: el cliente de BigQuery es un doble que devuelve filas."""
import pandas as pd

from gdt.planes import cargar_planes


class _Consulta:
    def __init__(self, filas):
        self.filas = filas

    def result(self):
        return self.filas


class ClienteFalso:
    def __init__(self, filas=None, falla=None):
        self.filas, self.falla, self.sqls = filas or [], falla, []

    def query(self, sql):
        self.sqls.append(sql)
        if self.falla:
            raise self.falla
        return _Consulta(self.filas)


def fila(cli, dia, intervalo, desde="2026-01-01", hasta="2026-12-31"):
    return dict(cliente=cli, dia=dia, intervalo=intervalo, desde=desde, hasta=hasta)


HOY = "2026-11-12"


def test_agrupa_dias_descarta_invalidos_toma_el_menor_intervalo_y_filtra_vigencia(tmp_path):
    cache = tmp_path / "planes_cache.csv"
    bq = ClienteFalso([
        fila("0000012345", 4, 2), fila("0000012345", 1, 1), fila("0000012345", 4, 3),   # dias 1 y 4, intervalo menor 1
        fila("0000012345", 0, 1), fila("0000012345", 7, 1),                             # dias fuera de 1..6
        fila("0000099999", "2.0", "0"),                                                  # intervalo 0 = sin intervalo
        fila("0000077777", 3, 2, desde="2026-12-01"),                                    # todavia no vigente
        fila("0000066666", 3, 2, hasta="2026-10-31"),                                    # vencido
        fila("12", 5, 4),                                                                # sin ceros: se normaliza
    ])
    df, info = cargar_planes(cache, hoy=HOY, cliente_bq=bq)
    assert info == {"fuente": "bigquery", "fecha": HOY}
    por = df.set_index("cliente")
    assert set(por.index) == {"0000012345", "0000099999", "0000000012"}
    assert por.loc["0000012345", "dias"] == "1;4" and por.loc["0000012345", "intervalo"] == 1
    assert por.loc["0000099999", "dias"] == "2" and por.loc["0000099999", "intervalo"] == 0
    assert por.loc["0000000012", "dias"] == "5" and por.loc["0000000012", "intervalo"] == 4
    assert cache.exists() and "clvsa-dw-prd.raw_comercial_sf.planes" in bq.sqls[0]


def test_si_la_consulta_falla_usa_la_copia_con_los_ceros(tmp_path, capsys):
    cache = tmp_path / "planes_cache.csv"
    cargar_planes(cache, hoy=HOY, cliente_bq=ClienteFalso([fila("0000012345", 2, 2)]))
    df, info = cargar_planes(cache, hoy=HOY, cliente_bq=ClienteFalso(falla=RuntimeError("sin red")))
    assert info["fuente"] == "copia" and len(info["fecha"]) == 10
    assert df.iloc[0].to_dict() == {"cliente": "0000012345", "dias": "2", "intervalo": 2}
    assert "sin red" in capsys.readouterr().out


def test_si_falla_sin_copia_devuelve_vacio_y_sin_datos(tmp_path):
    df, info = cargar_planes(tmp_path / "no_existe.csv", hoy=HOY, cliente_bq=ClienteFalso(falla=RuntimeError("x")))
    assert info == {"fuente": "sin datos", "fecha": ""}
    assert df.empty and list(df.columns) == ["cliente", "dias", "intervalo"]
