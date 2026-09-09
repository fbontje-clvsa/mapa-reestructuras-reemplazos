# Mapa y asignador de zonas de vendedores (GDT)

Fecha: 2026-09-08
Estado: aprobado por el usuario en brainstorming

## Objetivo

Dar una herramienta local que (a) muestre en un mapa la zona aproximada de cada
vendedor a partir de sus clientes actuales geolocalizados y (b) asigne un vendedor
concreto (legajo) a cada negocio nuevo que llega del scraping, respetando la
prioridad HORECA para bares.

## Entradas

- `base_clientes.csv` (UTF-8, 42.919 clientes activos). Columnas usadas:
  `cliente`, `nombre`, `tipo_cliente`, `latitud`, `longitud`, `zona_ventas`,
  `sucursal`, `ciudad`, `VENTAS_ULT12_MESES`. Aviso: `legajo_vendedor` trae el
  nombre y `vendedor` trae el legajo (están cruzadas); no se usan, el legajo
  se toma de la tabla de zonas.
- `zonas_vendedores.csv` (UTF-8, 444 zonas, 208 vendedores). Columnas:
  `ZONA`, `NOMBRE_ZONA`, `LEGAJO_VENDEDOR`, `NOMBRE_VENDEDOR`, `TIPO_VENDEDOR`,
  `SUCURSAL`. Join: `base_clientes.zona_ventas == zonas.NOMBRE_ZONA` (100%).
- `config.json`: `k_vecinos` (15),
  `umbral_revisar_m` (5000), `suavizado_m` (50), `eps_agrupamiento_m` (3000),
  `hex_m` (700).
- `rubros.csv`: `rubro;es_horeca` (SI/NO). Precargado con categorías típicas
  de Google Maps; el usuario lo completa. Rubro no listado = NO, marcado
  "rubro desconocido".
- Archivo de nuevos negocios (CSV o Excel) con al menos `lat`, `lon`, `rubro`.
  Otras columnas se conservan en la salida.

## Limpieza

- Coordenadas válidas: lat en [-56, -21], lon en [-74, -53]. Descarta coordenadas vacías
  (5.021), en 0,0 (1.595), no numéricas (36) y fuera de rango (35): 6.687 en total.
  Reporta descartes por sucursal.
- Tipos de vendedor asignables: `MINORISTA PLAZA`, `MINORISTA CAMPA`,
  `ESPECIAL`. `HORECA` solo interviene en la regla de bares. `DIRECTO`,
  `EJEC DE CUENTAS` y vacío se excluyen de todo.

## Regla de asignación (fuente de verdad: `gdt/asignador.py`)

Para un punto P con (lat, lon, rubro):

1. `es_horeca = rubros[rubro]`. Si no está, `False` + motivo "rubro desconocido".
2. Ciudad del punto = la más frecuente entre los `k_vecinos` clientes actuales más
   cercanos (asignables + HORECA; desempate: la del más cercano). Si `es_horeca` y
   algún vendedor HORECA tiene clientes en esa ciudad (campo `ciudad` de la base,
   normalizado en mayúsculas), gana el HORECA con mayor suma de pesos
   `1/(d + suavizado_m)` entre sus clientes de esa ciudad. Motivo: "HORECA atiende
   {ciudad} ({n} clientes)". Fin. Si no hay HORECA en la ciudad, nota "sin HORECA en
   {ciudad}" y sigue al paso 3. (Cambio del 2026-09-08: antes era un radio de 1.500 m.)
3. Tomar los `k_vecinos` clientes actuales más cercanos entre vendedores
   asignables. Puntaje por vendedor = suma de `1/(d + suavizado_m)`. Gana el
   mayor. ZONA asignada = zona más frecuente entre los vecinos del ganador
   (desempate: la del vecino más cercano). Motivo: "{n} de {k} vecinos".
4. Confianza: `REVISAR` si el vecino más cercano usado está a más de
   `umbral_revisar_m`; si no, `OK`. Se informa `pct_ganador` (puntaje ganador /
   total) y `segundo` (legajo y nombre del segundo candidato).

Distancias: haversine en metros. Búsqueda con `scipy.spatial.cKDTree` sobre
coordenadas proyectadas localmente (o haversine directo; 36k puntos es chico).

Salida por punto: `legajo`, `vendedor`, `tipo_vendedor`, `zona`, `sucursal`,
`dist_vecino_m`, `pct_ganador`, `segundo_legajo`, `segundo_vendedor`,
`confianza`, `motivo`.

## Componentes

```
gdt/datos.py       cargar_clientes(), cargar_zonas(), cargar_config(), cargar_rubros()
                   -> DataFrame limpio con lat, lon, legajo, vendedor, tipo, zona, sucursal
gdt/asignador.py   class Asignador(clientes, config, rubros).asignar(lat, lon, rubro) -> dict
                   asignar_lote(df) -> DataFrame
gdt/zonas.py       poligonos_por_vendedor(clientes) -> GeoJSON (agrupa por cercanía con
                   eps_agrupamiento_m, concave hull por grupo; grupos < 3 puntos -> buffer)
                   grilla_dominio(clientes, asignador) -> GeoJSON de hexágonos con ganador
gdt/mapa.py        generar(clientes, poligonos, grilla, config) -> mapa.html
static/asignador.js misma regla en JS (haversine + fuerza bruta) para el clic en el mapa
asignar.py         CLI: python asignar.py entrada.csv [salida.csv]
generar_mapa.py    CLI: python generar_mapa.py
```

## Mapa (`mapa.html`)

- Leaflet desde CDN + mosaicos OSM. Datos embebidos como JSON en el HTML.
- Selector de sucursal (carga solo esa sucursal para rendimiento).
- Capas: Clientes (puntos por vendedor, color estable por legajo), Zonas Plaza,
  Zonas Campaña, Zonas Especial, Zonas HORECA (polígonos translúcidos), Grilla
  de dominio (hexágonos por ganador, calculada en Python).
- Leyenda de vendedores de la sucursal con checkbox individual.
- Clic en el mapa: popup con vendedor asignado, zona, pct, segundo candidato y
  lista de clientes cercanos que definen la asignación y ciudad inferida. Tilde "es HORECA".
- Colores: paleta categórica estable; polígonos con el mismo color que los puntos.

## Pruebas (pytest)

- `test_datos.py`: descarta 0,0 y sin decimal, join zonas 100%, tipos filtrados.
- `test_asignador.py` con datos sintéticos: bar cerca de HORECA -> HORECA;
  bar lejos de HORECA -> minorista; rubro desconocido; punto aislado -> REVISAR;
  zona más frecuente; excluye DIRECTO/EJEC.
- `test_zonas.py`: polígono por grupo, grupos separados no se unen.
- `test_paridad_js.py`: 200 puntos reales, Python vs `node static/asignador.js`
  -> mismo legajo.
- `test_mapa.py`: HTML generado contiene capas y datos.

## Fuera de alcance

Geocodificar direcciones, editar polígonos a mano, reglas por tipo de negocio
entre plaza/campaña/especial, publicación web.
