"""Regla de reemplazos (static/reemplazos.js), probada vía Node con datos sintéticos.
0.001° de latitud ≈ 111 m; 0.0001° de longitud ≈ 9 m a la latitud de Rosario."""
import json
import random
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
JS = RAIZ / "static" / "reemplazos.js"
CFG = {"k_vecinos": 15, "umbral_revisar_m": 5000, "suavizado_m": 50}
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="requiere node")


def cli(cod, lat, lon, legajo, tipo="MINORISTA PLAZA", suc="Rosario", zona="Z1", nombre=None, ciudad="ROSARIO",
        kilos=0.0, frec=0, dias=None, intervalo=0):
    return dict(cliente=cod, nombre=nombre or f"CLI {cod}", calle=f"CALLE {cod}", ciudad=ciudad,
                lat=lat, lon=lon, legajo=legajo, vendedor=f"V{legajo}", tipo=tipo, zona=zona, sucursal=suc,
                kilos_12m=kilos, frec_visita=frec, dias=dias or [], intervalo=intervalo)


def grupo(prefijo, legajo, lat, lon, n, **kw):
    return [cli(f"{prefijo}{i}", lat, lon + i * 0.0001, legajo, **kw) for i in range(n)]


def correr(tmp_path, clientes, ausentes, tope=None, cfg=CFG, sucursal="Rosario", check=True, cambios=None,
           reemplazantes=None, **extra):
    p = tmp_path / "entrada.json"
    p.write_text(json.dumps(dict(clientes=clientes, cfg=cfg,
                                 opciones=dict(sucursal=sucursal, ausentes=ausentes, tope=tope,
                                               reemplazantes=reemplazantes, **extra),
                                 cambios=cambios or [])),
                 encoding="utf-8")
    out = subprocess.run(["node", str(JS), str(p)], capture_output=True, text=True, encoding="utf-8")
    if not check:
        return out
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_excluye_ausentes_y_otras_sucursales(tmp_path):
    clientes = (grupo("A", "A", -32.950, -60.650, 3, zona="Z2") + grupo("B", "B", -32.9501, -60.650, 3)
                + grupo("C", "C", -32.950, -60.639, 5)                    # ~1 km al este
                + grupo("D", "D", -32.950, -60.650, 5, suc="Otra"))       # pegado, pero de otra sucursal
    r = correr(tmp_path, clientes, ["A", "B"])
    filas = r["filas"]
    assert [f["legajo_titular"] for f in filas] == ["A"] * 3 + ["B"] * 3    # orden: titular, zona, nombre
    assert [f["nombre"] for f in filas[:3]] == ["CLI A0", "CLI A1", "CLI A2"]
    assert {f["legajo_reemplazo"] for f in filas} == {"C"}
    assert all(f["motivo"] == "5 de 5 clientes cercanos son de este vendedor" for f in filas)
    assert all(f["confianza"] == "OK" and 900 < f["dist_reemplazo_m"] < 1100 for f in filas)
    f = filas[0]
    assert (f["cliente"], f["calle"], f["zona"], f["titular"], f["tipo_titular"], f["reemplazo"]) == \
           ("A0", "CALLE A0", "Z2", "VA", "MINORISTA PLAZA", "VC")
    assert f["segundo_legajo"] == "" and f["segundo_vendedor"] == ""


def test_minorista_nunca_es_reemplazado_por_horeca(tmp_path):
    clientes = (grupo("A", "A", -32.950, -60.650, 3) + grupo("H", "H", -32.9502, -60.650, 3, tipo="HORECA")
                + grupo("P", "P", -32.950, -60.630, 3))
    filas = correr(tmp_path, clientes, ["A"])["filas"]
    assert {(f["legajo_reemplazo"], f["tipo_reemplazo"]) for f in filas} == {("P", "MINORISTA PLAZA")}
    assert all(f["segundo_legajo"] == "" for f in filas)
    assert all([c["legajo"] for c in f["candidatos"]] == ["P"] for f in filas)   # el HORECA ni aparece


def test_candidatos_de_minorista_ordenados_por_distancia_sin_horeca(tmp_path):
    clientes = (grupo("A", "A", -32.950, -60.650, 2)
                + grupo("H", "H", -32.9501, -60.650, 3, tipo="HORECA")       # el más cercano, pero HORECA
                + grupo("B", "B", -32.950, -60.640, 3)                       # minorista, ~900 m
                + grupo("C", "C", -32.950, -60.620, 3))                     # minorista, ~2700 m
    f = correr(tmp_path, clientes, ["A"])["filas"][0]
    assert [c["legajo"] for c in f["candidatos"]] == ["B", "C"]   # ordenados por dist_m ascendente
    assert all(c["tipo"] != "HORECA" for c in f["candidatos"])    # el HORECA, aunque más cercano, no aparece


def _caso_tope():
    # X pegado a los clientes de A, Y a ~1,9 km. El cliente más lejano de X tiene el código más chico:
    # si el reparto fuera por código (y no por distancia) se quedaría con el cupo.
    return (grupo("X", "X", -32.950, -60.650, 5) + grupo("Y", "Y", -32.950, -60.630, 5)
            + [cli("003", -32.951, -60.650, "A"), cli("002", -32.952, -60.650, "A"),
               cli("001", -32.953, -60.650, "A")])


