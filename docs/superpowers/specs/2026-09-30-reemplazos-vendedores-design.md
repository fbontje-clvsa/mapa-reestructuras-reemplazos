# Módulo de reemplazos de vendedores — diseño

Fecha: 2026-09-30 · Estado: aprobado en conversación, pendiente de revisión escrita

## Objetivo

Cuando uno o más vendedores se toman vacaciones o licencia, el mapa (`mapa.html`) tiene que proponer, **cliente por cliente**, qué vendedor de la misma sucursal lo cubre, mostrarlo en el mapa y exportarlo a un CSV con titular y reemplazo.

## Decisiones tomadas

| Tema | Decisión |
|---|---|
| Candidatos | Vendedores de la **misma sucursal**, **cualquier tipo** (Plaza, Campaña, Especial, HORECA), menos los ausentes |
| Reparto | **Cliente por cliente** (la cartera puede quedar repartida entre varios reemplazos) |
| Ausentes | **Varios a la vez**; un ausente nunca es reemplazo de otro |
| Carga | **Tope fijo editable** de clientes extra por reemplazo, igual para todos; vacío = sin tope |
| Algoritmo con tope | **Reparto por orden de claridad** (greedy); se descartó la optimización global por ser inexplicable y el orden del archivo por no ser reproducible |
| Dónde corre | **Solo en el navegador**, dentro de `mapa.html`; sin comando Python nuevo |
| Exportable | Botón **Descargar CSV** en el panel |
| Sin coordenadas | El resumen informa cuántos clientes de cada ausente no tienen coordenadas válidas (no están en el mapa ni en el export) |

## Regla de reemplazo

Entradas: sucursal `S`, conjunto de legajos ausentes `A` (todos de `S`), tope `T` (entero ≥ 1 o nulo) y `config.json` (`k_vecinos`, `suavizado_m`, `umbral_revisar_m`).

1. **Pool de referencia `P`**: clientes del mapa de la sucursal `S` cuyo legajo no está en `A` (todos los tipos del mapa: Plaza, Campaña, Especial, HORECA). **Candidatos**: los legajos distintos de `P`.
2. **Clientes a reemplazar**: los clientes del mapa de `S` cuyo legajo está en `A`.
3. **Ranking por cliente `c`**:
   - Se calculan las distancias (haversine, la misma función de `asignador.js`) de `c` a todos los clientes de `P`.
   - **Votación**: los `k_vecinos` más cercanos de `P` (orden: distancia, legajo, zona, igual que el asignador) suman `1 / (dist + suavizado_m)` para su vendedor. Orden del ranking: puntaje desc, distancia al cliente más cercano de ese vendedor asc, legajo asc.
   - **Extensión**: a continuación se agregan los candidatos que no votaron, ordenados por distancia a su cliente más cercano asc y legajo asc. Así, el ranking contiene a todos los candidatos.
4. **Orden de reparto**: los clientes se procesan por la distancia al cliente más cercano de su primer candidato (asc), y ante empate por código de cliente (asc). Los casos más claros van primero y los de borde son los que se desbordan.
5. **Asignación**: a cada cliente se le da el primer candidato de su ranking con carga `< T` (o el primero, si no hay tope). La carga es la cantidad de clientes extra ya asignados en esta corrida.
6. **Salida por cliente**:
   - `reemplazo`: el candidato elegido. `segundo`: el siguiente del ranking después del elegido (o vacío).
   - `dist_reemplazo_m`: distancia de `c` al cliente más cercano del reemplazo dentro de `P`.
   - `confianza`: `OK` si `dist_reemplazo_m ≤ umbral_revisar_m`, `REVISAR` si es mayor, `SIN REEMPLAZO` si no hay candidatos o todos llegaron al tope.
   - `motivo`, según el caso:
     - elegido el 1.º y votó: `"9 de 15 clientes cercanos son de este vendedor"`
     - se saltearon candidatos llenos: `"Pérez, Gómez completos (tope 60); 3º candidato"`, más el conteo si el elegido votó
     - elegido fuera de los que votaron: se agrega `"sin candidato cercano con cupo; vendedor con cliente más cercano"`
     - sin reemplazo: `"todos los candidatos llegaron al tope (60)"` o `"sin otros vendedores en la sucursal"`
7. **Determinismo**: con las mismas entradas el resultado es idéntico, porque todos los empates tienen desempate explícito.

Costo: fuerza bruta de clientes del ausente × `P` (p. ej. 300 × 3.000 = 900 mil distancias), del orden de décimas de segundo en el navegador. No hace falta índice espacial.

## Mapa (UI)

- **Sección plegable "Reemplazos"** en el panel, debajo del simulador:
  - Lista de vendedores de la sucursal elegida con casillero, con buscador por nombre o legajo.
  - Campo numérico **Tope de clientes extra por reemplazo** (vacío = sin tope).
  - Botones **Calcular** y **Descargar CSV** (este último, habilitado solo con un cálculo vigente).
- **Al calcular**:
  - Los clientes de los ausentes se dibujan con el **color del reemplazo** y **borde grueso**: naranja si son `REVISAR`, gris con relleno gris si son `SIN REEMPLAZO`.
  - Los clientes propios de los demás vendedores se ven **atenuados** (opacidad baja).
  - **Tooltip** de cada cliente reemplazado: nombre, titular → reemplazo, 2.º candidato, distancia y motivo.
