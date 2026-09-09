import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

def test_config_tiene_claves():
    cfg = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
    assert set(cfg) == {"k_vecinos", "umbral_revisar_m", "suavizado_m", "eps_agrupamiento_m", "hex_m"}
    assert cfg["k_vecinos"] == 15 and cfg["umbral_revisar_m"] == 5000

def test_rubros_encabezado():
    primera = (RAIZ / "rubros.csv").read_text(encoding="utf-8-sig").splitlines()[0]
    assert primera == "rubro;es_horeca"