def test_tope_desborda_al_segundo_por_orden_de_cercania(tmp_path):
    r = correr(tmp_path, _caso_tope(), ["A"], tope=2)
    por = {f["cliente"]: f for f in r["filas"]}
    assert por["003"]["legajo_reemplazo"] == por["002"]["legajo_reemplazo"] == "X"
    assert por["003"]["segundo_legajo"] == "Y"
    assert por["001"]["legajo_reemplazo"] == "Y" and por["001"]["segundo_legajo"] == ""
    assert por["001"]["motivo"] == "VX completo (tope 2); 2º candidato; 5 de 10 clientes cercanos son de este vendedor"
    assert r["resumen"] == {
        "cargas": [dict(legajo="X", vendedor="VX", tipo="MINORISTA PLAZA", n=2, kilos=0, visitas=0,
                        enTope=True, superaTope=False, propio=dict(n=5, kilos=0, visitas=0),
                        queda=dict(n=7, kilos=0, visitas=0), pct_kilos=None, ruta_dia=[0] * 6),
                   dict(legajo="Y", vendedor="VY", tipo="MINORISTA PLAZA", n=1, kilos=0, visitas=0,
                        enTope=False, superaTope=False, propio=dict(n=5, kilos=0, visitas=0),
                        queda=dict(n=6, kilos=0, visitas=0), pct_kilos=None, ruta_dia=[0] * 6)],
        "revisar": 0, "sinReemplazo": 0, "manuales": 0, "total": dict(n=3, kilos=0, visitas=0)}
    sin_tope = correr(tmp_path, _caso_tope(), ["A"])
    assert {f["legajo_reemplazo"] for f in sin_tope["filas"]} == {"X"}
    assert sin_tope["resumen"]["cargas"][0]["enTope"] is False


def test_extension_fuera_de_los_k_y_sin_reemplazo_por_tope(tmp_path):
    cfg = dict(CFG, k_vecinos=2)   # solo votan los 2 más cercanos: siempre de X
    clientes = (grupo("X", "X", -32.950, -60.650, 3) + grupo("Y", "Y", -32.950, -60.630, 3)
                + [cli("a1", -32.951, -60.650, "A"), cli("a2", -32.952, -60.650, "A"),
                   cli("a3", -32.953, -60.650, "A")])
    r = correr(tmp_path, clientes, ["A"], tope=1, cfg=cfg)
    por = {f["cliente"]: f for f in r["filas"]}
    assert por["a1"]["legajo_reemplazo"] == "X"
    assert por["a1"]["motivo"] == "2 de 2 clientes cercanos son de este vendedor"
    assert por["a2"]["legajo_reemplazo"] == "Y"
    assert por["a2"]["motivo"] == ("VX completo (tope 1); 2º candidato; "
                                   "sin candidato cercano con cupo; vendedor con cliente más cercano")
    a3 = por["a3"]
    assert (a3["legajo_reemplazo"], a3["reemplazo"], a3["dist_reemplazo_m"], a3["confianza"], a3["motivo"]) == \
           ("", "", None, "SIN REEMPLAZO", "todos los candidatos llegaron al tope (1)")
    assert r["resumen"]["sinReemplazo"] == 1


def test_sin_otros_vendedores_en_la_sucursal(tmp_path):
    clientes = grupo("A", "A", -32.950, -60.650, 2) + grupo("Z", "Z", -32.950, -60.650, 2, suc="Otra")
    r = correr(tmp_path, clientes, ["A"])
    assert all(f["confianza"] == "SIN REEMPLAZO" and f["motivo"] == "sin otros vendedores compatibles en la sucursal"
               for f in r["filas"])
    assert r["resumen"] == {"cargas": [], "revisar": 0, "sinReemplazo": 2, "manuales": 0,
                            "total": dict(n=2, kilos=0, visitas=0)}


def test_revisar_si_el_reemplazo_queda_lejos(tmp_path):
    clientes = grupo("X", "X", -32.950, -60.650, 3) + [cli("a", -33.040, -60.650, "A")]   # ~10 km al sur
    r = correr(tmp_path, clientes, ["A"])
    f = r["filas"][0]
    assert f["confianza"] == "REVISAR" and 9900 < f["dist_reemplazo_m"] < 10100
    assert r["resumen"]["revisar"] == 1


def _caso_horeca():
    # Titular HORECA "HA" con 2 bares en ROSARIO. Otro HORECA "HB" en ROSARIO a ~1,9 km; un Plaza "P" pegado.
    # "HB" además tiene un cliente en FUNES, más cerca de los bares de HA que sus clientes de ROSARIO.
    return ([cli("ha1", -32.9500, -60.6500, "HA", tipo="HORECA"), cli("ha2", -32.9510, -60.6500, "HA", tipo="HORECA")]
            + grupo("HB", "HB", -32.950, -60.630, 3, tipo="HORECA")
            + [cli("hbf", -32.9505, -60.6450, "HB", tipo="HORECA", ciudad="FUNES")]
            + grupo("P", "P", -32.9502, -60.6501, 3))


def test_horeca_va_al_horeca_de_su_ciudad(tmp_path):
    por = {f["cliente"]: f for f in correr(tmp_path, _caso_horeca(), ["HA"])["filas"]}
    f = por["ha1"]
    assert (f["legajo_reemplazo"], f["tipo_reemplazo"]) == ("HB", "HORECA")
    assert f["motivo"] == "HORECA atiende ROSARIO (3 clientes)"          # el de FUNES no cuenta
    assert 440 < f["dist_reemplazo_m"] < 500                             # su cliente más cercano es el de FUNES (~467 m)
    assert f["segundo_legajo"] == "P"
    assert [c["legajo"] for c in f["candidatos"]] == ["HB", "P"]


