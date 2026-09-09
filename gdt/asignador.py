import math
from collections import Counter, defaultdict

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from gdt.datos import (LAT_MAX, LAT_MIN, LON_MAX, LON_MIN, TIPOS_ASIGNABLES, TIPO_HORECA,
                       normalizar_rubro)
from gdt.geo import a_unitario, haversine_m

COLUMNAS_SALIDA = ["legajo", "vendedor", "tipo_vendedor", "zona", "sucursal", "ciudad", "dist_vecino_m",
                   "pct_ganador", "segundo_legajo", "segundo_vendedor", "confianza", "motivo"]


def _vacio(motivo, ciudad=""):
    return dict(legajo="", vendedor="", tipo_vendedor="", zona="", sucursal="", ciudad=ciudad, dist_vecino_m=None,
                pct_ganador=None, segundo_legajo="", segundo_vendedor="", confianza="SIN DATOS",
                motivo=motivo, vecinos=[])


class _Indice:
    """KD-tree sobre vectores unitarios de un subconjunto de clientes."""

    def __init__(self, df):
        self.df = df.reset_index(drop=True)
        self.n = len(self.df)
        self.tree = cKDTree(a_unitario(self.df.lat.values, self.df.lon.values)) if self.n else None

    def vecinos_k(self, lat, lon, k):
        if not self.n:
            return np.array([], dtype=int)
        k = min(k, self.n)
        _, idx = self.tree.query(a_unitario([lat], [lon])[0], k=k)
        return np.atleast_1d(idx)


