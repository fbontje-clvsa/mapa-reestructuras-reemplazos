"""Reestructura de zonas (static/reestructura.js), probada vía Node con clientes sintéticos.
0.001° de latitud ≈ 111 m; 0.001° de longitud ≈ 93 m a la latitud de Rosario."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
JS = RAIZ / "static" / "reestructura.js"
CFG = {"k_vecinos": 15, "umbral_revisar_m": 5000, "suavizado_m": 50, "eps_agrupamiento_m": 3000}
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="requiere node")

V = {"A": dict(nombre="Ana", tipo="MINORISTA PLAZA"), "B": dict(nombre="Beto", tipo="MINORISTA PLAZA"),
     "C": dict(nombre="Ceci", tipo="MINORISTA PLAZA"), "H": dict(nombre="Hugo", tipo="HORECA")}


def cli(cod, lat, lon, legajo, kilos=0.0, frec=0, zona="Z1", nombre=None):
    return dict(cliente=cod, nombre=nombre or f"CLI {cod}", calle=f"CALLE {cod}", ciudad="ROSARIO", zona=zona,
                lat=lat, lon=lon, legajo=legajo, vendedor=V[legajo]["nombre"], tipo=V[legajo]["tipo"],
                sucursal="Rosario", kilos_12m=kilos, frec_visita=frec)


BASE = ([cli(f"a{i}", -32.950, -60.650 + i * 0.001, "A", kilos=100.0, frec=2) for i in range(4)]   # 4 cl, 400 kg
        + [cli(f"b{i}", -32.960, -60.650 + i * 0.001, "B", kilos=50.0, frec=1) for i in range(2)]   # 2 cl, 100 kg
        + [cli("c0", -32.950, -60.640, "C", kilos=300.0, frec=4)]                                    # 1 cl, 300 kg
        + [cli("h0", -32.955, -60.650, "H", kilos=80.0, frec=3)])


def correr(codigo, **datos):
    """Corre `codigo` con R = el módulo y D = los datos; `salida(x)` devuelve x como JSON (los Map como listas)."""
    js = (f"const R = require({json.dumps(str(JS))});\n"
          f"const D = {json.dumps(datos, ensure_ascii=False)};\n"
          "const salida = (x) => process.stdout.write(JSON.stringify(x, (k, v) => v instanceof Map ? [...v] : v));\n"
          + codigo)
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_mover_cambia_el_titular_y_volver_al_original_borra_el_movimiento():
    r = correr("""const e = R.nuevoEscenario("Rosario");
      const n1 = R.mover(e, D.c, ["a0", "a1", "zz"], "B", "area");
      const t1 = D.c.map((c) => R.titularVigente(e, c));
      const n2 = R.mover(e, D.c, ["a0"], "A", "clic");
      const n3 = R.mover(e, D.c, ["a1"], "B", "clic");
      const movs = [...e.movimientos];
      const q = R.quitar(e, "a1");
      salida({ n1, t1, n2, n3, movs, q, quedan: e.movimientos.size });""", c=BASE)
    assert r["n1"] == 2 and r["t1"][:4] == ["B", "B", "A", "A"]
    assert r["n2"] == 1 and r["n3"] == 0
    assert r["movs"] == [["a1", {"destino": "B", "como": "area"}]]
    assert r["q"] is True and r["quedan"] == 0


def test_destinos_ordenados_por_distancia_a_la_cartera_vigente():
    r = correr("""const e = R.nuevoEscenario("Rosario"); R.mover(e, D.c, ["c0"], "B", "clic");
      salida(R.destinos(D.c.find((c) => c.cliente === "a0"), D.c, e));""", c=BASE)
    # A: 0 m (es suyo). H: ~555 m. B: ~934 m (c0, que ahora es suyo). C se quedó sin clientes.
    assert [d["legajo"] for d in r] == ["A", "H", "B", "C"]
    assert r[0]["dist_m"] == 0 and r[-1]["dist_m"] is None


def test_indicadores_antes_y_despues_con_desvio_por_tipo():
    r = correr("""const e = R.nuevoEscenario("Rosario"); R.mover(e, D.c, ["a0", "a1"], "B", "clic");
      salida(R.indicadores(D.c, D.v, e, D.cfg));""", c=BASE, v=V, cfg=CFG)
    a, b, c, h = (r["por"][l] for l in "ABCH")
    assert (a["antes"]["n"], a["despues"]["n"], a["despues"]["kilos"], a["despues"]["visitas"]) == (4, 2, 200.0, 4)
    assert (b["despues"]["n"], b["despues"]["kilos"], b["despues"]["visitas"]) == (4, 300.0, 6)
    # Minoristas antes: 400, 100 y 300 kg (promedio 266,7): A +50 %, B -62,5 %, C +12,5 %. HORECA solo contra HORECA.
    assert (a["antes"]["desvio"]["kilos"], b["antes"]["desvio"]["kilos"], c["antes"]["desvio"]["kilos"]) == (50.0, -62.5, 12.5)
    assert h["antes"]["desvio"] == {"n": 0.0, "kilos": 0.0, "visitas": 0.0}
    # Después: 200, 300 y 300 kg (promedio 266,7): A -25 %, B +12,5 %.
    assert (a["despues"]["desvio"]["kilos"], b["despues"]["desvio"]["kilos"]) == (-25.0, 12.5)
    assert r["afectados"] == ["A", "B"]
    assert r["totales"] == {"movidos": 2, "kilos": 200.0, "visitas": 4, "vendedores": 2}


def test_vendedor_que_queda_sin_clientes():
    r = correr("""const e = R.nuevoEscenario("Rosario"); R.mover(e, D.c, ["b0", "b1"], "A", "zona");
      salida(R.indicadores(D.c, D.v, e, D.cfg).por.B.despues);""", c=BASE, v=V, cfg=CFG)
    assert r["n"] == 0 and r["dispersion_km"] is None and r["grupos"] == 0 and r["desvio"]["kilos"] == -100.0


def test_dispersion_y_grupos_detectan_una_cartera_partida():
    lejos = [cli("x0", -33.100, -60.650, "C", kilos=10.0)]                 # ~16,7 km al sur
    r = correr("""const e = R.nuevoEscenario("Rosario"); R.mover(e, D.c, ["x0"], "A", "clic");
      salida(R.indicadores(D.c, D.v, e, D.cfg).por);""", c=BASE + lejos, v=V, cfg=CFG)
    a, c = r["A"], r["C"]
    assert a["antes"]["dispersion_km"] == 0.1                              # 4 clientes en fila cada ~93 m
    assert (a["antes"]["grupos"], a["despues"]["grupos"]) == (1, 2)
    assert a["despues"]["dispersion_km"] > 3                              # ~5,3 km con el cliente lejano
    assert (c["antes"]["grupos"], c["despues"]["grupos"]) == (2, 1)


def test_grupos_por_cercania():
    pts = [dict(lat=-32.95, lon=-60.65), dict(lat=-32.97, lon=-60.65), dict(lat=-33.00, lon=-60.65)]   # 2,2 km y 3,3 km
    assert correr("salida(R.grupos(D.p, 3000).map((g) => g.length))", p=pts) == [2, 1]
    assert correr("salida(R.grupos([], 3000))") == []


def test_contornos_un_anillo_por_grupo_y_cada_punto_adentro():
    pts = ([dict(lat=-32.950 + i * 0.001, lon=-60.650) for i in range(5)]
           + [dict(lat=-33.100, lon=-60.650 + i * 0.001) for i in range(3)])            # a ~16 km: otro grupo
    r = correr("""const an = R.contornos(D.p, 3000);
      salida({ n: an.length, adentro: D.p.map((p) => an.some((a) => R.puntoEnPoligono(p.lat, p.lon, a))) });""", p=pts)
    assert r == {"n": 2, "adentro": [True] * 8}


def test_contorno_de_un_solo_punto_lo_rodea_con_el_margen():
    r = correr("""const [a] = R.contornos([{ lat: -32.95, lon: -60.65 }], 3000, 120);
      salida({ vertices: a.length, centro: R.puntoEnPoligono(-32.95, -60.65, a),
               a200m: R.puntoEnPoligono(-32.95 + 0.0018, -60.65, a) });""")
    assert r == {"vertices": 8, "centro": True, "a200m": False}


def test_punto_en_poligono():
    cuadrado = [[0, 0], [0, 1], [1, 1], [1, 0]]
    r = correr("salida([R.puntoEnPoligono(0.5, 0.5, D.q), R.puntoEnPoligono(1.5, 0.5, D.q), R.puntoEnPoligono(0.5, -0.1, D.q)])",
               q=cuadrado)
    assert r == [True, False, False]


def test_csv_ida_y_vuelta_conserva_ceros():
    base = BASE + [cli("0300005244", -32.951, -60.651, "A", zona="0700", kilos=1234.56, frec=3, nombre='BAR "EL; PUNTO"')]
    r = correr("""const e = R.nuevoEscenario("Rosario"); R.mover(e, D.c, ["0300005244", "b0"], "C", "area");
      const csv = R.escenarioCSV(e, D.c, D.v);
      salida({ csv, leido: R.leerEscenarioCSV(csv, D.c, "Rosario") });""", c=base, v=V)
    assert r["csv"].startswith("\ufeff") and r["csv"].endswith("\r\n")
    lineas = r["csv"][1:].split("\r\n")
    assert lineas[0] == ("cliente;nombre;calle;ciudad;zona;kilos_ult12m;frec_visita;legajo_origen;vendedor_origen;"
                         "legajo_destino;vendedor_destino;como")
    assert lineas[1] == '="0300005244";"BAR ""EL; PUNTO""";CALLE 0300005244;ROSARIO;="0700";1234,6;3;="A";Ana;="C";Ceci;area'
    assert lineas[2].startswith('="b0";') and len(lineas) == 4
    assert sorted(r["leido"]["movimientos"]) == [["0300005244", "C", "area"], ["b0", "C", "area"]]
    assert r["leido"]["avisos"] == []