def test_horeca_sin_otro_horeca_en_su_ciudad_va_al_minorista(tmp_path):
    clientes = [dict(c, ciudad="ARIAS") if c["legajo"] == "HA" else c for c in _caso_horeca()]
    f = correr(tmp_path, clientes, ["HA"])["filas"][0]
    assert f["legajo_reemplazo"] == "P"
    assert f["motivo"] == "sin HORECA en ARIAS; 3 de 3 clientes cercanos son de este vendedor"
    assert [c["legajo"] for c in f["candidatos"]] == ["P"]


def test_horeca_con_ciudad_vacia(tmp_path):
    clientes = [dict(c, ciudad="") if c["legajo"] == "HA" else c for c in _caso_horeca()]
    f = correr(tmp_path, clientes, ["HA"])["filas"][0]
    assert f["legajo_reemplazo"] == "P" and f["motivo"].startswith("sin HORECA en ciudad desconocida; ")


def test_horeca_de_la_ciudad_lleno_pasa_al_minorista(tmp_path):
    por = {f["cliente"]: f for f in correr(tmp_path, _caso_horeca(), ["HA"], tope=1)["filas"]}
    llenos = [f for f in por.values() if f["legajo_reemplazo"] == "P"]
    assert len(llenos) == 1
    assert llenos[0]["motivo"] == ("HORECA de ROSARIO sin cupo; VHB completo (tope 1); 2º candidato; "
                                   "3 de 3 clientes cercanos son de este vendedor")


def test_filas_traen_kilos_frecuencia_y_totales(tmp_path):
    clientes = (grupo("X", "X", -32.950, -60.650, 3)
                + [cli("a1", -32.951, -60.650, "A", kilos=1000.25, frec=2),
                   cli("a2", -32.952, -60.650, "A", kilos=-12.5, frec=3)])
    r = correr(tmp_path, clientes, ["A"])
    por = {f["cliente"]: f for f in r["filas"]}
    assert (por["a1"]["kilos_12m"], por["a1"]["frec_visita"]) == (1000.25, 2)
    assert por["a1"]["propuesto_legajo"] == "X" and por["a1"]["manual"] is False
    assert r["resumen"]["cargas"][0]["kilos"] == 987.8 and r["resumen"]["cargas"][0]["visitas"] == 0.83
    # frec_visita es el intervalo en semanas: 1/2 + 1/3 visitas por semana (antes se sumaba el valor crudo, 5)
    assert r["resumen"]["total"] == dict(n=2, kilos=987.8, visitas=0.83)


def test_determinista_ante_el_orden_de_entrada(tmp_path):
    base = _caso_tope()
    mezclado = base[:]
    random.Random(1).shuffle(mezclado)
    assert correr(tmp_path, base, ["A"], tope=2) == correr(tmp_path, mezclado, ["A"], tope=2)


@pytest.mark.parametrize("tope", [0, -3, 2.5, "10"])
def test_tope_invalido_es_error(tmp_path, tope):
    out = correr(tmp_path, _caso_tope(), ["A"], tope=tope, check=False)
    assert out.returncode != 0 and "tope inválido" in out.stderr


ENCABEZADO = ("cliente;nombre;calle;ciudad;zona;kilos_ult12m;frec_visita;legajo_titular;titular;tipo_titular;"
              "legajo_reemplazo;reemplazo;tipo_reemplazo;segundo_legajo;segundo_vendedor;dist_reemplazo_m;confianza;motivo;"
              "criterio;dias_visita;intervalo_sem")


def test_csv_con_bom_separador_y_escapes(tmp_path):
    clientes = (grupo("X", "X", -32.950, -60.650, 3)
                + [cli("a1", -32.951, -60.650, "A", nombre='BAR "EL; PUNTO"', kilos=1234.56, frec=3),
                   cli("a2", -32.952, -60.650, "A", kilos=-12.5),
                   cli("a3", -32.953, -60.650, "A", zona="Z2", nombre="=SUMA(1;2)")])
    csv = correr(tmp_path, clientes, ["A"], tope=1)["csv"]
    assert csv.startswith("\ufeff" + ENCABEZADO + "\r\n")
    lineas = csv[1:].split("\r\n")
    assert len(lineas) == 5 and lineas[-1] == ""           # encabezado + 3 filas + salto final
    assert all(l.endswith(";Cercanía;;") for l in lineas[1:4])   # sin plan: dias_visita e intervalo_sem vacíos
    # Códigos como ="..." (Excel no les borra los ceros) y kilos con coma decimal.
    assert lineas[1].startswith('="a1";"BAR ""EL; PUNTO""";CALLE a1;ROSARIO;="Z1";1234,6;3;="A";VA;MINORISTA PLAZA;="X";VX;')
    sin = lineas[2].split(";")
    assert sin[0] == '="a2"' and sin[5] == "-12,5"         # kilos negativos crudos, sin ' adelante
    assert sin[15] == "" and sin[16] == "SIN REEMPLAZO"    # distancia vacía, no "null"
    assert sin[10] == "" and sin[13] == ""                 # sin reemplazo: legajo vacío, no =""
    assert lineas[3].startswith('="a3";"\'=SUMA(1;2)";CALLE a3;')


def test_cambio_manual_y_vuelta_al_propuesto(tmp_path):
    base = _caso_tope()                                     # X pegado, Y a ~1,9 km; A con 3 clientes
    r = correr(tmp_path, base, ["A"], tope=2, cambios=[{"cliente": "003", "legajo": "Y"}])
    por = {f["cliente"]: f for f in r["filas"]}
    f = por["003"]
    assert (f["legajo_reemplazo"], f["reemplazo"], f["manual"]) == ("Y", "VY", True)
    assert f["motivo"] == "cambio manual (propuesto: VX)" and f["confianza"] == "OK"
    assert f["dist_reemplazo_m"] == next(c["dist_m"] for c in f["candidatos"] if c["legajo"] == "Y")
    assert f["segundo_legajo"] == "Y"                        # el 2º no cambia
    assert r["resumen"]["manuales"] == 1
    assert {c["legajo"]: c["n"] for c in r["resumen"]["cargas"]} == {"X": 1, "Y": 2}
    vuelta = correr(tmp_path, base, ["A"], tope=2,
                    cambios=[{"cliente": "003", "legajo": "Y"}, {"cliente": "003", "legajo": "X"}])
    assert vuelta == correr(tmp_path, base, ["A"], tope=2)    # volver al propuesto restaura todo


