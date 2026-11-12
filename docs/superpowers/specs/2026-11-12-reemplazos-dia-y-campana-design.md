# Reemplazos: plan de visitas, dos criterios, ruta pareja por día y campaña por localidades (diseño)

Fecha: 2026-11-12 · Estado: aprobado en conversación · Origen: mail de Gerardo Del Greco "mapeo para reemplazos y reestructuras" (4/11/2026), puntos de Reemplazos. Extiende `2026-11-03-criterios-reparto-y-reestructura-design.md`; todo lo de ese spec sigue vigente salvo lo que este cambia. La Reestructura queda para otro spec.

## Resumen

1. **Plan de visitas desde BigQuery.** Día(s) de visita e intervalo por cliente. Corrige el peso "visitas", que hoy está invertido.
2. **Criterio 2 con margen.** El criterio 1 arma la lista de casi empatados (dentro de un margen %), y el criterio 2 elige entre ellos.
3. **Criterio "Ruta pareja por día".** Cada cliente conserva su día y su intervalo, y se lo lleva el reemplazante cuya ruta total (propia + recibida) de ese día es la más liviana.
4. **Reparto por localidad (campaña).** Una tabla de localidades del ausente donde a cada una se le asigna un vendedor o el Directo, con una sugerencia automática. Lo que no se asigna queda en Directo.

---

## 1. Plan de visitas (datos)

### Fuente

Tabla `clvsa-dw-prd.raw_comercial_sf.planes` (Salesforce). Columnas usadas:

| Columna | Uso |
|---|---|
| `cgcloud__Account__r_AccountNumber` | código de cliente (10 dígitos, con ceros; se normaliza con `zfill(10)`) |
| `cgcloud__Day__c` | día de visita: 1 lunes, 2 martes, 3 miércoles, 4 jueves, 5 viernes, 6 sábado. Otros valores (0, 7) se descartan. |
| `CT_Interval__c` | semanas entre visitas (1 semanal, 2 quincenal, 3 cada 3 semanas, 4 mensual). Valores fuera de 1..12 se tratan como sin intervalo. |
| `cgcloud__Valid_From__c`, `cgcloud__Valid_Thru__c` | solo filas vigentes: `Valid_From ≤ hoy ≤ Valid_Thru` (texto `YYYY-MM-DD`) |

Un cliente puede tener varias filas (varios días). Se juntan: `dias` = días distintos ordenados, `intervalo` = el menor intervalo válido de sus filas.

### Módulo nuevo `gdt/planes.py`

```
cargar_planes(cache_path, proyecto="clvsa-dw-prd", hoy=None, cliente_bq=None) -> (DataFrame, dict)
```

- Devuelve un DataFrame con `cliente` (str), `dias` (str con dígitos separados por `;`, por ejemplo `"1;4"`) e `intervalo` (int, 0 = sin intervalo), más un `info = {"fuente": "bigquery" | "copia" | "sin datos", "fecha": "YYYY-MM-DD" | ""}`.
- Consulta con `google.cloud.bigquery.Client(project=proyecto)`. Se puede inyectar `cliente_bq` para tests. El filtro de vigencia y la agrupación se hacen en SQL o en pandas, como quede más simple.
- **Éxito:** escribe `cache_path` (`planes_cache.csv`, UTF-8) e `info.fuente = "bigquery"`, con la fecha de hoy.
- **Falla** (cualquier excepción: sin red, credenciales vencidas, librería ausente): si existe la copia, la lee e `info = {"fuente": "copia", "fecha": <fecha de modificación de la copia>}`. Si no existe, devuelve un DataFrame vacío con `fuente = "sin datos"`. Imprime en consola un aviso en castellano con el motivo. Nunca corta la generación del mapa.
- `planes_cache.csv` va a `.gitignore`.

### Integración

- `generar_mapa.py` suma `--sin-planes` (no consulta BigQuery ni lee la copia, y queda en `sin datos`) y `--planes-cache` (por defecto `planes_cache.csv`). Imprime cuántos clientes del mapa tienen plan.
- `armar_datos` recibe el DataFrame de planes (opcional) y lo cruza por `cliente`:
  - Cada fila de cliente suma la **posición 12**, `dias` (lista de enteros, `[]` si no tiene), y la **posición 13**, `intervalo` (entero, 0 si no tiene). Van al final para no mover índices.
  - `datos.planes_info = info`.
  - `datos.directos = {sucursal: [{"legajo", "nombre"}]}`, armado desde `zonas_vendedores.csv` con las filas `TIPO_VENDEDOR == "DIRECTO"`, sin legajos repetidos y ordenado por legajo. Hoy los clientes del Directo no van al mapa y eso no cambia; solo se necesita saber quién es el Directo para asignarle localidades. `armar_datos` recibe las zonas, o el dict ya armado, como parámetro opcional.
