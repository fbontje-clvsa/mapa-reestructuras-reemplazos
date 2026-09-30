# Reemplazos v2: regla por tipo, cambio manual y datos comerciales (diseño)

Fecha: 2026-09-30 · Estado: aprobado en conversación · Extiende `2026-09-30-reemplazos-vendedores-design.md`. Todo lo de ese spec sigue vigente salvo lo que este documento cambia explícitamente.

## Resumen de cambios

- **A. Regla por tipo de titular.** Un minorista (Plaza, Campaña o Especial) nunca es reemplazado por un HORECA. Un HORECA sigue la regla HORECA de la geolocalización.
- **B. Cambio manual.** Después de Calcular se puede cambiar el reemplazo de cualquier cliente desde un desplegable, antes de exportar.
- **C. Datos comerciales.** Se muestran los kilos de los últimos 12 meses y la frecuencia de visita por cliente y en totales por reemplazante, y se agregan al CSV.

Ya hecho en esta rama: el fondo del mapa pasó a Esri World Street Map, porque CARTO devuelve mosaicos "API KEY REQUIRED".

## A. Regla de reemplazo por tipo de titular

Reemplaza la sección "Candidatos" del spec original ("cualquier tipo").

Definiciones, dentro de la sucursal `S`, sin los ausentes `A`:
- **Pool minorista** `Pmin`: clientes cuyo `tipo` es MINORISTA PLAZA, MINORISTA CAMPA o ESPECIAL.
- **Pool HORECA** `Phor`: clientes cuyo `tipo` es HORECA.
- **Ciudad del cliente**: su campo `ciudad` de la base, ya normalizado en mayúsculas. Vacío significa "ciudad desconocida".

Para cada cliente `c` de un ausente:

1. **Titular Plaza, Campaña o Especial:**
   - El ranking es exactamente el de hoy (votación de los `k_vecinos` más cercanos más la extensión por cercanía), pero calculado **solo sobre `Pmin`**.
   - Los HORECA no votan ni son candidatos.
2. **Titular HORECA:**
   - **Parte HORECA del ranking.** Si la ciudad no está vacía y hay clientes de `Phor` en esa ciudad, votan **todos** esos clientes (no solo los k más cercanos, igual que el asignador). Cada uno suma `1/(dist + suavizado_m)` para su vendedor, y el orden es puntaje desc, distancia mínima asc, legajo asc. Si la ciudad está vacía o no tiene clientes en `Phor`, esta parte queda vacía.
   - **Parte minorista del ranking.** Es el ranking minorista del punto 1 calculado para `c` sobre `Pmin`.
   - **Ranking final:** la parte HORECA y a continuación la parte minorista.
3. **Tope y orden de reparto:** sin cambios.
   - Se elige el primero del ranking final con cupo.
   - Los clientes se procesan por la distancia al cliente más cercano de su primer candidato (asc) y luego por código.
   - La carga es común a todos los clientes: un vendedor que se llena con clientes de un titular queda lleno para los demás.
4. **`dist_reemplazo_m`:**
   - Reemplazo minorista: distancia al cliente más cercano de ese vendedor en `Pmin`.
   - Reemplazo HORECA: distancia al cliente más cercano de ese vendedor en `Phor`, de cualquier ciudad de la sucursal.
5. **Confianza:** sin cambios (`OK` si la distancia es menor o igual al umbral, `REVISAR` si es mayor, `SIN REEMPLAZO` si no hay candidato con cupo).
6. **`motivo`:** se arma uniendo con `"; "` estas partes, en este orden, incluyendo solo las que aplican:
   1. Titular HORECA con reemplazo minorista:
      - `"sin HORECA en <CIUDAD>"`, o `"sin HORECA en ciudad desconocida"` si la parte HORECA estaba vacía;
      - `"HORECA de <CIUDAD> sin cupo"` si había HORECA pero todos estaban llenos.
   2. Si se saltearon candidatos llenos: `"<nombres> completo|completos (tope N); <i+1>º candidato"` (igual que hoy, con todos los salteados).
   3. Motivo del elegido:
      - HORECA: `"HORECA atiende <CIUDAD> (<n> clientes)"`, donde `n` es la cantidad de clientes de ese vendedor en esa ciudad dentro de `Phor`;
      - minorista que votó: `"<v> de <k> clientes cercanos son de este vendedor"`;
      - minorista fuera de los k: `"sin candidato cercano con cupo; vendedor con cliente más cercano"`.