def test_cambio_manual_puede_superar_el_tope(tmp_path):
    r = correr(tmp_path, _caso_tope(), ["A"], tope=2, cambios=[{"cliente": "001", "legajo": "X"}])
    x = next(c for c in r["resumen"]["cargas"] if c["legajo"] == "X")
    assert (x["n"], x["enTope"], x["superaTope"]) == (3, True, True)


def test_cambio_manual_a_sin_reemplazo_y_errores(tmp_path):
    cfg = dict(CFG, k_vecinos=2)
    clientes = (grupo("X", "X", -32.950, -60.650, 3) + grupo("Y", "Y", -32.950, -60.630, 3)
                + [cli("a1", -32.951, -60.650, "A"), cli("a2", -32.952, -60.650, "A"), cli("a3", -32.953, -60.650, "A")])
    r = correr(tmp_path, clientes, ["A"], tope=1, cfg=cfg, cambios=[{"cliente": "a3", "legajo": "Y"}])
    a3 = next(f for f in r["filas"] if f["cliente"] == "a3")
    assert a3["motivo"] == "cambio manual (propuesto: sin reemplazo)" and a3["confianza"] == "OK"
    assert r["resumen"]["sinReemplazo"] == 0
    for cambio, msj in [({"cliente": "a1", "legajo": "ZZ"}, "vendedor no compatible"),
                        ({"cliente": "nadie", "legajo": "X"}, "cliente no encontrado")]:
        out = correr(tmp_path, clientes, ["A"], tope=1, cfg=cfg, cambios=[cambio], check=False)
        assert out.returncode != 0 and msj in out.stderr


