# Criterios de reparto en Reemplazos y módulo de Reestructura de zonas (diseño)

Fecha: 2026-11-03 · Estado: aprobado en conversación · Extiende `2026-09-30-reemplazos-v2-design.md`. Todo lo de ese spec sigue vigente salvo lo que este documento cambia explícitamente.

## Resumen

- **A. Criterios de reparto.** Reemplazos deja de tener un solo criterio (cercanía). Se suman cinco criterios para que la carga de los reemplazantes quede pareja, con un radio máximo editable.
- **B. Reestructura de zonas.** Una pestaña nueva del panel para pasar clientes de un vendedor a otro de la misma sucursal (por clic, por área dibujada o por zona entera). Incluye un tablero de seguimiento, zonas redibujadas en vivo, CSV de ida y vuelta, y memoria en el navegador.

Todo sigue dentro de `mapa.html`. No cambia nada del lado de Python salvo `renderizar`, que inyecta un JS más. Las dos partes se implementan por separado: primero A y después B.

---

## A. Criterios de reparto en Reemplazos

### Opciones nuevas de `calcularReemplazos`

`opciones` suma tres campos, todos opcionales. Si faltan, el resultado es idéntico al de hoy.

| Campo | Valores | Defecto |
|---|---|---|
| `criterio` | `"cercania"`, `"parejo_clientes"`, `"parejo_kilos"`, `"parejo_visitas"`, `"mismo_pct"`, `"nivelar"` | `"cercania"` |
| `medida` | `"clientes"`, `"kilos"`, `"visitas"`. Solo se usa con `mismo_pct` y `nivelar`. | `"kilos"` |
| `radio_m` | entero ≥ 1. No se usa con `cercania`. | `cfg.umbral_revisar_m` |

Un valor inválido lanza `Error` con mensaje en castellano, igual que el tope.

**Medida de cada criterio.** `parejo_clientes` usa `clientes`, `parejo_kilos` usa `kilos` y `parejo_visitas` usa `visitas`. Los otros dos usan `medida`. El **peso** de un cliente es 1 si la medida es `clientes`, `kilos_12m` si es `kilos` y `frec_visita` si es `visitas` (faltante = 0).

### `cercania`

Sin cambios respecto de hoy.

### Los otros cinco criterios

1. **Candidatos compatibles.** Se mantiene la regla por tipo del spec v2:
   - **Titular minorista:** los vendedores de `Pmin`.
   - **Titular HORECA con HORECA en su ciudad:** primero se intenta con los HORECA de la ciudad. Si ninguno tiene cupo, se pasa a los de `Pmin`.
   - **Titular HORECA sin HORECA en su ciudad:** los de `Pmin`.
2. **Radio.** Entre los minoristas compiten solo los que tienen un cliente a `radio_m` o menos (su `dmin`). A los HORECA de la ciudad no se les aplica el radio, porque la regla HORECA es por ciudad.
3. **Orden de reparto.** Los clientes del ausente se procesan por peso descendente. Desempatan la distancia al cliente más cercano de su candidato más cercano (ascendente) y después el código de cliente.
4. **Elección.** Se elige el candidato elegible con cupo de menor **atraso**:
   - `parejo_*`: `recibido(l)`, es decir, la suma de pesos que ya recibió `l` en este cálculo.
   - `mismo_pct`: `(recibido(l) + peso) / propio(l)`, donde `propio` es su cartera de hoy en la sucursal, en la misma medida. Si `propio(l) = 0`, el atraso es `Infinity`, así que ese vendedor solo recibe si no hay otro.
   - `nivelar`: `propio(l) + recibido(l)`.

   Si hay empate en el atraso, gana el de menor `dmin` y después el de menor legajo. `segundo_legajo` es el siguiente candidato en ese mismo orden.
