import pandas as pd
import pytest

from asignar import detectar_columna, leer_entrada, main

def test_detectar_columna():
    df = pd.DataFrame(columns=["Nombre", "Latitude", "LNG", "Categoria"])
    assert detectar_columna(df, ["lat", "latitud", "latitude"]) == "Latitude"
    assert detectar_columna(df, ["lon", "lng", "longitud", "longitude"]) == "LNG"
    assert detectar_columna(df, ["rubro", "categoria", "category", "tipo"]) == "Categoria"

def test_leer_entrada_csv_punto_y_coma(tmp_path):
    p = tmp_path / "in.csv"
    p.write_text("nombre;lat;lon;rubro\nA;-32.95;-60.65;bar\n", encoding="utf-8-sig")
    df = leer_entrada(p)
    assert list(df.columns) == ["nombre", "lat", "lon", "rubro"] and len(df) == 1

def test_leer_entrada_xlsx(tmp_path):
    p = tmp_path / "in.xlsx"
    pd.DataFrame({"nombre": ["A"], "lat": [-32.95], "lon": [-60.65], "rubro": ["bar"]}).to_excel(p, index=False)
    assert len(leer_entrada(p)) == 1

def test_main_end_to_end(tmp_path, clientes_sinteticos, config, rubros, monkeypatch):
    import asignar as mod
    monkeypatch.setattr(mod, "cargar_clientes", lambda c, z: (clientes_sinteticos, clientes_sinteticos.iloc[0:0]))
    monkeypatch.setattr(mod, "cargar_config", lambda p: config)
    monkeypatch.setattr(mod, "cargar_rubros", lambda p: rubros)
    entrada = tmp_path / "nuevos.csv"
    entrada.write_text("nombre;lat;lon;rubro\nK;-32.9505;-60.65;kiosco\nB;-32.952;-60.65;bar\n", encoding="utf-8-sig")
    assert main([str(entrada)]) == 0
    salida = tmp_path / "nuevos_asignados.csv"
    out = pd.read_csv(salida, sep=";", dtype=str, encoding="utf-8-sig")
    assert list(out.legajo) == ["0001", "0009"]

def test_leer_entrada_archivo_inexistente(tmp_path):
    p = tmp_path / "no_esta.csv"
    with pytest.raises(SystemExit) as e:
        leer_entrada(p)
    assert str(e.value) == f"No existe el archivo {p}"

def test_leer_entrada_archivo_vacio(tmp_path):
    p = tmp_path / "vacio.csv"
    p.write_text("", encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        leer_entrada(p)
    assert "archivo vacío o separador no reconocido" in str(e.value)

def test_leer_entrada_una_sola_columna(tmp_path):
    # Sin ninguno de los separadores conocidos queda una sola columna: no sirve como entrada.
    p = tmp_path / "raro.csv"
    p.write_text("nombre|lat|lon|rubro\nA|-32.95|-60.65|bar\n", encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        leer_entrada(p)
    assert "archivo vacío o separador no reconocido" in str(e.value)

def test_leer_entrada_latin1(tmp_path):
    p = tmp_path / "latin.csv"
    p.write_bytes("nombre;lat;lon;rubro\nCafé Ñandú;-32.95;-60.65;bar\n".encode("latin-1"))
    df = leer_entrada(p)
    assert list(df.columns) == ["nombre", "lat", "lon", "rubro"] and df.nombre[0] == "Café Ñandú"

def _preparar(monkeypatch, clientes_sinteticos, config, rubros):
    import asignar as mod
    monkeypatch.setattr(mod, "cargar_clientes", lambda c, z: (clientes_sinteticos, clientes_sinteticos.iloc[0:0]))
    monkeypatch.setattr(mod, "cargar_config", lambda p: config)
    monkeypatch.setattr(mod, "cargar_rubros", lambda p: rubros)

def test_main_columna_forzada_inexistente(tmp_path, clientes_sinteticos, config, rubros, monkeypatch):
    _preparar(monkeypatch, clientes_sinteticos, config, rubros)
    entrada = tmp_path / "nuevos.csv"
    entrada.write_text("nombre;lat;lon;rubro\nK;-32.9505;-60.65;kiosco\n", encoding="utf-8-sig")
    with pytest.raises(SystemExit) as e:
        main([str(entrada), "--lat", "LATITUDE_X"])
    assert "LATITUDE_X" in str(e.value) and "No encuentro la columna" in str(e.value)

def test_main_columna_forzada_sin_distinguir_mayusculas(tmp_path, clientes_sinteticos, config, rubros, monkeypatch):
    _preparar(monkeypatch, clientes_sinteticos, config, rubros)
    entrada = tmp_path / "nuevos.csv"
    entrada.write_text("nombre;Lat;Lon;rubro\nK;-32.9505;-60.65;kiosco\n", encoding="utf-8-sig")
    assert main([str(entrada), "--lat", "LAT", "--lon", "lon", "--rubro", "Rubro"]) == 0
    out = pd.read_csv(tmp_path / "nuevos_asignados.csv", sep=";", dtype=str, encoding="utf-8-sig")
    assert list(out.legajo) == ["0001"]

def test_main_coma_decimal(tmp_path, clientes_sinteticos, config, rubros, monkeypatch):
    _preparar(monkeypatch, clientes_sinteticos, config, rubros)
    coma = tmp_path / "coma.csv"
    coma.write_text("nombre;lat;lon;rubro\nB;-32,9442;-60,6395;bar\nK;-32,9505;-60,65;kiosco\n",
                    encoding="utf-8-sig")
    punto = tmp_path / "punto.csv"
    punto.write_text("nombre;lat;lon;rubro\nB;-32.9442;-60.6395;bar\nK;-32.9505;-60.65;kiosco\n",
                     encoding="utf-8-sig")
    assert main([str(coma)]) == 0 and main([str(punto)]) == 0
    con_coma = pd.read_csv(tmp_path / "coma_asignados.csv", sep=";", dtype=str, encoding="utf-8-sig")
    con_punto = pd.read_csv(tmp_path / "punto_asignados.csv", sep=";", dtype=str, encoding="utf-8-sig")
    assert list(con_coma.legajo) == list(con_punto.legajo)
    assert list(con_coma.confianza) == list(con_punto.confianza) != ["SIN DATOS", "SIN DATOS"]
    assert all(l for l in con_coma.legajo)   # asignación real, no SIN DATOS

def test_main_resumen_coordenadas_malas(tmp_path, clientes_sinteticos, config, rubros, monkeypatch, capsys):
    _preparar(monkeypatch, clientes_sinteticos, config, rubros)
    entrada = tmp_path / "malas.csv"
    entrada.write_text("nombre;lat;lon;rubro\nOK;-32.9505;-60.65;kiosco\n"
                       "INV;;-60.65;kiosco\nDADA;-60.65;-32.95;kiosco\n", encoding="utf-8-sig")
    assert main([str(entrada)]) == 0
    salida = capsys.readouterr().out
    assert "Coordenadas inválidas: 1; fuera de Argentina: 1" in salida
    assert "separador decimal" in salida and "invertidas" in salida
