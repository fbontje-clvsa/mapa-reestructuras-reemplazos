import numpy as np
from gdt.geo import haversine_m, a_unitario, cuerda_a_arco_m, arco_a_cuerda, Proyector, RADIO_TIERRA_M

def test_haversine_un_grado_lat():
    d = haversine_m(-32.0, -60.0, -33.0, -60.0)
    assert abs(d - 111195) < 50

def test_haversine_vectorizado():
    d = haversine_m(-32.0, -60.0, np.array([-32.0, -33.0]), np.array([-60.0, -60.0]))
    assert d.shape == (2,) and d[0] == 0

def test_cuerda_arco_ida_y_vuelta():
    u = a_unitario(np.array([-32.0, -33.0]), np.array([-60.0, -60.0]))
    cuerda = np.linalg.norm(u[0] - u[1])
    assert abs(cuerda_a_arco_m(cuerda) - haversine_m(-32.0, -60.0, -33.0, -60.0)) < 1e-3
    assert abs(arco_a_cuerda(cuerda_a_arco_m(cuerda)) - cuerda) < 1e-12

def test_proyector_ida_y_vuelta():
    p = Proyector(-32.95, -60.65)
    x, y = p.a_metros(-32.96, -60.64)
    assert 900 < x < 960 and -1120 < y < -1100
    lat, lon = p.a_grados(x, y)
    assert abs(lat + 32.96) < 1e-9 and abs(lon + 60.64) < 1e-9