class Asignador:
    def __init__(self, clientes, config, rubros):
        self.cfg = dict(config)
        self.rubros = {normalizar_rubro(k): bool(v) for k, v in rubros.items()}
        if "ciudad" not in clientes.columns:
            clientes = clientes.assign(ciudad="")
        clientes = clientes.assign(ciudad=clientes.ciudad.fillna("").astype(str).str.strip().str.upper())
        # Solo participan asignables + HORECA (mismo universo que recibe el mapa en JS).
        base = clientes[clientes.tipo.isin(TIPOS_ASIGNABLES | {TIPO_HORECA})]
        self.todos = _Indice(base)                                  # para inferir la ciudad del punto
        self.min = _Indice(base[base.tipo.isin(TIPOS_ASIGNABLES)])
        self.hor = _Indice(base[base.tipo == TIPO_HORECA])
        self.ciudades_horeca = set(self.hor.df.ciudad) - {""} if self.hor.n else set()

    def es_horeca(self, rubro):
        clave = normalizar_rubro(rubro)
        if clave in self.rubros:
            return self.rubros[clave], True
        return False, False

    def _ciudad(self, lat, lon):
        """Ciudad del punto: la más frecuente entre los k clientes actuales más cercanos
        (desempate: la del más cercano). "" si no hay clientes o la ciudad viene vacía."""
        idx = self.todos.vecinos_k(lat, lon, self.cfg["k_vecinos"])
        if not len(idx):
            return ""
        sub = self.todos.df.iloc[idx]
        dist = haversine_m(lat, lon, sub.lat.values, sub.lon.values)
        orden = np.lexsort((sub.zona.values, sub.legajo.values, dist))
        ciudades = list(sub.ciudad.values[orden])
        cuenta = Counter(ciudades)
        return max(cuenta, key=lambda c: (cuenta[c], -ciudades.index(c)))

    def _votar(self, indice, idx, lat, lon):
        """Devuelve (ranking, vecinos, sub, dist). ranking: lista de (legajo, puntaje) ordenada
        por (puntaje desc, dist_min asc, legajo asc)."""
        sub = indice.df.iloc[idx]
        dist = haversine_m(lat, lon, sub.lat.values, sub.lon.values)
        # Orden totalmente determinista: dist primero, luego legajo, luego zona
        # (desempata coordenadas coincidentes de forma reproducible, p. ej. para el port a JS).
        orden = np.lexsort((sub.zona.values, sub.legajo.values, dist))
        sub, dist = sub.iloc[orden], dist[orden]
        peso = 1.0 / (dist + self.cfg["suavizado_m"])
        puntaje, dmin = defaultdict(float), {}
        for leg, p, d in zip(sub.legajo.values, peso, dist):
            puntaje[leg] += p
            dmin.setdefault(leg, d)
        ranking = sorted(puntaje.items(), key=lambda kv: (-kv[1], dmin[kv[0]], kv[0]))
        vecinos = [dict(legajo=l, vendedor=v, zona=z, dist_m=round(float(d), 1))
                   for l, v, z, d in zip(sub.legajo.values, sub.vendedor.values, sub.zona.values, dist)]
        return ranking, vecinos, sub, dist

    def _resultado(self, ranking, vecinos, sub, dist, motivo, ciudad):
        legajo, total = ranking[0][0], sum(p for _, p in ranking)
        fila = sub[sub.legajo == legajo].iloc[0]
        zonas_gan = list(sub.loc[sub.legajo == legajo, "zona"])   # ya ordenadas por distancia
        cuenta = Counter(zonas_gan)
        zona = max(cuenta, key=lambda z: (cuenta[z], -zonas_gan.index(z)))
        segundo = ranking[1][0] if len(ranking) > 1 else ""
        seg_nombre = sub[sub.legajo == segundo].iloc[0].vendedor if segundo else ""
        dmin = float(dist.min())
        return dict(legajo=legajo, vendedor=fila.vendedor, tipo_vendedor=fila.tipo, zona=zona,
                    sucursal=fila.sucursal, ciudad=ciudad, dist_vecino_m=round(dmin, 1),
                    pct_ganador=round(ranking[0][1] / total, 3), segundo_legajo=segundo,
                    segundo_vendedor=seg_nombre,
                    confianza="REVISAR" if dmin > self.cfg["umbral_revisar_m"] else "OK",
                    motivo=motivo, vecinos=vecinos)

    def asignar(self, lat, lon, rubro=None, es_horeca=None):
        lat, lon = float(lat), float(lon)
        if math.isnan(lat) or math.isnan(lon):
            raise ValueError("coordenadas no numéricas")
        if not (LAT_MIN <= lat <= LAT_MAX and LON_MIN <= lon <= LON_MAX):
            # Tipico cuando vienen lat/lon invertidas o con el separador decimal mal leido.
            return _vacio("coordenadas fuera de Argentina")
        notas = []
        if es_horeca is None:
            es_horeca, conocido = self.es_horeca(rubro)
            if not conocido:
                notas.append("rubro desconocido")
        ciudad = self._ciudad(lat, lon)
        if es_horeca:
            # La ciudad manda: si algún vendedor HORECA tiene clientes en la ciudad del punto,
            # el bar es suyo (entre varios HORECA de la misma ciudad, gana el de más peso cercano).
            if ciudad and ciudad in self.ciudades_horeca:
                idx = np.flatnonzero(self.hor.df.ciudad.values == ciudad)
                ranking, vecinos, sub, dist = self._votar(self.hor, idx, lat, lon)
                n_ciudad = int((sub.legajo == ranking[0][0]).sum())
                motivo = "; ".join([f"HORECA atiende {ciudad} ({n_ciudad} clientes)"] + notas)
                return self._resultado(ranking, vecinos, sub, dist, motivo, ciudad)
            notas.append(f"sin HORECA en {ciudad or 'ciudad desconocida'}")
        idx = self.min.vecinos_k(lat, lon, self.cfg["k_vecinos"])
        if not len(idx):
            return _vacio("; ".join(["sin clientes de referencia"] + notas), ciudad)
        ranking, vecinos, sub, dist = self._votar(self.min, idx, lat, lon)
        n_gan = int((sub.legajo == ranking[0][0]).sum())
        motivo = "; ".join(notas + [f"{n_gan} de {len(idx)} clientes cercanos son de este vendedor"])
        return self._resultado(ranking, vecinos, sub, dist, motivo, ciudad)

    def asignar_lote(self, df, col_lat, col_lon, col_rubro):
        filas = []
        for lat, lon, rubro in zip(df[col_lat], df[col_lon], df[col_rubro]):
            try:
                r = self.asignar(lat, lon, rubro)
            except (TypeError, ValueError):
                r = _vacio("coordenadas inválidas")
            filas.append({k: r[k] for k in COLUMNAS_SALIDA})
        # Si el df de entrada ya trae una columna con el mismo nombre que una de salida
        # (p. ej. "legajo", "zona"), renombrarla para evitar etiquetas duplicadas tras el concat.
        entrada = df.reset_index(drop=True)
        colisiones = {c: f"{c}_entrada" for c in entrada.columns if c in COLUMNAS_SALIDA}
        if colisiones:
            entrada = entrada.rename(columns=colisiones)
        return pd.concat([entrada, pd.DataFrame(filas, columns=COLUMNAS_SALIDA)], axis=1)