7. **Sin reemplazo:** si ningún candidato del ranking final tiene cupo:
   - con ranking no vacío: `"todos los candidatos llegaron al tope (N)"`;
   - con ranking vacío: `"sin otros vendedores compatibles en la sucursal"` (antes decía "sin otros vendedores en la sucursal").
8. **Rendimiento:** se mantiene el cálculo rápido actual (`prepararPool` / `rankingDe`), con un índice para `Pmin` y otro para `Phor`. La votación HORECA por ciudad es sobre subconjuntos chicos y puede hacerse por fuerza bruta.

## B. Cambio manual del reemplazo

1. **Candidatos compatibles.** Cada fila del resultado trae, además, `candidatos`, que no se exporta: una lista de `{legajo, vendedor, tipo, dist_m}` con los vendedores que la regla A permite para ese cliente.
   - Titular minorista: todos los vendedores de `Pmin`, por `dist_m` asc y legajo.
   - Titular HORECA: primero los HORECA con clientes en la ciudad del cliente (por `dist_m` sobre `Phor`) y después todos los de `Pmin` (por `dist_m`).
   - `dist_m` es la distancia al cliente más cercano de ese vendedor en su pool, redondeada a metro.
2. **Estado de cada fila.** Cada fila guarda lo que propuso el cálculo (`propuesto_legajo`, `propuesto_vendedor`, y su motivo y confianza originales) y un indicador `manual` (booleano).
3. **Aplicar un cambio.** Nueva función pura `aplicarCambioManual(resultado, cliente, legajo, cfg, tope)`:
   - Cambia la fila de ese cliente a `legajo`, que tiene que estar en `candidatos`; si no está, es error.
   - Actualiza reemplazo, tipo, `dist_reemplazo_m` (el `dist_m` del candidato) y confianza (según el umbral).
   - Motivo: `"cambio manual (propuesto: <propuesto_vendedor o 'sin reemplazo'>)"`.
   - Elegir de nuevo al propuesto restaura la fila original (motivo y confianza originales, `manual = false`).
   - `segundo_legajo` y `segundo_vendedor` no cambian.
   - Devuelve el resultado con `resumen` recalculado. No reasigna otros clientes.
4. **Resumen como función pura.** `resumir(filas, tope)`, la usan el cálculo y el cambio manual.
   - `cargas[i]`: `{legajo, vendedor, tipo, n, kilos, visitas, enTope, superaTope}`, con `enTope = n >= tope` y `superaTope = n > tope` (ambos `false` sin tope).
   - Además: `revisar`, `sinReemplazo`, `manuales` (cantidad de filas con `manual`) y `total: {n, kilos, visitas}` de todas las filas (la cartera cubierta de los ausentes).
   - `cargas` sigue ordenado por n desc y legajo.
5. **UI:**
   - Clic en un cliente reemplazado (incluidos los SIN REEMPLAZO) abre un popup con sus datos (ver C) y un `<select>` **Reemplazo** con los `candidatos`, cada uno como `"<vendedor> · <tipo corto> · <dist> m"`. El elegido es el reemplazo actual; en SIN REEMPLAZO se agrega arriba una opción vacía "— sin reemplazo —".
   - Elegir otro llama a `aplicarCambioManual`, repinta el mapa y el resumen, y mantiene el popup abierto sobre ese cliente.
   - Los marcadores de clientes reemplazados usan `bubblingMouseEvents: false`, así su clic no dispara el simulador de cliente nuevo.
   - Resumen:
     - la etiqueta de carga es `"(tope)"` si `enTope` y no `superaTope`, y `"(supera tope N)"` si `superaTope`;
     - se agrega `"Cambios manuales: N"` si N > 0.
   - Con cambios manuales vigentes (`manuales > 0`), cambiar sucursal, ausentes o tope pide confirmación: `"Hay N cambios manuales. Si seguís se descartan. ¿Continuar?"`. Si se cancela, el control vuelve a su valor anterior (la sucursal al valor previo, el casillero a su estado previo, el tope al texto previo) y el resultado queda intacto.
6. **CSV:** refleja el estado actual, con los cambios manuales incluidos.

## C. Datos comerciales

1. **`gdt/datos.py`:** `COLUMNAS_CLIENTES` suma `kilos_12m` y `frec_visita`.
   - `kilos_12m` es `VENTAS_KILOS_ULT12_MESES` numérico: se usa `pd.to_numeric(errors="coerce")`, los NaN pasan a 0.0 y los negativos se conservan.
   - `frec_visita` es `frec_visita` numérico entero: NaN pasa a 0.
   - Si falta la columna, el valor es 0.
