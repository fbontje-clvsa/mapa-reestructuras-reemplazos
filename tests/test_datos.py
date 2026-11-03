import pandas as pd
from gdt.datos import (limpiar_coordenadas, normalizar_rubro, cargar_rubros, cargar_zonas,
                       cargar_clientes, contar_sin_coordenadas, TIPOS_ASIGNABLES)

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
        "001103,ZONA 011-03,0000001894,FERNANDO RIVERA,EJEC DE CUENTAS,1,SUP,0100,Casa Central\n"
        "003115,ZONA 031-15,0000004050,JOSÉ PÉREZ,MINORISTA CAMPA,1,SUP,0300,Córdoba\n",
        encoding="utf-8")
    z = cargar_zonas(zonas)
    assert list(z.columns) == ["nombre_zona", "zona", "legajo", "vendedor", "tipo", "sucursal", "supervisor"]
    assert z.loc[z.zona == "002110", "legajo"].item() == "0000003035"
    # los CSV de entrada son UTF-8: los acentos deben sobrevivir la lectura
    assert z.loc[z.zona == "003115", "vendedor"].item() == "JOSÉ PÉREZ"
    assert z.loc[z.zona == "003115", "sucursal"].item() == "Córdoba"

    # vendedor / legajo_vendedor: columnas propias del cliente, deliberadamente cruzadas
    # (como en base_clientes.csv real) para probar que cargar_clientes las ignora y usa
    # siempre la tabla de zonas como fuente de verdad.
    cols = ["cliente", "nombre", "tipo_cliente", "latitud", "longitud", "zona_ventas", "sucursal",
            "estado", "vendedor", "legajo_vendedor", "ciudad"]
    filas = [["1", "A", "TRADICIONAL", "-32.95", "-60.65", "ZONA 021-10", "Rosario", "ACTIVO",
              "0000003035", "JORGE ROMERO", " rosario "],
             ["2", "B", "BAR PUBLICO", "-32.96", "-60.66", "ZONA 021-42", "Rosario", "ACTIVO",
              "0020000428", "JONATAN CASALES", "Rosario"],
             ["3", "C", "SUPERMERCADO", "-34.60", "-58.40", "ZONA 011-03", "Casa Central", "ACTIVO",
              "0000001894", "FERNANDO RIVERA", "CABA"],
             ["4", "D", "TRADICIONAL", "0.000000000", "0.000000000", "ZONA 021-10", "Rosario", "ACTIVO",
              "0000003035", "JORGE ROMERO", "Rosario"],
             ["5", "ALMACÉN LA ÑATA", "TRADICIONAL", "-31.42", "-64.18", "ZONA 031-15", "Córdoba",
              "ACTIVO", "0000004050", "JOSÉ PÉREZ", ""]]
    cli = tmp_path / "clientes.csv"
    cli.write_text("\n".join([",".join(cols)] + [",".join(f) for f in filas]) + "\n", encoding="utf-8")
    clientes, desc = cargar_clientes(cli, zonas)
    assert list(clientes.columns) == ["cliente", "nombre", "tipo_cliente", "lat", "lon", "zona",
                                      "legajo", "vendedor", "tipo", "sucursal", "ciudad", "calle",
                                      "kilos_12m", "frec_visita", "plaza_campana", "supervisor"]
    assert clientes.loc[clientes.cliente == "1", "calle"].item() == ""   # la base de prueba no trae calle
    assert set(clientes.cliente) == {"1", "2", "5"}
    # ciudad normalizada: mayúsculas, sin espacios; vacío se conserva como ""
    assert clientes.loc[clientes.cliente == "1", "ciudad"].item() == "ROSARIO"
    assert clientes.loc[clientes.cliente == "5", "ciudad"].item() == ""     # 3 es EJEC DE CUENTAS, 4 sin geo
    assert clientes.loc[clientes.cliente == "2", "tipo"].item() == "HORECA"
    assert clientes.loc[clientes.cliente == "1", "zona"].item() == "002110"
    # vendedor/legajo deben venir de zonas, no de las columnas (cruzadas) del cliente
    assert clientes.loc[clientes.cliente == "1", "vendedor"].item() == "JORGE ROMERO"
    assert clientes.loc[clientes.cliente == "1", "legajo"].item() == "0000003035"
    # acentos intactos de punta a punta: nombre propio del cliente y datos traidos de zonas
    fila5 = clientes.loc[clientes.cliente == "5"].iloc[0]
    assert fila5["nombre"] == "ALMACÉN LA ÑATA"
    assert fila5["vendedor"] == "JOSÉ PÉREZ" and fila5["sucursal"] == "Córdoba"
    assert len(desc) == 1 and desc.iloc[0]["sucursal"] == "Rosario"