- La plantilla convierte las posiciones 12 y 13 en `c.dias` y `c.intervalo` para los módulos JS. El panel de Reemplazos muestra una línea "Plan de visitas: BigQuery al 12/11/2026" / "copia del …" / "sin datos (no se puede usar Ruta pareja por día)".

### Visitas por semana y corrección del peso

`visitasSem(c)`:
- Si tiene plan (`dias.length > 0` e `intervalo ≥ 1`): `dias.length / intervalo`.
- Si no tiene plan y `frec_visita ≥ 1`: `1 / frec_visita`. `frec_visita` es en realidad el intervalo.
- Si no: 0.

`cargaDia(c)` es un arreglo de 6 posiciones (lunes a sábado), con `1 / intervalo` en cada día de su plan y 0 en el resto. Sin plan, todo 0.

La medida `visitas`, que usan `parejo_visitas`, `mismo_pct` y `nivelar`, y la cartera propia (`carteraPropia`, `resumir`) pasan a usar `visitasSem` en lugar de `frec_visita`. Las visitas se muestran con 1 decimal (`fmtMedida`). Un cliente sintético o agregado puede traer `visitas_sem` y `carga_dia` ya calculados, y en ese caso se usan esos valores (ver §4).

CSV de reemplazos: se mantiene `frec_visita` y se agregan al final `dias_visita` (por ejemplo `Lu-Ju`, vacío si no tiene plan) e `intervalo_sem` (entero, vacío si 0).

---

## 2. Criterio 2 con margen

### Opciones nuevas de `calcularReemplazos`

| Campo | Valores | Defecto |
|---|---|---|
| `criterio2` | `null`, `"cercania"`, `"parejo_clientes"`, `"parejo_kilos"`, `"parejo_visitas"`, `"ruta_dia"` | `null` |
| `margen_pct` | número entre 0 y 100 | `10` |

- Solo se usa si el criterio 1 no es `cercania`. Con criterio 1 `cercania` se ignora y no se valida. Si `criterio2 === criterio`, lanza `Error`. Un valor inválido lanza `Error` en castellano.
- **Elección**, dentro del grupo elegible que ya existe (HORECA de la ciudad, o minoristas dentro del radio):
  1. Se calcula `a1(l)`, el atraso del criterio 1, para cada candidato con cupo. `mejor` es el mínimo.
  2. **Casi empatados**: los `l` con `a1(l) ≤ mejor × (1 + margen_pct/100)`. Si `mejor` es `Infinity`, solo los que tienen `Infinity`. Si `mejor` es 0, solo los que tienen 0.
  3. Entre los casi empatados se ordena por el criterio 2. Con `cercania` se usa `dmin` ascendente. Con un `parejo_*` o `ruta_dia` se usa su propio atraso ascendente, calculado con su medida y su `recibido`, que se lleva por separado. Después desempatan `dmin` y el legajo. Fuera de ese conjunto, el orden sigue siendo el del criterio 1 (para `segundo_legajo`).
  4. Al asignar se actualiza el `recibido` de **los dos** criterios.
- **`motivo`:** después del texto del criterio 1 se agrega `"desempate por <criterio 2 en minúscula> entre N dentro del 10 %"`. Solo aparece si N ≥ 2.
- **Etiqueta**: `"<criterio 1> → <criterio 2> (margen 10 %)"`. Va en el resumen y en la columna `criterio` del CSV.
- El fallback, el tope, HORECA y el cambio manual no cambian.

### Interfaz

- Debajo de Criterio de reparto va **Criterio 2 (desempate)**, con las opciones "Ninguno", Cercanía, Parejo en clientes/kilos/visitas y Ruta pareja por día. No se ofrece la misma opción que el criterio 1, y el campo se oculta si el criterio 1 es Cercanía.
- Con un criterio 2 elegido aparece **Margen de empate (%)**, por defecto 10, entre 0 y 100.
- Cambiar estos campos invalida el cálculo, igual que los demás campos de criterio (se suman a `CAMPOS_CRITERIO`).
- La línea de ayuda explica la combinación en una frase.

