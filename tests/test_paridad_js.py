import json, shutil, subprocess
from pathlib import Path
import numpy as np
import pytest
from gdt.asignador import Asignador
from gdt.datos import cargar_clientes, cargar_config, cargar_rubros

RAIZ = Path(__file__).resolve().parents[1]
EXACTAS = ["legajo", "vendedor", "tipo_vendedor", "zona", "sucursal", "ciudad", "confianza", "motivo",
           "segundo_legajo", "segundo_vendedor"]

@pytest.mark.skipif(not shutil.which("node") or not (RAIZ / "base_clientes.csv").exists(),
                    reason="requiere node y los CSV reales")
def test_paridad_python_js(tmp_path):
    clientes, _ = cargar_clientes(RAIZ / "base_clientes.csv", RAIZ / "zonas_vendedores.csv")
    cfg = cargar_config(RAIZ / "config.json")
    asg = Asignador(clientes, cfg, cargar_rubros(RAIZ / "rubros.csv"))
    rng = np.random.default_rng(7)
    base = clientes.sample(200, random_state=7)
    consultas = [dict(lat=float(r.lat + rng.normal(0, 0.003)), lon=float(r.lon + rng.normal(0, 0.003)),
                      esHoreca=bool(i % 3 == 0)) for i, r in enumerate(base.itertuples())]
    # lat/lon invertidas: fuera del recuadro de Argentina, ejercita el chequeo de rango en ambos lados.
    consultas.append(dict(lat=-60.6395, lon=-32.9442, esHoreca=False))
    py = [asg.asignar(q["lat"], q["lon"], es_horeca=q["esHoreca"]) for q in consultas]

    datos = dict(clientes=clientes[["lat", "lon", "legajo", "vendedor", "tipo", "zona", "sucursal", "ciudad"]]
                 .to_dict(orient="records"), cfg=cfg)
    (tmp_path / "datos.json").write_text(json.dumps(datos), encoding="utf-8")
    (tmp_path / "consultas.json").write_text(json.dumps(consultas), encoding="utf-8")
    out = subprocess.run(["node", str(RAIZ / "static" / "asignador.js"), str(tmp_path / "datos.json"),
                          str(tmp_path / "consultas.json")], capture_output=True, text=True,
                          encoding="utf-8", check=True)
    js = json.loads(out.stdout)
    assert len(js) == len(consultas) == 201
    assert py[-1]["motivo"] == js[-1]["motivo"] == "coordenadas fuera de Argentina"
    assert py[-1]["confianza"] == js[-1]["confianza"] == "SIN DATOS"

    difs = [(p["legajo"], j["legajo"]) for p, j in zip(py, js) if p["legajo"] != j["legajo"]]
    assert difs == [], f"{len(difs)} diferencias: {difs[:5]}"
    # Todas las claves de la salida menos "vecinos" (la lista completa se compara vía dist_vecino_m).
    for i, (p, j) in enumerate(zip(py, js)):
        for k in EXACTAS:
            assert p[k] == j[k], f"consulta {i}, clave {k}: {p[k]!r} != {j[k]!r}"
        for k, tol in (("dist_vecino_m", 0.5), ("pct_ganador", 0.001)):
            if p[k] is None or j[k] is None:
                assert p[k] is None and j[k] is None, f"consulta {i}, clave {k}: {p[k]!r} != {j[k]!r}"
            else:
                assert abs(p[k] - j[k]) < tol, f"consulta {i}, clave {k}: {p[k]!r} != {j[k]!r}"