def test_cargar_clientes_trae_calle(tmp_path):
    zonas = tmp_path / "zonas.csv"
    zonas.write_text(
        "ZONA,NOMBRE_ZONA,LEGAJO_VENDEDOR,NOMBRE_VENDEDOR,TIPO_VENDEDOR,LEGAJO_SUPERVISOR,NOMBRE_SUPERVISOR,CODIGO_SUCURSAL,SUCURSAL\n"
        "002110,ZONA 021-10,0000003035,JORGE ROMERO,MINORISTA PLAZA,1,SUP,0200,Rosario\n", encoding="utf-8")
    cli = tmp_path / "clientes.csv"
    cli.write_text("cliente,nombre,tipo_cliente,latitud,longitud,zona_ventas,sucursal,calle\n"
                   "1,A,TRADICIONAL,-32.95,-60.65,ZONA 021-10,Rosario,CÓRDOBA 1200\n"
                   "2,B,TRADICIONAL,-32.96,-60.66,ZONA 021-10,Rosario,\n", encoding="utf-8")
    clientes, _ = cargar_clientes(cli, zonas)
    assert clientes.set_index("cliente").calle.to_dict() == {"1": "CÓRDOBA 1200", "2": ""}


def test_contar_sin_coordenadas_por_legajo_via_zonas(tmp_path):
    zonas = tmp_path / "zonas.csv"
    zonas.write_text(
        "ZONA,NOMBRE_ZONA,LEGAJO_VENDEDOR,NOMBRE_VENDEDOR,TIPO_VENDEDOR,LEGAJO_SUPERVISOR,NOMBRE_SUPERVISOR,CODIGO_SUCURSAL,SUCURSAL\n"
        "002110,ZONA 021-10,0000003035,JORGE ROMERO,MINORISTA PLAZA,1,SUP,0200,Rosario\n"
        "002142,ZONA 021-42,0020000428,JONATAN CASALES,HORECA,1,SUP,0200,Rosario\n", encoding="utf-8")
    # legajo_vendedor trae un nombre (columnas cruzadas, como en la base real): no debe usarse.
    desc = pd.DataFrame({"zona_ventas": ["ZONA 021-10", "ZONA 021-10", "ZONA 021-42", "ZONA INEXISTENTE"],
                         "legajo_vendedor": ["JORGE ROMERO"] * 4})
    assert contar_sin_coordenadas(desc, zonas) == {"0000003035": 2, "0020000428": 1}
    assert contar_sin_coordenadas(desc.iloc[0:0], zonas) == {}


def test_cargar_clientes_trae_kilos_y_frecuencia(tmp_path):
    zonas = tmp_path / "zonas.csv"
    zonas.write_text(
        "ZONA,NOMBRE_ZONA,LEGAJO_VENDEDOR,NOMBRE_VENDEDOR,TIPO_VENDEDOR,LEGAJO_SUPERVISOR,NOMBRE_SUPERVISOR,CODIGO_SUCURSAL,SUCURSAL\n"
        "002110,ZONA 021-10,0000003035,JORGE ROMERO,MINORISTA PLAZA,1,SUP,0200,Rosario\n", encoding="utf-8")
    cli = tmp_path / "clientes.csv"
    cli.write_text("cliente,nombre,tipo_cliente,latitud,longitud,zona_ventas,sucursal,VENTAS_KILOS_ULT12_MESES,frec_visita\n"
                   "1,A,TRADICIONAL,-32.95,-60.65,ZONA 021-10,Rosario,1234.56,3\n"
                   "2,B,TRADICIONAL,-32.96,-60.66,ZONA 021-10,Rosario,,\n"
                   "3,C,TRADICIONAL,-32.97,-60.67,ZONA 021-10,Rosario,-12.5,x\n", encoding="utf-8")
    clientes, _ = cargar_clientes(cli, zonas)
    c = clientes.set_index("cliente")
    assert c.kilos_12m.to_dict() == {"1": 1234.56, "2": 0.0, "3": -12.5}
    assert c.frec_visita.to_dict() == {"1": 3, "2": 0, "3": 0}


def test_cargar_clientes_trae_plaza_campana_y_supervisor(tmp_path):
    zonas = tmp_path / "zonas.csv"
    zonas.write_text(
        "ZONA,NOMBRE_ZONA,LEGAJO_VENDEDOR,NOMBRE_VENDEDOR,TIPO_VENDEDOR,LEGAJO_SUPERVISOR,NOMBRE_SUPERVISOR,CODIGO_SUCURSAL,SUCURSAL\n"
        "002110,ZONA 021-10,0000003035,JORGE ROMERO,MINORISTA PLAZA,1,BRUCE GABRIEL NELSON,0200,Rosario\n"
        "002142,ZONA 021-42,0020000428,JONATAN CASALES,HORECA,0,Apellido Nombre,0200,Rosario\n", encoding="utf-8")
    cli = tmp_path / "clientes.csv"
    cli.write_text("cliente,nombre,tipo_cliente,latitud,longitud,zona_ventas,sucursal,plaza_campana\n"
                   "1,A,TRADICIONAL,-32.95,-60.65,ZONA 021-10,Rosario,campaña \n"
                   "2,B,BAR PUBLICO,-32.96,-60.66,ZONA 021-42,Rosario,\n", encoding="utf-8")
    clientes, _ = cargar_clientes(cli, zonas)
    c = clientes.set_index("cliente")
    assert c.plaza_campana.to_dict() == {"1": "CAMPAÑA", "2": ""}
    assert c.supervisor.to_dict() == {"1": "BRUCE GABRIEL NELSON", "2": "Sin supervisor asignado"}   # relleno de la planilla