---

## 3. Criterio "Ruta pareja por día" (`ruta_dia`)

- Es una clave nueva de `CRITERIOS`, con etiqueta `"Ruta pareja por día"`, y usa el radio igual que los demás criterios de reparto.
- **Carga diaria de un vendedor** `l`: `rutaDia(l)[d] = propioDia(l)[d] + recibidoDia(l)[d]`. `propioDia` es la suma de `cargaDia` de sus clientes en la sucursal (todo el pool, no solo los que están dentro del radio). `recibidoDia` es lo que recibió en este cálculo.
- **Atraso** para un cliente `c`:
  - Con plan (algún `cargaDia(c)[d] > 0`): `max` de `rutaDia(l)[d]` sobre los días `d` del cliente.
  - Sin plan: `Σ_d rutaDia(l)[d]`, es decir la ruta semanal total más liviana.
- **Orden de reparto:** por `visitasSem` descendente, después por la distancia al más cercano y por código, igual que hoy.
- **Al asignar:** `recibidoDia(l)[d] += cargaDia(c)[d]`.
- **`motivo`:**
  - Con plan: `"ruta pareja por día: Lu queda en 12,5 visitas/sem dentro de 5 km"`, usando el día del cliente con la carga resultante más alta.
  - Sin plan: `"ruta pareja por día (cliente sin plan): ruta semanal más liviana dentro de 5 km (48,0 visitas/sem)"`.
  - Para HORECA, `entre los HORECA de <CIUDAD>`, igual que hoy.
- Si `planes_info.fuente` es `"sin datos"`, la opción aparece deshabilitada en la interfaz, con la explicación en la ayuda.
- **Resumen:** cuando hay datos de plan, la tarjeta de cada reemplazante agrega una línea por día con la ruta propia + recibida (`Lu 10,5 · Ma 9,0 · Mi 11,0 · Ju 8,5 · Vi 10,0 · Sá 0,5`). Así se ve si queda un día pesado y otro flaco con cualquier criterio, no solo con `ruta_dia`. `resumir` devuelve `ruta_dia: [6 números]` por reemplazante. Sábado se muestra solo si es mayor que 0.

---

## 4. Reparto por localidad (campaña)

### Interfaz

- En la pestaña Reemplazos, arriba del botón de calcular, va un selector **Reparto: Por cliente | Por localidad**. "Por cliente" es lo de hoy. "Por localidad" funciona con cualquier ausente, aunque está pensado para campaña.
- Con "Por localidad", al calcular aparece una tabla con una fila por localidad del ausente (o los ausentes): **Localidad · Clientes · Kilos 12m · Visitas/sem · Sugerido · Asignar a**.
  - **Sugerido:** vendedor propuesto por el algoritmo (ver abajo), con su distancia.
  - **Asignar a:** un desplegable con **Directo: <nombre>** (opción por defecto) y los candidatos compatibles de esa localidad. Si la sucursal tiene más de un Directo (Buenos Aires), aparece uno por Directo.
  - El botón **Usar sugerencias** completa todas las filas con su sugerido. **Todo a Directo** las vuelve a Directo.
- El mapa pinta los clientes de cada localidad con el color del vendedor asignado, y los del Directo en gris. El resumen por reemplazante (incluida la ruta por día) se recalcula con cada cambio.
- **Descargar CSV:** las mismas columnas que reemplazos, una fila por cliente. Si va al Directo, `tipo_reemplazo = "DIRECTO"`, `confianza = "DIRECTO"` y `motivo = "localidad <X> sin asignar: queda en Directo"`. Si va a un vendedor, `motivo = "localidad <X> asignada a <vendedor>"`, más `" (sugerido)"` si coincide con la sugerencia, y la confianza se calcula por distancia como siempre.

### Lógica: módulo nuevo `static/campana.js`

Funciona en navegador (`GDT_CAMPANA`) y en Node, igual que `reemplazos.js`, y se inyecta con un placeholder nuevo `__CAMPANA_JS__` (otro parámetro de `renderizar`).