5. **Fallback.** Si ningún candidato elegible tiene cupo dentro del radio, el cliente va al compatible con cupo de menor `dmin`, con confianza `REVISAR`. Si no hay ninguno con cupo, queda `SIN REEMPLAZO`, con los mismos motivos que hoy.
6. **Confianza.** Fuera del fallback se calcula como hoy: `OK` si `dist_reemplazo_m ≤ umbral_revisar_m`, `REVISAR` si es mayor.
7. **Tope.** Se respeta igual que hoy: un vendedor que llegó al tope no es elegible.
8. **`motivo`.** Partes unidas con `"; "`, en este orden:
   1. La nota HORECA de v2, si aplica (`sin HORECA en …` / `HORECA de … sin cupo`).
   2. El criterio y por qué ganó este vendedor:
      - `parejo_*`: `"parejo en kilos: el que menos había recibido dentro de 5 km (1.234,5 kg)"`.
      - `mismo_pct`: `"mismo % de aumento en kilos: queda +12,3 %"`.
      - `nivelar`: `"nivelar en kilos: cartera más chica dentro de 5 km (8.000 kg)"`.

      Para un ganador HORECA de la ciudad, el texto dice `"entre los HORECA de <CIUDAD>"` en lugar de `"dentro de N km"`. Las cifras van con formato es-AR: kilos con un decimal, visitas y clientes enteros.
   3. Fallback: `"nadie con cupo dentro de 5 km; vendedor con cliente más cercano"`.
9. **Cambio manual, Excluir y recalcular, resumen.** Sin cambios. El cambio manual sigue ofreciendo todos los compatibles, sin aplicar el radio.
10. **CSV.** Se agrega al final la columna `criterio`, con el texto legible: `Cercanía`, `Parejo en clientes`, `Parejo en kilos`, `Parejo en visitas`, `Mismo % de aumento (kilos)` o `Nivelar carteras (kilos)`.

### Interfaz (pestaña Reemplazos)

- Debajo del tope va el desplegable **Criterio de reparto**. Con `mismo_pct` o `nivelar` aparece **Medido en** (Clientes / Kilos / Visitas). Con cualquier criterio que no sea Cercanía aparece **Radio máximo (km)**, con defecto 5 y mínimo 0,1.
- Abajo, una línea de ayuda que explica en una frase el criterio elegido.
- Cambiar el criterio, la medida o el radio invalida el cálculo, igual que el tope (con la misma confirmación si hay cambios manuales).
- La cabecera del resumen indica el criterio usado.

### Tests (Node, en `tests/test_reemplazos_js.py`)

- **Sin `criterio`:** el resultado es idéntico al actual. Se cubre con los tests existentes sin tocarlos.
- **`parejo_clientes`:** con 3 reemplazantes cerca y 9 clientes, quedan 3/3/3.
- **`parejo_kilos`:** un cliente grande y varios chicos. El grande va a uno y los chicos compensan al resto, con una diferencia máxima entre recibidos menor que el peso máximo.
- **`mismo_pct`:** un vendedor con el doble de cartera recibe aproximadamente el doble.
- **`nivelar`:** el de cartera más chica recibe primero.
- **Radio:** un vendedor fuera del radio no recibe nada aunque tenga atraso menor. Si nadie está dentro del radio, el fallback marca `REVISAR` con su motivo.
- **Tope:** se respeta con criterio parejo.
- **HORECA:** un titular HORECA con dos HORECA en la ciudad se reparte parejo entre ellos, aun fuera del radio.
- **CSV:** trae la columna `criterio`.
- **Validación:** un criterio, medida o radio inválido lanza error.

---

## B. Reestructura de zonas

### Concepto

Un **escenario** por sucursal: un conjunto de movimientos `cliente → legajo_destino`, cada uno con `como` ∈ {`clic`, `area`, `zona`}. La base original (`DATOS`) nunca se modifica. El **titular vigente** de un cliente es el destino de su movimiento, o el original si no tiene movimiento. Mover un cliente a su titular original borra el movimiento.

El escenario se ve **solo con la pestaña Reestructura activa**. En las otras pestañas el mapa muestra la cartera original, y Reemplazos siempre calcula sobre la original. La integración con Reemplazos queda fuera de alcance.

### Módulo puro `static/reestructura.js`

Funciona en el navegador (global `GDT_REESTRUCTURA`) y en Node, igual que `reemplazos.js`. Usa `haversineM` del asignador. Sus clientes son objetos con la misma forma que usa reemplazos (`cliente, nombre, calle, ciudad, zona, lat, lon, legajo, vendedor, tipo, kilos_12m, frec_visita`).

