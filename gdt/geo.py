import numpy as np

RADIO_TIERRA_M = 6371000.0

def haversine_m(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
    a = np.clip(a, 0.0, 1.0)
    return 2 * RADIO_TIERRA_M * np.arcsin(np.sqrt(a))

def a_unitario(lat, lon):
    lat = np.radians(np.asarray(lat, dtype=float))
    lon = np.radians(np.asarray(lon, dtype=float))
    return np.column_stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)])

def cuerda_a_arco_m(cuerda):
    c = np.clip(np.asarray(cuerda, dtype=float) / 2.0, 0.0, 1.0)
    return 2 * RADIO_TIERRA_M * np.arcsin(c)

def arco_a_cuerda(metros):
    return 2 * np.sin(metros / (2 * RADIO_TIERRA_M))

class Proyector:
    """Proyección equirectangular local en metros alrededor de (lat0, lon0)."""
    def __init__(self, lat0, lon0):
        self.lat0 = lat0
        self.lon0 = lon0
        self.kx = np.radians(1.0) * RADIO_TIERRA_M * np.cos(np.radians(lat0))
        self.ky = np.radians(1.0) * RADIO_TIERRA_M

    def a_metros(self, lat, lon):
        return (np.asarray(lon) - self.lon0) * self.kx, (np.asarray(lat) - self.lat0) * self.ky

    def a_grados(self, x, y):
        return self.lat0 + np.asarray(y) / self.ky, self.lon0 + np.asarray(x) / self.kx