- `localidadesDe(clientes, sucursal, ausentes)`: agrupa los clientes de los ausentes por `ciudad` (sin espacios al inicio o al final y en mayúsculas; si está vacía, `"(sin localidad)"`). Devuelve `[{ciudad, clientes: [códigos], n, kilos, visitas_sem, carga_dia[6], lat, lon}]`, donde lat y lon son el centroide simple. Se ordena por kilos descendente y después por ciudad.
- `sugerirLocalidades(clientes, opciones, cfg)`: arma un cliente sintético por localidad (centroide, `kilos_12m` = suma, `visitas_sem` y `carga_dia` agregados, `n_clientes`, `tipo` del titular, `ciudad`) y llama a `calcularReemplazos` con esos sintéticos en lugar de los clientes del ausente y con las mismas opciones de criterio. Así todos los criterios, el radio, el tope, HORECA y el criterio 2 quedan iguales. Para que funcione, `calcularReemplazos` necesita:
  - Aceptar `opciones.casos`: si viene, los clientes a repartir son esos y no los del ausente que están en `clientes`. El pool sigue saliendo de `clientes`.
  - Que el tope cuente `n_clientes || 1` por asignación.
  - Que `pesoDe` y `cargaDia` usen `visitas_sem` y `carga_dia` si vienen en el cliente.

  Devuelve, por localidad, `sugerido` (legajo o `""`), `candidatos` y `dist_m`.
- `aplicarLocalidades(clientes, localidades, asignacion, directos, cfg)`: `asignacion` es `{ciudad: legajo | "DIRECTO:<legajo>"}` (lo que falta se toma como el primer Directo). Devuelve filas por cliente en el mismo formato que `calcularReemplazos` (`legajo_reemplazo`, `reemplazo`, `tipo_reemplazo`, `dist_reemplazo_m` = distancia del cliente al cliente más cercano del vendedor elegido, `confianza`, `motivo`), y un `resumen` armado con `resumir`. El Directo aparece en el resumen como un reemplazante más, con su tipo.
- El CSV usa `filasCSV` de `reemplazos.js`.

---

## Tests

**Python** (`tests/test_planes.py`, `tests/test_mapa.py`, sin red):
- `cargar_planes` con un cliente BigQuery falso:
  - Agrupa días, descarta 0 y 7, toma el menor intervalo, filtra por vigencia y escribe la copia.
  - Si la consulta falla, lee la copia (`fuente = "copia"`). Si falla sin copia, devuelve vacío con `"sin datos"`.
  - Los códigos conservan los ceros a la izquierda.
- `armar_datos`: las posiciones 12 y 13 con y sin plan, `planes_info` y `directos` (un solo legajo aunque haya varias zonas, y dos en una sucursal con dos Directos).
- `generar_mapa.py --sin-planes --sin-grilla` genera el mapa sin tocar BigQuery.

**Node vía pytest** (`tests/test_reemplazos_js.py`, `tests/test_campana_js.py`):
- `visitasSem`: plan `[1,4]` con intervalo 2 da 1,0. Sin plan con `frec_visita` 2 da 0,5. Sin nada da 0. "Parejo en visitas" ahora le da más peso al cliente semanal que al mensual.
- Criterio 2:
  - Con margen 0 el resultado es igual al del criterio 1 solo.
  - Con margen 100 y `cercania`, gana el más cercano entre los que van parejos.
  - El motivo trae el desempate.
  - Da error si `criterio2 === criterio`.
  - Con criterio 1 `cercania` se ignora.
- `ruta_dia`:
  - Dos reemplazantes con el mismo total semanal y distinta carga del lunes: el cliente del lunes va al del lunes más liviano.
  - Varios clientes del mismo día se alternan.
  - Un cliente sin plan va a la ruta semanal más liviana.
  - Respeta el radio y el tope.
  - `resumir` devuelve `ruta_dia`.
- Localidades:
  - Agrupa por ciudad normalizada.
  - La sugerencia mueve la localidad entera a un solo vendedor.
  - El tope cuenta clientes.
  - Lo no asignado va al Directo con `confianza = "DIRECTO"`.
  - El CSV trae una fila por cliente.
- Los tests existentes pasan sin tocarse, salvo los que dependen del peso viejo de visitas: esos se actualizan explicando el porqué en el commit.

**Manual:** generar `mapa.html` con BigQuery real, revisar Rosario (por ejemplo, el reemplazo de Gómez en plaza con Ruta pareja por día) y un caso de campaña por localidad.
