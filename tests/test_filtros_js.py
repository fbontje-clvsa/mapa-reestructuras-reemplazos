"""Lógica de filtros (static/filtros.js), probada vía Node con clientes sintéticos.
Fila de cliente: [lat, lon, legajo, zona, tipo_cliente, nombre, ciudad, codigo, calle, kilos_12m, frec_visita, plaza_campana]."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
JS = RAIZ / "static" / "filtros.js"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="requiere node")

V = {
    "1": dict(nombre="Ana", tipo="MINORISTA PLAZA", supervisor="BRUCE GABRIEL"),
    "2": dict(nombre="Beto", tipo="MINORISTA CAMPA", supervisor="MOLINA NESTOR"),
    "3": dict(nombre="Hugo", tipo="HORECA", supervisor="BRUCE GABRIEL"),
}


def fila(cod, legajo, tipo_cli="TRADICIONAL", ciudad="ROSARIO", kilos=100.0, frec=2, pc="PLAZA"):
    return [-32.9, -60.6, legajo, "Z", tipo_cli, f"CLI {cod}", ciudad, cod, "CALLE", kilos, frec, pc]


CLIENTES = [
    fila("a", "1"),
    fila("b", "1", tipo_cli="KIOSCOS", kilos=5, frec=0),
    fila("c", "2", ciudad="FUNES", frec=7, pc="CAMPAÑA"),
    fila("d", "3", tipo_cli="BAR PUBLICO", kilos=900, frec=3),
]


def correr(programa):
    """Ejecuta `programa` (JS) con F = filtros.js, V y CLIENTES ya cargados; devuelve lo que imprime como JSON."""
    codigo = (f"const F = require({json.dumps(str(JS))}); const V = {json.dumps(V)}; const C = {json.dumps(CLIENTES)};"
              f"const pasan = (f) => C.filter((c) => F.clientePasa(f, c, V[c[2]])).map((c) => c[7]);"
              f"{programa}")
    out = subprocess.run(["node", "-e", codigo], capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_sin_filtros_pasan_todos():
    assert correr("const f = F.crear(); console.log(JSON.stringify([pasan(f), F.hayActivos(f), F.cantidadActivos(f)]))") \
        == [["a", "b", "c", "d"], False, 0]


def test_filtro_por_tipo_de_vendedor_y_supervisor():
    r = correr("""const f = F.crear(); f.tipoVend.add("HORECA"); f.tipoVend.add("MINORISTA PLAZA");
                  const a = pasan(f); f.supervisor.add("BRUCE GABRIEL"); const b = pasan(f);
                  const g = F.crear(); g.supervisor.add("MOLINA NESTOR");
                  console.log(JSON.stringify([a, b, pasan(g), F.vendedorPasa(g, V["1"]), F.vendedorPasa(g, V["2"])]))""")
    assert r == [["a", "b", "d"], ["a", "b", "d"], ["c"], False, True]


def test_filtros_de_cliente_se_combinan_con_y():
    r = correr("""const f = F.crear(); f.tipoCliente.add("KIOSCOS"); f.tipoCliente.add("BAR PUBLICO");
                  const a = pasan(f); f.ciudad.add("ROSARIO"); const b = pasan(f);
                  const g = F.crear(); g.plazaCampa.add("CAMPAÑA");
                  console.log(JSON.stringify([a, b, pasan(g)]))""")
    assert r == [["b", "d"], ["b", "d"], ["c"]]


def test_frecuencia_agrupa_cinco_o_mas():
    r = correr("""const f = F.crear(); f.frec.add("5+");
                  const g = F.crear(); g.frec.add("0"); g.frec.add("3");
                  console.log(JSON.stringify([pasan(f), pasan(g), F.frecDe(5), F.frecDe(12), F.frecDe(null), F.frecDe(2)]))""")
    assert r == [["c"], ["b", "d"], "5+", "5+", "0", "2"]


def test_kilos_minimos_incluye_el_borde():
    r = correr("""const f = F.crear(); f.kilosMin = 100; const a = pasan(f);
                  f.kilosMin = 0; const b = pasan(f); f.kilosMin = 901;
                  console.log(JSON.stringify([a, b, pasan(f), F.hayActivos(f)]))""")
    assert r == [["a", "c", "d"], ["a", "b", "c", "d"], [], True]


def test_limpiar_todo_o_solo_algunas_dimensiones():
    r = correr("""const f = F.crear(); f.ciudad.add("FUNES"); f.supervisor.add("X"); f.kilosMin = 5; f.tipoCliente.add("KIOSCOS");
                  F.limpiar(f, ["supervisor", "ciudad"]);
                  const a = [f.ciudad.size, f.supervisor.size, f.tipoCliente.size, f.kilosMin];
                  F.limpiar(f); console.log(JSON.stringify([a, F.hayActivos(f)]))""")
    assert r == [[0, 0, 1, 5], False]


def test_opciones_cuentan_y_ordenan():
    r = correr("""console.log(JSON.stringify(["tipoVend", "supervisor", "ciudad", "frec", "plazaCampa", "tipoCliente"].map((d) => F.opciones(d, C, V))))""")
    assert r[0] == [dict(valor="MINORISTA PLAZA", n=2), dict(valor="MINORISTA CAMPA", n=1), dict(valor="HORECA", n=1)]
    assert r[1] == [dict(valor="BRUCE GABRIEL", n=3), dict(valor="MOLINA NESTOR", n=1)]
    assert r[2][0] == dict(valor="ROSARIO", n=3)
    assert [o["valor"] for o in r[3]] == ["0", "2", "3", "5+"]          # numéricos, no alfabéticos
    assert {o["valor"] for o in r[4]} == {"PLAZA", "CAMPAÑA"}
    assert r[5][0] == dict(valor="TRADICIONAL", n=2)


def test_opciones_no_ofrece_valores_vacios():
    r = correr("""const sin = [[0, 0, "1", "Z", "", "N", "", "x", "", 0, 0, ""]];
                  console.log(JSON.stringify([F.opciones("ciudad", sin, V), F.opciones("tipoCliente", sin, V), F.opciones("plazaCampa", sin, V)]))""")
    assert r == [[], [], []]


def test_frase_describe_los_filtros():
    r = correr("""const f = F.crear(); f.tipoVend.add("MINORISTA CAMPA"); f.tipoVend.add("HORECA"); f.supervisor.add("BRUCE GABRIEL");
                  f.frec.add("3"); f.frec.add("2"); f.kilosMin = 100;
                  console.log(JSON.stringify([F.frase(f, 8, 40), F.frase(F.crear(), 4, 4)]))""")
    assert r[0] == dict(visibles="8", total="40", partes=["vendedores Campaña, HORECA", "supervisión BRUCE GABRIEL",
                                                         "frecuencia 2, 3", "desde 100 kg/12m"])
    assert r[1]["partes"] == []


def test_frase_resume_listas_largas_y_usa_la_etiqueta():
    r = correr("""const f = F.crear(); for (const c of ["A", "B", "C", "D", "E"]) f.ciudad.add(c);
                  console.log(JSON.stringify(F.frase(f, 1, 2, (x) => "n" + x, (v) => v.toLowerCase()).partes))""")
    assert r == ["en a, b, c y 2 más"]
