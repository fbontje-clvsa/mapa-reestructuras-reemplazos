import pandas as pd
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