- `nuevoEscenario(sucursal)` → `{ sucursal, movimientos: Map<cliente, {destino, como}> }`.
- `mover(esc, clientesSuc, codigos, destino, como)`: aplica el movimiento a cada código. Si `destino` es el titular original, borra el movimiento. Ignora códigos inexistentes. Devuelve la cantidad de clientes que cambiaron de titular vigente.
- `quitar(esc, cliente)`: borra un movimiento.
- `titularVigente(esc, c)` → legajo.
- `indicadores(clientesSuc, vendedores, esc, cfg)` → para cada legajo de la sucursal, `{ antes, despues }`, cada uno con:
  - `n`, `kilos` (redondeo a 1 decimal) y `visitas`;
  - `desvio`: `{ n, kilos, visitas }` en %, respecto del promedio de los vendedores **del mismo tipo** de la sucursal que tienen al menos un cliente en ese estado (`null` si el promedio es 0);
  - `dispersion_km`: distancia promedio de sus clientes al centroide (media de lat y de lon), con 1 decimal (`null` sin clientes);
  - `grupos`: componentes conexas de sus clientes con enlaces a `eps_agrupamiento_m` o menos.

  Agrega también `afectados` (legajos cuyo `n` cambió o que tienen movimientos de entrada o de salida) y `totales` del escenario: `{ movidos, kilos, visitas, vendedores }`.
- `contornos(puntos, eps_m, margen_m = 120)` → lista de anillos `[[lat, lon], …]`:
  1. Agrupa por componentes conexas a `eps_m`, igual que `agrupar_por_cercania` en Python, usando celdas de `eps_m` y union-find.
  2. Para cada grupo, proyecta a metros localmente y le agrega a cada punto 8 puntos alrededor, a `margen_m`.
  3. Calcula la envolvente convexa (monotone chain) y vuelve a grados.

  Un grupo de 1 o 2 puntos sale redondeado por esos puntos extra, sin caso especial.
- `puntoEnPoligono(lat, lon, anillo)` → booleano (ray casting).
- `escenarioCSV(esc, clientesSuc, vendedores)` → texto CSV con `;`, BOM, CRLF. Los códigos van como `="…"`, igual que en reemplazos. Columnas: `cliente, nombre, calle, ciudad, zona, kilos_ult12m, frec_visita, legajo_origen, vendedor_origen, legajo_destino, vendedor_destino, como`. Las filas se ordenan por vendedor de origen, zona y nombre. Reutiliza los helpers de celdas de `reemplazos.js`, que se exportan.
- `leerEscenarioCSV(texto, clientesSuc, vendedores, sucursal)` → `{ movimientos: [[cliente, destino, como]], avisos: [texto] }`:
  - Acepta BOM, `;` y comillas, `="…"`, y códigos con o sin ceros (se comparan con los ceros recompuestos según la base).
  - Saltea con aviso: un cliente que no está en la sucursal, un `legajo_origen` distinto del titular original actual ("cambió de titular en la base"), o un destino que no es vendedor de la sucursal.
- `nombreArchivo(sucursal, fecha)` → `reestructura_<suc>_<aaaa-mm-dd>.csv`.

### Interfaz (pestaña Reestructura)

**Panel, de arriba hacia abajo:**

1. Ayuda en una línea.
2. **Botones:**
   - **Dibujar área**;
   - **Zona entera** (despliega un buscador de zonas de la sucursal con titular y cantidad de clientes, más un desplegable **Pasar a** y el botón **Mover**);
   - **Descargar CSV**;
   - **Cargar CSV** (un `input type=file` oculto);
   - **Descartar escenario** (pide confirmación).
3. **Totales:** `N clientes movidos · X kg · Y visitas · Z vendedores afectados`.
4. **Tarjetas de seguimiento,** una por vendedor afectado, ordenadas por variación absoluta de kilos (descendente). Cada una muestra:
   - color, nombre y tipo;
   - **clientes, kilos y visitas** como `antes → después (±dif, ±%)`;
   - **desvío vs promedio de su tipo** en kilos, antes → después, con una flecha verde si se acerca a 0 y ámbar si se aleja;
   - **dispersión** en km, antes → después;
   - la alerta `"cartera partida en N grupos"` si `grupos` después es mayor que antes.

   Tocar una tarjeta resalta los clientes de ese vendedor.
5. **Movimientos:** una lista colapsable (cliente, origen → destino, cómo) con una cruz en cada uno para quitarlo.

**Mapa, con la pestaña activa y un escenario no vacío:**