def test_leer_csv_acepta_codigos_sin_ceros_y_avisa_lo_que_no_aplica():
    base = BASE + [cli("0300005244", -32.951, -60.651, "A")]
    texto = ("\ufeffcliente;legajo_origen;legajo_destino;como\r\n"
             "300005244;A;B;clic\r\n"           # Excel le borró los ceros: igual se reconoce
             "zz;A;B;clic\r\n"                  # no existe
             "a1;B;C;clic\r\n"                  # hoy es de A, no de B
             "a2;A;Q;clic\r\n"                  # Q no es de la sucursal
             '="a3";="A";="C";otra\r\n'         # "como" desconocido: clic
             "\r\n")
    r = correr('salida(R.leerEscenarioCSV(D.t, D.c, "Rosario"))', c=base, t=texto)
    assert r["movimientos"] == [["0300005244", "B", "clic"], ["a3", "C", "clic"]]
    assert r["avisos"] == ["cliente zz: no está en Rosario",
                           "cliente a1: cambió de titular en la base (era B, hoy A)",
                           "cliente a2: el vendedor Q no es de Rosario"]


def test_leer_csv_sin_las_columnas_es_error():
    r = correr("""try { R.leerEscenarioCSV("a;b\\r\\n1;2\\r\\n", D.c, "Rosario"); salida("sin error"); }
                  catch (err) { salida(err.message); }""", c=BASE)
    assert "cliente, legajo_origen y legajo_destino" in r


