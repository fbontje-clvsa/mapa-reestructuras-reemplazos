"""Plan de visitas de cada cliente (dias e intervalo), desde BigQuery con copia local de respaldo."""
from datetime import date, datetime
from pathlib import Path

import pandas as pd

TABLA = "raw_comercial_sf.planes"
COLUMNAS = ["cliente", "dias", "intervalo"]


def _vacio():
    return pd.DataFrame({"cliente": pd.Series(dtype=str), "dias": pd.Series(dtype=str),
                         "intervalo": pd.Series(dtype=int)})


def _sql(proyecto, hoy):
    # Las fechas se comparan como texto YYYY-MM-DD, valga la columna DATE o STRING.
    return (f"SELECT cgcloud__Account__r_AccountNumber AS cliente, cgcloud__Day__c AS dia, "
            f"CT_Interval__c AS intervalo, cgcloud__Valid_From__c AS desde, cgcloud__Valid_Thru__c AS hasta "
            f"FROM `{proyecto}.{TABLA}` "
            f"WHERE CAST(cgcloud__Valid_From__c AS STRING) <= '{hoy}' AND CAST(cgcloud__Valid_Thru__c AS STRING) >= '{hoy}'")


def agrupar_planes(filas, hoy):
    """Filas crudas (cliente, dia, intervalo, desde, hasta) -> una fila por cliente con dias e intervalo."""
    df = pd.DataFrame(list(filas), columns=["cliente", "dia", "intervalo", "desde", "hasta"])
    if df.empty:
        return _vacio()
    # Solo filas vigentes hoy (el texto YYYY-MM-DD ordena igual que la fecha).
    desde, hasta = df["desde"].astype(str).str[:10], df["hasta"].astype(str).str[:10]
    df = df[(desde <= hoy) & (hasta >= hoy)].copy()
    df["cliente"] = df["cliente"].astype(str).str.strip().str.zfill(10)
    df["dia"] = pd.to_numeric(df["dia"], errors="coerce")
    df["intervalo"] = pd.to_numeric(df["intervalo"], errors="coerce")
    df = df[df["dia"].between(1, 6) & (df["dia"] % 1 == 0) & df["cliente"].ne("").values]
    if df.empty:
        return _vacio()
    df["dia"] = df["dia"].astype(int)
    # Intervalo fuera de 1..12 = sin intervalo; de varias filas, el menor valido.
    df["intervalo"] = df["intervalo"].where(df["intervalo"].between(1, 12) & (df["intervalo"] % 1 == 0))
    g = df.groupby("cliente").agg(dias=("dia", lambda s: ";".join(str(d) for d in sorted(set(s)))),
                                  intervalo=("intervalo", "min")).reset_index()
    g["intervalo"] = g["intervalo"].fillna(0).astype(int)
    return g[COLUMNAS]


def _leer_copia(cache):
    df = pd.read_csv(cache, dtype={"cliente": str, "dias": str}, encoding="utf-8").fillna({"dias": ""})
    df["cliente"] = df["cliente"].str.zfill(10)
    df["intervalo"] = pd.to_numeric(df["intervalo"], errors="coerce").fillna(0).astype(int)
    return df[COLUMNAS]


def cargar_planes(cache_path, proyecto="clvsa-dw-prd", hoy=None, cliente_bq=None):
    """Devuelve (DataFrame cliente/dias/intervalo, info). Nunca corta: si BigQuery falla usa la copia local."""
    hoy = hoy or date.today()
    hoy = hoy if isinstance(hoy, str) else hoy.isoformat()
    cache = Path(cache_path)
    try:
        if cliente_bq is None:
            from google.cloud import bigquery   # adentro: sin la libreria el mapa anda igual
            cliente_bq = bigquery.Client(project=proyecto)
        filas = [(r["cliente"], r["dia"], r["intervalo"], r["desde"], r["hasta"])
                 for r in cliente_bq.query(_sql(proyecto, hoy)).result()]
        df = agrupar_planes(filas, hoy)
        df.to_csv(cache, index=False, encoding="utf-8")
        return df, {"fuente": "bigquery", "fecha": hoy}
    except Exception as e:
        print(f"Aviso: no se pudo leer el plan de visitas de BigQuery ({type(e).__name__}: {e})")
        if cache.exists():
            fecha = datetime.fromtimestamp(cache.stat().st_mtime).date().isoformat()
            print(f"  Se usa la copia local {cache} del {fecha}.")
            return _leer_copia(cache), {"fuente": "copia", "fecha": fecha}
        print("  No hay copia local: el mapa se genera sin plan de visitas.")
        return _vacio(), {"fuente": "sin datos", "fecha": ""}