- Cada cliente se pinta con el color de su titular vigente. Los movidos llevan borde punteado.
- Las zonas de los vendedores afectados se reemplazan por `contornos()` de su cartera vigente, con contorno punteado. Las demás zonas se dibujan como siempre.
- La grilla de dominio no se dibuja, y una nota en el panel lo explica ("la grilla no se recalcula con la reestructura").
- Los filtros siguen funcionando, evaluados sobre el titular vigente.

**Clic en un cliente (pestaña activa):** abre un popup con los datos del cliente y un desplegable **Pasar a**. El desplegable lista a todos los vendedores de la sucursal (asignables y HORECA), ordenados por distancia al cliente más cercano de su cartera vigente. Un ⚠ marca dos casos, con la explicación en el `title` de la opción:
- el tipo es distinto ("minorista ↔ HORECA");
- la distancia supera `umbral_revisar_m`.

Elegir aplica `mover(..., "clic")`. El clic sobre el mapa vacío no hace nada en esta pestaña (el simulador queda solo en Simular).

**Dibujar área:**

1. Cada clic agrega un vértice (línea punteada). El doble clic cierra, con 3 o más vértices. Esc o el botón Cancelar abortan. Mientras se dibuja, el mapa no abre popups.
2. Al cerrar, un bloque en el panel muestra `"N clientes adentro"` (solo los que pasan los filtros vigentes), casilleros por vendedor de origen con su cantidad (todos marcados), un desplegable **Pasar a** y los botones **Mover** / **Cancelar**.

**Memoria en el navegador:**

- Cada cambio guarda en `localStorage["gdt-reestructura:" + sucursal]` el objeto `{ generado: DATOS.generado, movimientos: [[cliente, destino, como]] }`. Un escenario vacío borra la clave.
- Al entrar a la pestaña (o al cambiar de sucursal estando en ella), si hay algo guardado:
  - con el mismo `generado`, se aplica en silencio;
  - con otro `generado`, se pregunta "Hay una reestructura guardada con datos del <fecha>. ¿Aplicarla a los datos actuales?". Se aplica con las mismas validaciones que el CSV y se muestran los avisos.
- Toda lectura y escritura va en `try/catch`. Si falla, la herramienta funciona igual sin memoria.

**Cambio de sucursal:** cada sucursal tiene su propio escenario. Cambiar de sucursal no borra el de la anterior, que queda guardado.

### Archivos

- `static/reestructura.js` (nuevo).
- `static/plantilla.html`: pestaña, panel, dibujo, popup, `__REESTRUCTURA_JS__`.
- `gdt/mapa.py` (`renderizar` recibe la ruta del JS nuevo) y `generar_mapa.py`.
- `static/reemplazos.js`: exporta los helpers de CSV.
- Tests:
  - `tests/test_reestructura_js.py` (nuevo, vía Node);
  - `tests/test_mapa.py` (que el JS se inyecte y que la pestaña exista).
- `README.md`: secciones "Criterios de reparto" y "Cómo reestructurar zonas"; actualizar el conteo de tests.

### Tests de `reestructura.js`

- **`mover`:** cambia el titular vigente. Volver al original borra el movimiento. Un código inexistente se ignora.
- **`indicadores`:** antes y después correctos en n, kilos y visitas. El desvío respecto del promedio del tipo está bien calculado (incluido el promedio 0 → `null`). La dispersión de un caso conocido es correcta. `grupos` pasa de 1 a 2 al mover un cliente lejano.
- **`contornos`:** dos nubes separadas por más de `eps` dan 2 anillos, y cada punto de entrada queda adentro de su anillo (`puntoEnPoligono`). Un solo punto da un anillo que lo contiene.
- **`puntoEnPoligono`:** casos adentro y afuera.
- **CSV:** ida y vuelta (`escenarioCSV` → `leerEscenarioCSV` reproduce los movimientos). Se conservan los ceros. Se cubren los avisos por cliente inexistente, por origen cambiado y por destino inválido.

## Fuera de alcance

- Que Reemplazos calcule sobre el escenario de reestructura.
- Recalcular la grilla de dominio en el navegador.
- Mover clientes entre sucursales.
- Deshacer paso a paso (se reemplaza por la lista de movimientos con la cruz).
- Contorno cóncavo en el navegador (se usa el convexo por grupo).