def test_nombre_de_archivo():
    out = subprocess.run(["node", "-e", "const R = require('./static/reemplazos.js');"
                          "process.stdout.write(R.nombreArchivo('Casa Central', new Date(2026, 8, 30)) + '|' +"
                          " R.nombreArchivo('Córdoba', new Date(2026, 0, 5)))"],
                         cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", check=True)
    assert out.stdout == "reemplazos_Casa_Central_2026-09-30.csv|reemplazos_Córdoba_2026-01-05.csv"


@pytest.mark.skipif(not (RAIZ / "base_clientes.csv").exists(), reason="requiere los CSV reales")
def test_humo_con_datos_reales(tmp_path):
    from gdt.datos import cargar_clientes, cargar_config
    clientes, _ = cargar_clientes(RAIZ / "base_clientes.csv", RAIZ / "zonas_vendedores.csv")
    cfg = cargar_config(RAIZ / "config.json")
    ros = clientes[clientes.sucursal == "Rosario"]
    minor = ros[ros.tipo != "HORECA"].legajo.value_counts().index[0]
    horeca = ros[ros.tipo == "HORECA"].legajo.value_counts().index[0]
    cols = ["cliente", "nombre", "calle", "ciudad", "lat", "lon", "legajo", "vendedor", "tipo", "zona", "sucursal",
            "kilos_12m", "frec_visita"]
    r = correr(tmp_path, clientes[cols].fillna("").to_dict(orient="records"), [minor, horeca], tope=None, cfg=cfg)
    assert len(r["filas"]) == int(ros.legajo.isin([minor, horeca]).sum())
    reemplazos = {f["legajo_reemplazo"] for f in r["filas"]}
    assert "" not in reemplazos and not reemplazos & {minor, horeca}
    assert reemplazos <= set(ros.legajo)
    horeca_ciudad = {(l, ci) for l, ci in zip(ros[ros.tipo == "HORECA"].legajo, ros[ros.tipo == "HORECA"].ciudad)}
    for f in r["filas"]:
        if f["tipo_titular"] != "HORECA":
            assert f["tipo_reemplazo"] != "HORECA"
        elif f["tipo_reemplazo"] == "HORECA":
            assert (f["legajo_reemplazo"], f["ciudad"]) in horeca_ciudad
    assert r["resumen"]["total"]["n"] == len(r["filas"])
    assert r["csv"].count("\r\n") == len(r["filas"]) + 1


def test_resumen_trae_cartera_propia_y_como_queda_cada_reemplazante(tmp_path):
    """Por reemplazante: su cartera de hoy en la sucursal (solo la suya), lo que recibe y cómo queda."""
    clientes = (grupo("X", "X", -32.950, -60.650, 3, kilos=100.0, frec=2)         # X: 3 cl, 300 kg, 1,5 visitas/sem
                + grupo("X", "X", -32.950, -60.650, 1, suc="Otra", kilos=999.0)   # misma clave, otra sucursal
                + [cli("a1", -32.951, -60.650, "A", kilos=50.0, frec=1),
                   cli("a2", -32.952, -60.650, "A", kilos=25.5, frec=1)])
    r = correr(tmp_path, clientes, ["A"])
    x = r["resumen"]["cargas"][0]
    assert x["propio"] == dict(n=3, kilos=300.0, visitas=1.5)    # frec_visita 2 = cada 2 semanas: 0,5 por cliente
    assert (x["n"], x["kilos"], x["visitas"]) == (2, 75.5, 2)
    assert x["queda"] == dict(n=5, kilos=375.5, visitas=3.5)
    assert x["pct_kilos"] == 25.2                                                  # 75,5 / 300, a un decimal


def test_cartera_propia_se_mantiene_tras_un_cambio_manual(tmp_path):
    base = _caso_tope()                                      # X e Y con 5 clientes cada uno, sin kilos
    r = correr(tmp_path, base, ["A"], tope=2, cambios=[{"cliente": "003", "legajo": "Y"}])
    por = {c["legajo"]: c for c in r["resumen"]["cargas"]}
    assert por["X"]["propio"] == por["Y"]["propio"] == dict(n=5, kilos=0, visitas=0)
    assert por["Y"]["queda"] == dict(n=7, kilos=0, visitas=0) and por["Y"]["pct_kilos"] is None   # sin kilos propios


def test_reemplazantes_habilitados_restringen_el_pool(tmp_path):
    """Con una lista de habilitados, solo ellos reciben clientes y solo ellos son candidatos del cambio manual."""
    base = _caso_tope()                                     # X pegado a los de A, Y a ~1,9 km
    r = correr(tmp_path, base, ["A"], reemplazantes=["Y"])
    assert {f["legajo_reemplazo"] for f in r["filas"]} == {"Y"}
    assert all([c["legajo"] for c in f["candidatos"]] == ["Y"] for f in r["filas"])
    assert [c["legajo"] for c in r["resumen"]["cargas"]] == ["Y"]
    assert r["resumen"]["cargas"][0]["propio"]["n"] == 5
    # Un ausente en la lista de habilitados no cuenta: sigue ausente.
    assert correr(tmp_path, base, ["A"], reemplazantes=["A", "Y"]) == r
    # Sin lista (null) se comporta como siempre: todos los de la sucursal.
    assert {f["legajo_reemplazo"] for f in correr(tmp_path, base, ["A"], reemplazantes=None)["filas"]} == {"X"}


def test_sin_habilitados_compatibles_queda_sin_reemplazo(tmp_path):
    r = correr(tmp_path, _caso_tope(), ["A"], reemplazantes=[])
    assert all(f["confianza"] == "SIN REEMPLAZO" and f["motivo"] == "ningún reemplazante habilitado es compatible"
               for f in r["filas"])
    assert r["resumen"]["cargas"] == [] and r["resumen"]["sinReemplazo"] == 3


def cuenta(r):
    return Counter(f["legajo_reemplazo"] for f in r["filas"])


def _caso_parejo():
    # X, Y y Z cerca de los 9 clientes de A (X a ~110 m, Y a ~890 m, Z a ~1,7 km): por cercanía todo va a X.
    return (grupo("X", "X", -32.951, -60.650, 3) + grupo("Y", "Y", -32.958, -60.650, 3)
            + grupo("Z", "Z", -32.965, -60.650, 3)
            + [cli(f"a{i}", -32.950, -60.650 + i * 0.0002, "A") for i in range(9)])


def test_cercania_explicita_es_igual_a_no_elegir_criterio(tmp_path):
    assert correr(tmp_path, _caso_tope(), ["A"], tope=2, criterio="cercania") == correr(tmp_path, _caso_tope(), ["A"], tope=2)


def test_parejo_en_clientes_reparte_igual(tmp_path):
    assert cuenta(correr(tmp_path, _caso_parejo(), ["A"])) == {"X": 9}
    r = correr(tmp_path, _caso_parejo(), ["A"], criterio="parejo_clientes")
    assert cuenta(r) == {"X": 3, "Y": 3, "Z": 3}
    assert all(f["criterio"] == "Parejo en clientes" for f in r["filas"])
    assert all(f["motivo"].startswith("parejo en clientes: el que menos había recibido dentro de 5 km (") for f in r["filas"])
    assert r["criterio"] == {"clave": "parejo_clientes", "medida": "clientes", "radio_m": 5000, "etiqueta": "Parejo en clientes"}


def test_parejo_en_kilos_reparte_primero_el_grande_y_compensa_con_los_chicos(tmp_path):
    base = (grupo("X", "X", -32.951, -60.650, 3) + grupo("Y", "Y", -32.958, -60.650, 3)
            + [cli("g", -32.950, -60.650, "A", kilos=900.0)]
            + [cli(f"c{i}", -32.950, -60.650 + (i + 1) * 0.0002, "A", kilos=100.0) for i in range(6)])
    r = correr(tmp_path, base, ["A"], criterio="parejo_kilos")
    por = {f["cliente"]: f["legajo_reemplazo"] for f in r["filas"]}
    assert por["g"] == "X" and all(por[f"c{i}"] == "Y" for i in range(6))     # 900 kg contra 600 kg
    kilos = {c["legajo"]: c["kilos"] for c in r["resumen"]["cargas"]}
    assert abs(kilos["X"] - kilos["Y"]) < 900                                  # la diferencia es menor que el más grande
    g = next(f for f in r["filas"] if f["cliente"] == "g")
    assert g["motivo"] == "parejo en kilos: el que menos había recibido dentro de 5 km (0,0 kg)"
    c0 = next(f for f in r["filas"] if f["cliente"] == "c0")
    assert c0["segundo_legajo"] == "X"


def test_mismo_porcentaje_da_mas_al_que_tiene_mas(tmp_path):
    base = (grupo("X", "X", -32.951, -60.650, 10, kilos=100.0)                 # 1.000 kg hoy
            + grupo("Y", "Y", -32.958, -60.650, 5, kilos=100.0)                # 500 kg hoy
            + [cli(f"a{i}", -32.950, -60.650 + i * 0.0002, "A", kilos=50.0) for i in range(6)])
    r = correr(tmp_path, base, ["A"], criterio="mismo_pct", medida="kilos")
    assert cuenta(r) == {"X": 4, "Y": 2}                                       # los dos suben 20 %
    assert all(f["criterio"] == "Mismo % de aumento (kilos)" for f in r["filas"])
    assert all(f["motivo"].startswith("mismo % de aumento en kilos: queda +") for f in r["filas"])


def test_nivelar_le_da_primero_al_de_cartera_mas_chica(tmp_path):
    base = (grupo("X", "X", -32.951, -60.650, 10, kilos=100.0)                 # 1.000 kg, el más cercano
            + grupo("Y", "Y", -32.958, -60.650, 2, kilos=100.0)                # 200 kg
            + [cli(f"a{i}", -32.950, -60.650 + i * 0.0002, "A", kilos=100.0) for i in range(4)])
    r = correr(tmp_path, base, ["A"], criterio="nivelar")                      # medida por defecto: kilos
    assert cuenta(r) == {"Y": 4}
    assert r["filas"][0]["criterio"] == "Nivelar carteras (kilos)"
    assert all(f["motivo"].startswith("nivelar en kilos: cartera más chica dentro de 5 km (") for f in r["filas"])


def test_radio_deja_afuera_a_los_lejanos_y_sin_nadie_adentro_va_al_mas_cercano_para_revisar(tmp_path):
    base = (grupo("X", "X", -32.951, -60.650, 3) + grupo("Z", "Z", -33.050, -60.650, 3)   # Z a ~11 km
            + [cli(f"a{i}", -32.950, -60.650 + i * 0.0002, "A") for i in range(4)])
    assert cuenta(correr(tmp_path, base, ["A"], criterio="parejo_clientes")) == {"X": 4}
    r = correr(tmp_path, base, ["A"], criterio="parejo_clientes", radio_m=100)          # X queda a más de 100 m
    assert cuenta(r) == {"X": 4}
    assert all(f["confianza"] == "REVISAR"
               and f["motivo"] == "nadie con cupo dentro de 0,1 km; vendedor con cliente más cercano" for f in r["filas"])


def test_parejo_respeta_el_tope(tmp_path):
    r = correr(tmp_path, _caso_parejo(), ["A"], tope=2, criterio="parejo_clientes")
    assert cuenta(r) == {"X": 2, "Y": 2, "Z": 2, "": 3}
    assert sum(f["motivo"] == "todos los candidatos llegaron al tope (2)" for f in r["filas"]) == 3


def test_titular_horeca_se_reparte_parejo_entre_los_horeca_de_su_ciudad_sin_radio(tmp_path):
    base = (grupo("H1", "H1", -32.951, -60.650, 3, tipo="HORECA")
            + grupo("H2", "H2", -33.050, -60.650, 3, tipo="HORECA")            # misma ciudad, a ~11 km
            + grupo("P", "P", -32.950, -60.651, 3)
            + [cli(f"h{i}", -32.950, -60.650 + i * 0.0002, "HA", tipo="HORECA") for i in range(4)])
    r = correr(tmp_path, base, ["HA"], criterio="parejo_clientes")
    assert cuenta(r) == {"H1": 2, "H2": 2}
    assert all("entre los HORECA de ROSARIO" in f["motivo"] for f in r["filas"])


def test_csv_trae_el_criterio(tmp_path):
    csv = correr(tmp_path, _caso_parejo(), ["A"], criterio="parejo_kilos")["csv"]
    lineas = csv[1:].split("\r\n")
    assert lineas[0].endswith(";criterio;dias_visita;intervalo_sem")
    assert all(l.endswith(";Parejo en kilos;;") for l in lineas[1:-1])


@pytest.mark.parametrize("extra, error", [
    (dict(criterio="al_azar"), "criterio inválido"),
    (dict(criterio="nivelar", medida="litros"), "medida inválida"),
    (dict(criterio="parejo_kilos", radio_m=0), "radio inválido"),
    (dict(criterio="parejo_kilos", radio_m=2.5), "radio inválido"),
    (dict(criterio="parejo_kilos", radio_m="5"), "radio inválido"),
])
def test_opciones_de_criterio_invalidas_son_error(tmp_path, extra, error):
    out = correr(tmp_path, _caso_tope(), ["A"], check=False, **extra)
    assert out.returncode != 0 and error in out.stderr


def test_radio_solo_se_valida_si_el_criterio_lo_usa(tmp_path):
    # Con un umbral no entero en la config, cercanía (no usa radio) anda; un criterio con radio y sin radio_m falla.
    cfg = dict(CFG, umbral_revisar_m=5000.5)
    r = correr(tmp_path, _caso_tope(), ["A"], cfg=cfg)
    assert r["criterio"]["radio_m"] is None
    out = correr(tmp_path, _caso_tope(), ["A"], cfg=cfg, criterio="parejo_clientes", check=False)
    assert out.returncode != 0 and "radio inválido" in out.stderr
    assert correr(tmp_path, _caso_tope(), ["A"], cfg=cfg, criterio="parejo_clientes", radio_m=3000)["criterio"]["radio_m"] == 3000


def test_visitas_por_semana_con_plan_sin_plan_y_sin_nada(tmp_path):
    clientes = (grupo("X", "X", -32.950, -60.650, 3)
                + [cli("p", -32.951, -60.650, "A", dias=[1, 4], intervalo=2),     # plan: 2 días cada 2 semanas
                   cli("f", -32.952, -60.650, "A", frec=2),                       # sin plan: frec_visita es el intervalo
                   cli("n", -32.953, -60.650, "A")])
    r = correr(tmp_path, clientes, ["A"])
    por = {f["cliente"]: f for f in r["filas"]}
    assert (por["p"]["visitas_sem"], por["f"]["visitas_sem"], por["n"]["visitas_sem"]) == (1.0, 0.5, 0)
    assert por["p"]["carga_dia"] == [0.5, 0, 0, 0.5, 0, 0] and por["f"]["carga_dia"] == [0] * 6
    assert r["resumen"]["total"]["visitas"] == 1.5


def test_parejo_en_visitas_pesa_mas_al_cliente_semanal_que_al_mensual(tmp_path):
    clientes = (grupo("X", "X", -32.950, -60.650, 3) + grupo("Y", "Y", -32.9501, -60.650, 3)
                + [cli("a0", -32.951, -60.650, "A", frec=1)]                       # semanal: 1 visita/sem
                + [cli(f"a{i}", -32.951, -60.650 + i * 0.0001, "A", frec=4) for i in range(1, 4)])   # mensuales: 0,25
    por = {f["cliente"]: f for f in correr(tmp_path, clientes, ["A"], criterio="parejo_visitas")["filas"]}
    semanal = por["a0"]["legajo_reemplazo"]
    assert [por[f"a{i}"]["legajo_reemplazo"] for i in (1, 2, 3)] == [({"X", "Y"} - {semanal}).pop()] * 3


def test_csv_trae_dias_e_intervalo_del_plan(tmp_path):
    clientes = grupo("X", "X", -32.950, -60.650, 3) + [cli("p", -32.951, -60.650, "A", dias=[1, 4], intervalo=2)]
    csv = correr(tmp_path, clientes, ["A"])["csv"]
    assert csv.split("\r\n")[1].endswith(";Cercanía;Lu-Ju;2")


def _caso_margen():
    # X pegado (~110 m) e Y a ~890 m de los 4 clientes de A, de 100, 60, 59 y 58 kg (se reparten en ese orden).
    return (grupo("X", "X", -32.951, -60.650, 3) + grupo("Y", "Y", -32.958, -60.650, 3)
            + [cli(f"a{i}", -32.950, -60.650 + i * 0.0002, "A", kilos=k) for i, k in enumerate([100.0, 60.0, 59.0, 58.0])])


def _reemp(r):
    return {f["cliente"]: f["legajo_reemplazo"] for f in r["filas"]}


def test_criterio2_con_margen_0_o_sin_empates_queda_como_el_criterio_1(tmp_path):
    solo = correr(tmp_path, _caso_margen(), ["A"], criterio="parejo_kilos")
    assert _reemp(solo) == {"a0": "X", "a1": "Y", "a2": "Y", "a3": "X"}
    con = correr(tmp_path, _caso_margen(), ["A"], criterio="parejo_kilos", criterio2="cercania", margen_pct=0)
    assert _reemp(con) == _reemp(solo)
    assert con["criterio"]["etiqueta"] == "Parejo en kilos → Cercanía (margen 0 %)"


def test_criterio2_cercania_con_margen_amplio_elige_al_mas_cercano_entre_los_casi_parejos(tmp_path):
    r = correr(tmp_path, _caso_margen(), ["A"], criterio="parejo_kilos", criterio2="cercania", margen_pct=100)
    por = {f["cliente"]: f for f in r["filas"]}
    # a2 (59 kg): X tiene 100 e Y 60; con margen 100 % ambos están dentro de 2 × 60, y gana el más cercano.
    assert _reemp(r)["a2"] == "X"
    assert por["a2"]["motivo"].endswith("; desempate por cercanía entre 2 dentro del 100 %")
    assert "desempate" not in por["a1"]["motivo"]          # a1: solo Y estaba en 0, no hubo lista de empatados
    assert r["criterio"]["etiqueta"] == "Parejo en kilos → Cercanía (margen 100 %)" == por["a0"]["criterio"]
    assert r["criterio"]["criterio2"] == "cercania" and r["criterio"]["margen_pct"] == 100
    chico = correr(tmp_path, _caso_margen(), ["A"], criterio="parejo_kilos", criterio2="cercania", margen_pct=10)
    assert _reemp(chico)["a2"] == "Y"                      # con 10 %, X (100) queda fuera de 66


def test_criterio2_parejo_ordena_a_los_casi_empatados_por_su_propia_medida(tmp_path):
    r = correr(tmp_path, _caso_margen(), ["A"], criterio="parejo_kilos", criterio2="parejo_clientes", margen_pct=100)
    por = {f["cliente"]: f for f in r["filas"]}
    assert por["a2"]["legajo_reemplazo"] == "X" and "desempate por parejo en clientes entre 2 dentro del 100 %" in por["a2"]["motivo"]
    assert por["a3"]["legajo_reemplazo"] == "Y"            # X ya suma 159 kg: queda fuera de 2 × 60
    assert r["csv"].count(";Parejo en kilos → Parejo en clientes (margen 100 %);") == 4


def test_criterio2_margen_por_defecto_10(tmp_path):
    r = correr(tmp_path, _caso_margen(), ["A"], criterio="parejo_kilos", criterio2="cercania")
    assert r["criterio"]["margen_pct"] == 10 and r["criterio"]["etiqueta"].endswith("(margen 10 %)")


def test_criterio2_con_criterio1_cercania_se_ignora_y_no_se_valida(tmp_path):
    base = correr(tmp_path, _caso_margen(), ["A"])
    r = correr(tmp_path, _caso_margen(), ["A"], criterio2="no_existe", margen_pct=500)
    assert r == base and "criterio2" not in r["criterio"]


@pytest.mark.parametrize("extra, error", [
    (dict(criterio="parejo_kilos", criterio2="parejo_kilos"), "no puede ser igual"),
    (dict(criterio="parejo_kilos", criterio2="al_azar"), "criterio 2 inválido"),
    (dict(criterio="parejo_kilos", criterio2="mismo_pct"), "criterio 2 inválido"),
    (dict(criterio="parejo_kilos", criterio2="cercania", margen_pct=-1), "margen inválido"),
    (dict(criterio="parejo_kilos", criterio2="cercania", margen_pct=101), "margen inválido"),
    (dict(criterio="parejo_kilos", criterio2="cercania", margen_pct="10"), "margen inválido"),
])
def test_criterio2_invalido_es_error(tmp_path, extra, error):
    out = correr(tmp_path, _caso_margen(), ["A"], check=False, **extra)
    assert out.returncode != 0 and error in out.stderr


def _plan(prefijo, legajo, lat, dias, n, intervalo=1, lon=-60.650):
    return [cli(f"{prefijo}{i}", lat, lon + i * 0.0001, legajo, dias=dias, intervalo=intervalo) for i in range(n)]


def _rutas():
    # X (a ~110 m) tiene 2 clientes el lunes y 2 el martes; Y (a ~890 m), 2 el martes y 2 el miércoles: mismo total semanal.
    return (_plan("x1", "X", -32.951, [1], 2) + _plan("x2", "X", -32.951, [2], 2, lon=-60.652)
            + _plan("y2", "Y", -32.958, [2], 2) + _plan("y3", "Y", -32.958, [3], 2, lon=-60.652))


def test_ruta_dia_manda_el_cliente_del_lunes_al_del_lunes_mas_liviano(tmp_path):
    clientes = _rutas() + [cli("a1", -32.950, -60.650, "A", dias=[1], intervalo=1)]
    r = correr(tmp_path, clientes, ["A"], criterio="ruta_dia")
    f = r["filas"][0]
    assert f["legajo_reemplazo"] == "Y"                    # X está más cerca, pero tiene 2 visitas el lunes e Y ninguna
    assert f["motivo"] == "ruta pareja por día: Lu queda en 1,0 visitas/sem dentro de 5 km"
    assert f["criterio"] == "Ruta pareja por día" and f["confianza"] == "OK"
    por = {c["legajo"]: c for c in r["resumen"]["cargas"]}
    assert por["Y"]["ruta_dia"] == [1, 2, 2, 0, 0, 0]       # propio [0,2,2,0,0,0] + lo que recibe el lunes


def test_ruta_dia_alterna_los_clientes_del_mismo_dia(tmp_path):
    clientes = (_plan("x", "X", -32.951, [1], 1) + _plan("y", "Y", -32.958, [1], 1)
                + [cli(f"a{i}", -32.950, -60.650 + i * 0.0002, "A", dias=[1], intervalo=1) for i in range(4)])
    r = correr(tmp_path, clientes, ["A"], criterio="ruta_dia")
    assert cuenta(r) == {"X": 2, "Y": 2}
    assert [c["ruta_dia"][0] for c in r["resumen"]["cargas"]] == [3, 3]


def test_ruta_dia_sin_plan_va_a_la_ruta_semanal_mas_liviana(tmp_path):
    clientes = (_plan("x1", "X", -32.951, [1], 3) + _plan("y1", "Y", -32.958, [1], 1)
                + [cli("a1", -32.950, -60.650, "A")])
    f = correr(tmp_path, clientes, ["A"], criterio="ruta_dia")["filas"][0]
    assert f["legajo_reemplazo"] == "Y"
    assert f["motivo"] == "ruta pareja por día (cliente sin plan): ruta semanal más liviana dentro de 5 km (1,0 visitas/sem)"


def test_ruta_dia_respeta_el_radio_y_el_tope(tmp_path):
    lejos = _plan("z", "Z", -33.050, [1], 1)               # ~11 km: fuera del radio de 5 km
    clientes = (_plan("x", "X", -32.951, [1], 2) + lejos
                + [cli(f"a{i}", -32.950, -60.650 + i * 0.0002, "A", dias=[1], intervalo=1) for i in range(3)])
    r = correr(tmp_path, clientes, ["A"], criterio="ruta_dia")
    assert cuenta(r) == {"X": 3}                           # Z está vacío, pero fuera del radio
    r = correr(tmp_path, clientes, ["A"], criterio="ruta_dia", tope=2)
    assert cuenta(r)["X"] == 2 and [f["confianza"] for f in r["filas"]].count("REVISAR") == 1   # el tercero cae a Z (REVISAR)


def test_ruta_dia_como_criterio_2_desempata_por_la_ruta_del_dia(tmp_path):
    clientes = _rutas() + [cli("a1", -32.950, -60.650, "A", dias=[1], intervalo=1, kilos=10.0)]
    r = correr(tmp_path, clientes, ["A"], criterio="parejo_clientes", criterio2="ruta_dia", margen_pct=0)
    f = r["filas"][0]
    assert f["legajo_reemplazo"] == "Y" and "desempate por ruta pareja por día entre 2 dentro del 0 %" in f["motivo"]


def test_resumir_devuelve_ruta_dia_con_lo_propio_y_lo_recibido(tmp_path):
    r = correr(tmp_path, _rutas() + [cli("a1", -32.950, -60.650, "A", dias=[1, 4], intervalo=2)], ["A"])
    x = r["resumen"]["cargas"][0]
    assert x["legajo"] == "X" and x["ruta_dia"] == [2.5, 2, 0, 0.5, 0, 0]