def test_guardado_ida_y_vuelta_y_aplicar():
    r = correr("""const e = R.nuevoEscenario("Rosario"); R.mover(e, D.c, ["a0"], "B", "zona");
      const g = JSON.parse(JSON.stringify(R.paraGuardar(e, D.c, "2026-11-03")));
      const l = R.desdeGuardado(g, D.c, "Rosario");
      const otro = R.nuevoEscenario("Rosario"); const n = R.aplicar(otro, D.c, l.movimientos);
      salida({ g, l, n, movs: [...otro.movimientos] });""", c=BASE)
    assert r["g"] == {"generado": "2026-11-03", "movimientos": [["a0", "A", "B", "zona"]]}
    assert r["l"] == {"movimientos": [["a0", "B", "zona"]], "avisos": []}
    assert r["n"] == 1 and r["movs"] == [["a0", {"destino": "B", "como": "zona"}]]


def test_nombre_de_archivo():
    assert correr('salida(R.nombreArchivo("Bahía Blanca", new Date(2026, 10, 3)))') == "reestructura_Bahía_Blanca_2026-11-03.csv"


def test_aplicar_muchos_movimientos_es_rapido():
    # 10.000 clientes y 2.000 movimientos: el índice de clientes se arma una sola vez, no por movimiento.
    r = correr("""const cs = []; for (let i = 0; i < 10000; i++) cs.push({ cliente: "k" + i, legajo: "A", lat: -32.9, lon: -60.6 });
      const movs = []; for (let i = 0; i < 2000; i++) movs.push(["k" + i, "B", "clic"]);
      const e = R.nuevoEscenario("Rosario");
      const t0 = Date.now(); const n = R.aplicar(e, cs, movs); salida({ n, ms: Date.now() - t0 });""")
    assert r["n"] == 2000
    assert r["ms"] < 500, f"aplicar tardó {r['ms']} ms"


def test_desde_guardado_ignora_entradas_que_no_son_listas():
    r = correr("""salida(R.desdeGuardado({ movimientos: [null, "x", 5, ["a0", "A", "B", "zona"]] }, D.c, "Rosario"));""", c=BASE)
    assert r == {"movimientos": [["a0", "B", "zona"]], "avisos": []}