2. **`gdt/mapa.py`:** cada cliente embebido suma al final `kilos_12m` (redondeado a 1 decimal) y `frec_visita` (entero), en las posiciones 9 y 10.
3. **Plantilla:** `todos` suma `kilos_12m: c[9] || 0` y `frec_visita: c[10] || 0`. Las filas de reemplazo traen `kilos_12m` y `frec_visita` del cliente.
4. **Tooltip (al pasar el mouse) y popup (al hacer clic)** de un cliente reemplazado:
   - nombre;
   - titular → reemplazo;
   - `"<kilos> kg/12m · frec. visita <n>"`, con los kilos con separador de miles `.` y sin decimales, como se lee en es-AR;
   - 2.º candidato;
   - distancia;
   - motivo.
5. **Resumen:** cada fila de reemplazante dice `"<vendedor> +<n> · +<kilos> kg · +<visitas> visitas <etiqueta tope>"`, y arriba va el total `"Cartera a cubrir: <n> clientes · <kilos> kg/12m · <visitas> visitas"`.
6. **CSV:** 18 columnas. `kilos_ult12m` y `frec_visita` se insertan después de `zona`:
   `cliente;nombre;calle;ciudad;zona;kilos_ult12m;frec_visita;legajo_titular;titular;tipo_titular;legajo_reemplazo;reemplazo;tipo_reemplazo;segundo_legajo;segundo_vendedor;dist_reemplazo_m;confianza;motivo`.
   - `kilos_ult12m` va con 1 decimal y **coma decimal**, sin separador de miles (`1234,5`), para que Excel en español lo lea como número.
   - `frec_visita` va como entero.
7. **Tope:** sigue siendo en cantidad de clientes.

## Tests

- **Regla A (Node vía pytest):**
  - un titular Plaza con un HORECA pegado y un Plaza a 2 km se asigna al Plaza;
  - un titular HORECA en ROSARIO, con otro HORECA en ROSARIO y un Plaza más cerca, se asigna al HORECA, con motivo `"HORECA atiende ROSARIO (n clientes)"`;
  - un titular HORECA en una ciudad sin otro HORECA se asigna al minorista, con motivo que empieza `"sin HORECA en <CIUDAD>"`;
  - un titular HORECA con ciudad vacía da `"sin HORECA en ciudad desconocida"`;
  - HORECA de la ciudad lleno por tope: pasa al minorista, con motivo que empieza `"HORECA de <CIUDAD> sin cupo"`;
  - `"sin otros vendedores compatibles en la sucursal"`;
  - `dist_reemplazo_m` de un HORECA toma su cliente más cercano aunque sea de otra ciudad.
- **B:**
  - lista de `candidatos` y su orden en ambos casos;
  - `aplicarCambioManual` cambia la fila, el motivo, la confianza y el resumen; volver al propuesto restaura; un legajo no compatible es error;
  - `resumir` calcula `superaTope`, `manuales` y `total`.
- **C:**
  - `cargar_clientes` trae `kilos_12m` y `frec_visita` (con NaN y negativo);
  - posiciones 9 y 10 en `armar_datos`;
  - CSV con 18 columnas y kilos con coma decimal;
  - `resumir` suma kilos y visitas.
- **Tests existentes que cambian:**
  - `test_admite_candidato_de_otro_tipo` pasa a exigir que un HORECA **no** reemplace a un Plaza;
  - los CSV de los tests pasan a 18 columnas;
  - el motivo "sin otros vendedores en la sucursal" pasa a la nueva frase;
  - el determinismo se mantiene.
- **Humo con datos reales:** además de lo actual, ningún reemplazo de un titular minorista es HORECA, y los reemplazos de un titular HORECA son HORECA de su ciudad o minoristas.
- **Navegador automatizado.** Edge headless controlado por el protocolo DevTools desde Node, como script de verificación fuera del repo:
  - abrir el mapa generado con `--sin-grilla`;
  - marcar un ausente y Calcular;
  - verificar que haya filas en el resumen;
  - hacer un cambio manual vía el `<select>` del popup;
  - verificar el motivo y el CSV generado;
  - capturar la pantalla.

## Fuera de alcance

- Tope por kilos.
- Cambiar varios clientes a la vez.
- Guardar los cambios manuales entre sesiones.
- Unidad de la frecuencia de visita: se muestra el número tal cual, con el rótulo "frec. visita".
