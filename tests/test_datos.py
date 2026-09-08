import pandas as pd
from gdt.datos import (limpiar_coordenadas, normalizar_rubro, cargar_rubros, cargar_zonas,
                       cargar_clientes, TIPOS_ASIGNABLES)

def test_limpiar_coordenadas_descarta_ceros_y_sin_decimal():
    df = pd.DataFrame({"latitud": ["-32.95", "0.000000000", "-346808446", "", "-32.9"],
                       "longitud": ["-60.65", "0.000000000", "-585009467", "-60.6", "abc"]})
    ok, desc = limpiar_coordenadas(df)
    assert len(ok) == 1 and ok.iloc[0]["lat"] == -32.95 and ok.iloc[0]["lon"] == -60.65
    assert len(desc) == 4

def test_normalizar_rubro():
    assert normalizar_rubro("  Cafetería ") == "cafeteria"
    assert normalizar_rubro("BAR") == "bar"

def test_cargar_rubros(tmp_path):
    p = tmp_path / "rubros.csv"
    p.write_text("rubro;es_horeca\nBar;SI\nkiosco;NO\nCafé;si\n", encoding="utf-8-sig")
    r = cargar_rubros(p)
    assert r == {"bar": True, "kiosco": False, "cafe": True}

def test_cargar_zonas_y_clientes(tmp_path):
    zonas = tmp_path / "zonas.csv"
    zonas.write_text(
        "ZONA,NOMBRE_ZONA,LEGAJO_VENDEDOR,NOMBRE_VENDEDOR,TIPO_VENDEDOR,LEGAJO_SUPERVISOR,NOMBRE_SUPERVISOR,CODIGO_SUCURSAL,SUCURSAL\n"
        "002110,ZONA 021-10,0000003035,JORGE ROMERO,MINORISTA PLAZA,1,SUP,0200,Rosario\n"
        "002142,ZONA 021-42,0020000428,JONATAN CASALES,HORECA,1,SUP,0200,Rosario\n"
        "001103,ZONA 011-03,0000001894,FERNANDO RIVERA,EJEC DE CUENTAS,1,SUP,0100,Casa Central\n",
        encoding="latin-1")
    z = cargar_zonas(zonas)
    assert list(z.columns) == ["nombre_zona", "zona", "legajo", "vendedor", "tipo", "sucursal"]
    assert z.loc[z.zona == "002110", "legajo"].item() == "0000003035"

    # vendedor / legajo_vendedor: columnas propias del cliente, deliberadamente cruzadas
    # (como en base_clientes.csv real) para probar que cargar_clientes las ignora y usa
    # siempre la tabla de zonas como fuente de verdad.
    cols = ["cliente", "nombre", "tipo_cliente", "latitud", "longitud", "zona_ventas", "sucursal",
            "estado", "vendedor", "legajo_vendedor"]
    filas = [["1", "A", "TRADICIONAL", "-32.95", "-60.65", "ZONA 021-10", "Rosario", "ACTIVO",
              "0000003035", "JORGE ROMERO"],
             ["2", "B", "BAR PUBLICO", "-32.96", "-60.66", "ZONA 021-42", "Rosario", "ACTIVO",
              "0020000428", "JONATAN CASALES"],
             ["3", "C", "SUPERMERCADO", "-34.60", "-58.40", "ZONA 011-03", "Casa Central", "ACTIVO",
              "0000001894", "FERNANDO RIVERA"],
             ["4", "D", "TRADICIONAL", "0.000000000", "0.000000000", "ZONA 021-10", "Rosario", "ACTIVO",
              "0000003035", "JORGE ROMERO"]]
    cli = tmp_path / "clientes.csv"
    cli.write_text("\n".join([",".join(cols)] + [",".join(f) for f in filas]) + "\n", encoding="latin-1")
    clientes, desc = cargar_clientes(cli, zonas)
    assert list(clientes.columns) == ["cliente", "nombre", "tipo_cliente", "lat", "lon", "zona",
                                      "legajo", "vendedor", "tipo", "sucursal"]
    assert set(clientes.cliente) == {"1", "2"}          # 3 es EJEC DE CUENTAS, 4 sin geo
    assert clientes.loc[clientes.cliente == "2", "tipo"].item() == "HORECA"
    assert clientes.loc[clientes.cliente == "1", "zona"].item() == "002110"
    # vendedor/legajo deben venir de zonas, no de las columnas (cruzadas) del cliente
    assert clientes.loc[clientes.cliente == "1", "vendedor"].item() == "JORGE ROMERO"
    assert clientes.loc[clientes.cliente == "1", "legajo"].item() == "0000003035"
    assert len(desc) == 1 and desc.iloc[0]["sucursal"] == "Rosario"
