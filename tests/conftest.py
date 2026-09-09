import pandas as pd
import pytest

# Ciudad ficticia centrada en (-32.95, -60.65) ~ Rosario. 0.001° lat ≈ 111 m; 0.001° lon ≈ 93 m.
def _fila(cli, lat, lon, legajo, vendedor, tipo, zona, tipo_cliente="TRADICIONAL", suc="Rosario",
          ciudad="ROSARIO"):
    return dict(cliente=cli, nombre=f"CLI {cli}", tipo_cliente=tipo_cliente, lat=lat, lon=lon,
                zona=zona, legajo=legajo, vendedor=vendedor, tipo=tipo, sucursal=suc, ciudad=ciudad)

@pytest.fixture
def clientes_sinteticos():
    filas = []
    # Vendedor PLAZA "P1" con 10 clientes alrededor de (-32.950, -60.650)
    for i in range(10):
        filas.append(_fila(f"P{i}", -32.950 + i * 0.0003, -60.650 + (i % 3) * 0.0003,
                           "0001", "PLAZA UNO", "MINORISTA PLAZA", "Z-P1"))
    # Vendedor CAMPA "C1" con 10 clientes 1.1 km al este (-60.638), en otra ciudad (FUNES) sin HORECA
    for i in range(10):
        filas.append(_fila(f"C{i}", -32.950 + i * 0.0003, -60.638 + (i % 3) * 0.0003,
                           "0002", "CAMPA UNO", "MINORISTA CAMPA", "Z-C1", ciudad="FUNES"))
    # Vendedor HORECA "H1" con 5 bares cerca de P1 (a ~300 m)
    for i in range(5):
        filas.append(_fila(f"H{i}", -32.9527 + i * 0.0002, -60.650, "0009", "HORECA UNO",
                           "HORECA", "Z-H1", tipo_cliente="BAR PUBLICO"))
    # Un cliente DIRECTO pegado a P1 que NO debe votar
    filas.append(_fila("D0", -32.9500, -60.6500, "0099", "DIRECTO", "DIRECTO", "Z-D"))
    return pd.DataFrame(filas)

@pytest.fixture
def config():
    return {"k_vecinos": 15, "umbral_revisar_m": 5000,
            "suavizado_m": 50, "eps_agrupamiento_m": 3000, "hex_m": 700}

@pytest.fixture
def rubros():
    return {"bar": True, "restaurante": True, "kiosco": False, "almacen": False}