- **Resumen en el panel**:
  - Una fila por reemplazo con su color y los clientes extra (`Gómez +48 · Pérez +60 (tope) · Ruiz +12`). Tocar una fila resalta solo esos clientes.
  - Totales de `REVISAR` y `SIN REEMPLAZO`.
  - Por cada ausente, `N clientes sin coordenadas: reasignar a mano` (si N > 0).
- **Invalidación**: cambiar la sucursal, los ausentes o el tope borra el resultado vigente (vuelve el dibujo normal y se deshabilita la descarga). Nunca queda en pantalla un cálculo viejo.
- El simulador de clic y la leyenda siguen funcionando igual. Ocultar un vendedor desde la leyenda no afecta al cálculo, solo al dibujo.

## Exportable

`reemplazos_<sucursal>_<AAAA-MM-DD>.csv`: separado por `;`, UTF-8 con BOM y comillas dobles en los campos que contienen `;`, `"` o saltos de línea (igual criterio que `asignar.py`). Se genera en el navegador (Blob + descarga) y trae una fila por cliente reemplazado, en el orden titular, zona y nombre:

`cliente; nombre; calle; ciudad; zona; legajo_titular; titular; tipo_titular; legajo_reemplazo; reemplazo; tipo_reemplazo; segundo_legajo; segundo_vendedor; dist_reemplazo_m; confianza; motivo`

`dist_reemplazo_m` va redondeada a metro entero.

## Cambios de datos (Python)

- `gdt/datos.py`: `COLUMNAS_CLIENTES` suma `calle` (`cliente` ya está). Además, `cargar_clientes` devuelve o permite calcular el **conteo de descartados por legajo**: se unen los descartados a `zonas_vendedores` por `zona_ventas == NOMBRE_ZONA`, igual que los válidos. Nunca se usan las columnas cruzadas `vendedor`/`legajo_vendedor` de la base.
- `gdt/mapa.py` / `armar_datos`: cada cliente embebido suma código de cliente y calle (el arreglo pasa de 7 a 9 posiciones, agregadas al final para no mover índices existentes). Se agrega `sin_coord: {legajo: n}`. El HTML crece del orden de 1 MB.
- `generar_mapa.py` / `renderizar`: inyecta también `static/reemplazos.js` (nuevo marcador `__REEMPLAZOS_JS__` en la plantilla).
- No cambian `asignar.py`, `gdt/asignador.py`, `static/asignador.js` ni la grilla.

## Componentes

| Unidad | Responsabilidad | Depende de |
|---|---|---|
| `static/reemplazos.js` | Función pura `calcularReemplazos(clientes, ausentes, tope, cfg)` → lista de resultados + resumen; `filasCSV(resultados)` → texto CSV. Funciona en navegador (global `GDT_REEMPLAZOS`) y en Node (modo CLI para tests, como `asignador.js`) | `haversineM` (se duplica o se expone desde `asignador.js`) |
| `static/plantilla.html` | UI de la sección, dibujo, resumen y descarga | `reemplazos.js`, `DATOS` |
| `gdt/datos.py`, `gdt/mapa.py`, `generar_mapa.py` | Embeben calle, código y `sin_coord`; inyectan el JS | — |

## Casos borde

- **Ningún ausente marcado** → Calcular deshabilitado.
- **Todos los vendedores de la sucursal ausentes** → todos `SIN REEMPLAZO` con motivo `"sin otros vendedores en la sucursal"`.
- **Tope inválido** (0, negativo o texto) → se marca el campo y no se calcula.
- **Nombre o calle con `;`, comillas o `</script>`** → el CSV lo escapa; el JSON embebido ya escapa `</`.
- **Tope menor que la cartera total** → el resto queda `SIN REEMPLAZO` y se ve en el resumen.

## Tests

- **Node vía pytest** (`tests/test_reemplazos_js.py`, se saltea si no hay `node`), con datos sintéticos chicos:
  - excluye a los ausentes como candidatos, incluso con varios ausentes vecinos;
  - solo candidatos de la misma sucursal, aunque haya uno de otra sucursal más cerca;
  - admite candidatos de otro tipo (un HORECA puede cubrir a un Plaza);
  - el tope desborda al 2.º candidato y el motivo lo dice;
  - orden de reparto: con tope, el cliente más cercano al candidato se queda con el cupo;
  - extensión: un candidato que no está entre los k cercanos recibe clientes cuando los que votaron están llenos;
  - `SIN REEMPLAZO` cuando todos están llenos o no hay candidatos;
  - `REVISAR` por distancia mayor al umbral;
  - determinismo: dos corridas con los clientes en distinto orden dan la misma salida;
  - `filasCSV`: BOM, `;`, escape de comillas y `;`, columnas en orden.
- **Python**:
  - `armar_datos` incluye código y calle en las posiciones 7 y 8;
  - `sin_coord` cuenta por legajo vía `zonas_vendedores`;
  - `renderizar` reemplaza `__REEMPLAZOS_JS__`.
- **Humo con datos reales** (se saltea si faltan los CSV): calcular para un vendedor real de Rosario da una fila por cliente suyo y ningún reemplazo fuera de la sucursal ni ausente.
- **Verificación manual**: regenerar con `--sin-grilla`, abrir el mapa, marcar un ausente, calcular, revisar colores y resumen, y abrir el CSV en Excel.

## Fuera de alcance

- Topes distintos por vendedor, topes en porcentaje y balanceo automático.
- Fechas de licencia y calendario.
- Comando Python equivalente.
- Guardar escenarios.
- Reasignar a mano desde el mapa.
- Reemplazos entre sucursales.
