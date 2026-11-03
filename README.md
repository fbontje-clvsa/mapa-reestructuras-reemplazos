# Mapa de zonas y asignador de vendedores

Herramienta para Cafés La Virginia que hace dos cosas:

1. **Mapa interactivo** (`mapa.html`) con la cartera de clientes activos, las zonas de cada vendedor (Plaza, Campaña, Especial y HORECA) y una grilla que muestra a qué vendedor le correspondería cada punto del territorio.
2. **Asignador por línea de comandos** (`asignar.py`) que toma un archivo con negocios nuevos (lat, lon, rubro) y le asigna a cada uno el vendedor, la zona y la sucursal, con el mismo criterio que usa el mapa.

No hace falta saber programar: alcanza con tener Python instalado y correr los comandos de abajo desde esta carpeta.

## Requisitos

- Python 3.12 (o similar). Las dependencias se instalan una sola vez, desde esta carpeta:

  ```
  pip install -r requirements.txt
  ```

- `base_clientes.csv` y `zonas_vendedores.csv` en esta carpeta (base de clientes y padrón de vendedores; nunca se modifican, solo se leen).
- Internet para abrir el mapa: `mapa.html` descarga la librería Leaflet de `cdnjs.cloudflare.com` y las calles de fondo de Esri (World Street Map). No se usan OpenStreetMap ni CARTO: OpenStreetMap bloquea los mapas abiertos con doble clic y CARTO ahora pide clave. Sin conexión el mapa avisa que no pudo cargarse. Los datos de clientes y vendedores viajan dentro del archivo y nunca salen de tu computadora.
- Node solo para el test de paridad entre Python y JavaScript (`python -m pytest -q`); no hace falta para usar la herramienta.

## Cómo regenerar el mapa

```
python generar_mapa.py
```

Lee `base_clientes.csv`, `zonas_vendedores.csv`, `config.json` y `rubros.csv`, y genera (o sobrescribe) `mapa.html`, que se abre con doble clic en cualquier navegador. Tarda unos 10 minutos (celdas de 500 m), porque calcula la grilla de dominio (a qué vendedor le tocaría cada punto del mapa).

Para verlo sin la grilla (lo que más tarda), en unos segundos:

```
python generar_mapa.py --sin-grilla
```

De 42.919 clientes activos, 36.232 tienen coordenadas válidas dentro de Argentina; los 6.687 restantes quedan afuera por no tener coordenadas válidas: la mayoría vienen vacías (5.057), otras en 0,0 (1.595) y unas pocas con el punto decimal perdido. Quedándonos solo con los tipos de vendedor asignables (Plaza, Campaña, Especial) más los clientes HORECA, el mapa muestra 35.860 clientes, 156 vendedores y 16 sucursales.

## Cómo usar el mapa

- **Filtros**: la barra de pastillas de arriba del mapa filtra lo que se ve. Cada pastilla abre una lista con casilleros (y buscador en las largas) que muestra cuántos clientes tiene cada valor. Una pastilla con filtro se pinta de amarillo y muestra cuántos valores elegiste. Se combinan con "y" entre pastillas y con "o" dentro de una. Filtros disponibles: **Tipo de vendedor** (Plaza, Campaña, Especial, HORECA), **Supervisor**, **Plaza o campaña** (la del cliente), **Tipo de cliente**, **Ciudad**, **Frecuencia de visita** (0 a 4, y 5 o más) y **Kilos 12 m** (mínimo de kilos vendidos en los últimos 12 meses). La frase debajo de las pastillas dice qué se está viendo, por ejemplo "Mostrando 165 de 4.831 clientes · supervisión Bruce Gabriel Nelson · Kioscos". Tipo de vendedor y Supervisor también apagan las zonas y la grilla de los vendedores que quedan afuera, y la leyenda muestra "visibles de total" por vendedor. Al filtrar, el mapa se reencuadra sobre lo que queda (salvo que haya un cálculo de reemplazos en pantalla, que no se mueve). Al cambiar de sucursal se vacían Supervisor y Ciudad, que son propios de cada una, y el resto se conserva para comparar. **Limpiar filtros** los saca todos; Esc cierra la lista abierta. Los clientes cubiertos por un cálculo de reemplazos se ven siempre; los filtros solo afectan al resto. Los supervisores salen de `zonas_vendedores.csv` (el relleno "Apellido Nombre" se muestra como "Sin supervisor asignado").
- **Selector de sucursal**: en la cabecera azul del panel, centra el mapa en una sucursal. El panel tiene tres pestañas (se ve una a la vez): Reemplazos (la del inicio), Capas y Simular. En Reemplazos, los botones Calcular y Descargar CSV quedan fijos al pie aunque bajes por la lista.
- **Capas**: Clientes, Grilla de dominio, y las zonas de Plaza, Campaña, Especial y HORECA (se prenden y apagan). Cada cliente es un punto cuyo tamaño acompaña sus kilos de los últimos 12 meses (entre 2,5 y 7 píxeles, calibrado por sucursal). Pasando el mouse por un punto se ve nombre, código, calle y ciudad, tipo de cliente, titular con tipo y zona, kilos y frecuencia de visita.
- **Leyenda de vendedores**: abajo a la derecha, un color por vendedor; tocar un vendedor muestra u oculta solo su zona. Se puede minimizar con su botón "–" (queda solo la barra del título; el "+" la trae de vuelta), arrastrar tomándola del título para ponerla en otro lugar del mapa, y con doble clic en el título vuelve a su lugar original. El tamaño y la posición se recuerdan en ese navegador.
- **Reestructura**: el botón redondo ⇄ debajo del zoom abre, a la derecha, el panel para pasar clientes entre vendedores (ver *Cómo reestructurar zonas*).
- **Clic en cualquier punto**: abre un popup con el vendedor que le correspondería a un negocio nuevo ahí, su zona, el segundo candidato y la lista de clientes actuales cercanos que definieron el resultado.
- **Casillero "Es bar / HORECA"**: simula que el punto es un bar/café/restorán, para ver si cae en un vendedor HORECA. El popup muestra también la ciudad inferida del punto.

## Cómo armar reemplazos (vacaciones o licencias)

En el panel del mapa, sección **Reemplazos**:

1. Elegí la sucursal y marcá uno o más **vendedores ausentes** (el buscador filtra por nombre o legajo). Los elegidos aparecen como etiquetas amarillas arriba de la lista; la cruz los saca.
2. Si querés, abrí **Quiénes pueden reemplazar** y destildá a los vendedores que no deben recibir clientes (por defecto están todos los no ausentes; hay buscador y accesos Todos / Ninguno). Si querés, cargá también un **tope de clientes extra por reemplazo** (vacío = sin tope). Elegí también el **Criterio de reparto** (ver más abajo; por defecto, Cercanía).
3. Tocá **Calcular**. Los clientes de los ausentes se pintan con el color de su reemplazo y borde grueso (naranja si hay que revisarlos, gris si quedaron sin reemplazo); el resto del mapa queda atenuado. Arriba del resumen va la cartera total a cubrir con los contadores de Revisar, Sin reemplazo y Cambios manuales. Después, una tarjeta por reemplazante con cómo queda: su cartera de **hoy** en la sucursal (clientes, kilos de los últimos 12 meses y visitas), lo que **recibe** y cómo **queda** en total, más el aumento en porcentaje de kilos; la barra apila lo de hoy (azul) y lo que recibe (amarillo) a escala del reemplazante más cargado. Tocar una tarjeta resalta solo esos clientes. **Excluir y recalcular**, al pie de la tarjeta, saca a ese reemplazante del pool y vuelve a calcular en el acto. Si ningún habilitado es compatible, el cliente queda "Sin reemplazo" con el motivo "ningún reemplazante habilitado es compatible". Pasando el mouse por un cliente cubierto se ve a quién pasa y por qué; tocándolo se abre un popup con la lista de candidatos compatibles (color, nombre, tipo y distancia): el actual aparece marcado, el propuesto por el cálculo lleva la etiqueta "propuesto", y tocar otro aplica el cambio manual y actualiza el resumen. "Visitas" es la suma de la frecuencia de visita de los clientes, tal como viene en la base (sin asumir unidad).
4. Tocá **Descargar CSV** para bajar `reemplazos_<sucursal>_<fecha>.csv` (separado por `;`, se abre directo en Excel).

Cambiar la sucursal, los ausentes, el pool de reemplazantes o el tope borra el cálculo; hay que volver a tocar **Calcular** (si hay cambios manuales vigentes, primero pide confirmación porque se pierden).

### Cómo se elige el reemplazo, en criollo

Si el ausente es **minorista** (Plaza, Campaña o Especial), sus clientes solo pueden ir a otro vendedor minorista de la misma sucursal: nunca a un HORECA. Para cada cliente se miran los 15 clientes minoristas más cercanos de los demás vendedores; cada uno suma para su vendedor con un peso de `1 / (distancia_m + 50)`, igual que en el asignador, y el que más suma queda primero.

Si el ausente es **HORECA**, primero votan todos los clientes HORECA de la misma ciudad que el cliente a cubrir (no solo los 15 más cercanos), y después entra el ranking minorista de siempre como respaldo. En criollo: va a otro HORECA de su ciudad si hay alguno con cupo; si no hay HORECA en esa ciudad, o los que hay están llenos, pasa al vendedor minorista más cercano. Ejemplos de motivo:

- `"sin HORECA en ROSARIO"`: no hay ningún HORECA con clientes en esa ciudad, así que se resolvió por minorista.
- `"HORECA de ROSARIO sin cupo"`: había HORECA en la ciudad, pero todos llegaron al tope.
- `"HORECA atiende ROSARIO (12 clientes)"`: el reemplazo es otro HORECA que ya atiende esa ciudad.

Si hay tope, se reparte empezando por los clientes más pegados a su primer candidato; cuando un reemplazo llega al tope, los siguientes pasan al 2º candidato, después al 3º, y si ninguno de los cercanos tiene cupo, al vendedor con cupo que tenga el cliente más cercano.

### Criterios de reparto

Debajo del tope se elige cómo repartir:

- **Cercanía** (el de siempre): cada cliente va al vendedor con más clientes cerca.
- **Parejo en clientes / kilos / visitas**: todos reciben más o menos lo mismo en esa medida. Se reparten primero los clientes más grandes y cada uno va al que menos recibió hasta ese momento (si empatan, al más cercano).
- **Mismo % de aumento**: todos suben el mismo % sobre su cartera de hoy (el que tiene el doble recibe el doble). Se elige si se mide en clientes, kilos o visitas.
- **Nivelar carteras**: el que tiene la cartera más chica recibe primero, para que las carteras finales queden parejas. También se elige la medida.

Con cualquier criterio que no sea Cercanía aparece el **Radio máximo** (5 km por defecto): solo compiten los vendedores con algún cliente a esa distancia o menos. Si no hay nadie con cupo en el radio, el cliente va al vendedor más cercano y queda REVISAR. La regla HORECA no cambia: si el ausente es HORECA, primero se reparte entre los HORECA de su ciudad (a esos no se les aplica el radio). El CSV suma la columna **criterio**.

### Cambiar un reemplazo a mano

Después de Calcular, un clic en cualquier cliente reemplazado (incluidos los que quedaron SIN REEMPLAZO) abre un popup con un desplegable **Reemplazo**, con los vendedores compatibles (minoristas, o HORECA de la ciudad más minoristas si el titular era HORECA) ordenados por cercanía. Elegir otro vendedor repinta el mapa y el resumen al toque, y el motivo de esa fila pasa a `"cambio manual (propuesto: <vendedor que había calculado el sistema>)"`; un cambio manual puede superar el tope. Volver a elegir el vendedor propuesto originalmente deshace el cambio. Si tocás Calcular de nuevo (o cambiás sucursal, ausentes o tope) con cambios manuales pendientes, se pide confirmar porque se descartan.

Columnas del CSV:

- **cliente, nombre, calle, ciudad, zona**: datos del cliente a cubrir.
- **kilos_ult12m, frec_visita**: kilos vendidos en los últimos 12 meses (con coma decimal, p. ej. `1234,5`) y frecuencia de visita del cliente.
- **legajo_titular, titular, tipo_titular**: el vendedor ausente.
- **legajo_reemplazo, reemplazo, tipo_reemplazo**: quién lo cubre.
- **segundo_legajo, segundo_vendedor**: el siguiente candidato, por si hay que cambiarlo a mano.
- **dist_reemplazo_m**: metros hasta el cliente más cercano del reemplazo.
- **confianza**: `OK` (el reemplazo tiene un cliente a 5.000 m o menos), `REVISAR` (más lejos) o `SIN REEMPLAZO` (todos llegaron al tope o no hay otros vendedores compatibles en la sucursal).
- **motivo**: por qué, p. ej. "9 de 15 clientes cercanos son de este vendedor", "Pérez completo (tope 60); 2º candidato" o "cambio manual (propuesto: Pérez)".

Los códigos (cliente, zona y legajos) se escriben de forma que Excel conserve los ceros de adelante (`0300005244` no se convierte en `300005244`) al abrir el CSV con doble clic.

Los clientes del ausente **sin coordenadas válidas** no están en el mapa ni en el CSV; el resumen avisa cuántos son para reasignarlos a mano.

## Cómo reestructurar zonas

Tocá el botón redondo amarillo con el ícono ⇄ que está sobre el borde derecho del mapa, debajo del zoom (+/−). Se abre el panel de **Reestructura** a la derecha, donde se arma un escenario de cambios de cartera sin tocar la base: qué clientes pasarían de un vendedor a otro de la misma sucursal y cómo quedaría cada uno. Mientras el panel está abierto el mapa muestra el escenario (por eso un cálculo de Reemplazos queda oculto y tocar el mapa vacío no simula). Al cerrarlo con la **×**, el mapa vuelve a la cartera original.

- **Mover un cliente**: tocalo en el mapa y elegí el nuevo vendedor en la lista (ordenada por cercanía). Un ⚠ avisa si el cambio mezcla minorista y HORECA o si ese vendedor no tiene clientes a menos de 5 km. Volver a elegir al titular original deshace el movimiento.
- **Dibujar área**: marcá los vértices con clics y cerrá con doble clic (Esc cancela). Se toman los clientes visibles de adentro (respetando los filtros); podés destildar de qué vendedores tomarlos y elegir a quién pasarlos.
- **Zona entera**: buscá una zona de ventas y pasala completa a otro vendedor.

El mapa pinta cada cliente con su vendedor nuevo (los movidos con borde punteado) y redibuja en vivo, punteadas, las zonas de los vendedores afectados. Esas zonas son aproximadas (un contorno aproximado que envuelve a cada grupo de clientes; queda un poco más grande que la zona del mapa). La grilla de dominio no se recalcula y queda apagada mientras haya movimientos.

El tablero muestra los totales del escenario y una tarjeta por vendedor afectado: clientes, kilos 12m y visitas **antes → después** con su cambio; el **desvío** de sus kilos contra el promedio de los vendedores de su mismo tipo en la sucursal (verde si se acerca al promedio, ámbar si se aleja); la **dispersión** (distancia promedio de sus clientes al centro de su cartera); y un aviso si la cartera queda **partida** en más grupos que antes. Tocar una tarjeta resalta a ese vendedor. La lista **Movimientos** permite deshacer movimientos sueltos, y **Descartar escenario** los borra todos.

**Guardar y retomar:**
- El escenario se recuerda solo en esa computadora y ese navegador, uno por sucursal. Si el mapa se regeneró con datos nuevos, al abrir el panel pregunta antes de aplicarlo.
- **Descargar CSV** baja `reestructura_<sucursal>_<fecha>.csv` (separado por `;`, para Excel) con columnas cliente, nombre, calle, ciudad, zona, kilos_ult12m, frec_visita, legajo_origen, vendedor_origen, legajo_destino, vendedor_destino y como (clic, área o zona).
- **Cargar CSV** retoma ese archivo, aunque Excel les haya borrado los ceros a los códigos. Avisa y saltea los clientes que ya no están, los que cambiaron de titular en la base y los destinos que no son de la sucursal.

Reemplazos y Reestructura son independientes: Reemplazos siempre calcula sobre la cartera original.

## Cómo asignar un archivo de negocios nuevos

```
python asignar.py archivo_de_entrada.csv
```

El archivo de entrada puede ser CSV (con `,`, `;` o tab, en UTF-8 o latin-1) o Excel (`.xlsx`), con al menos columnas de latitud, longitud y rubro. Se detectan solas si se llaman de forma habitual (`lat`/`latitud`, `lon`/`lng`/`longitud`, `rubro`/`categoria`/`tipo`); si no, se indican a mano: `python asignar.py archivo.csv --lat Latitud --lon Longitud --rubro Categoria`.

El resultado se guarda como `archivo_de_entrada_asignados.csv` (separado por `;`, UTF-8 con BOM, así se abre bien en Excel). También podés elegir el nombre: `python asignar.py entrada.csv salida.csv`.

### Ejemplo real

`ejemplo_nuevos.csv` (incluido en el repo) tiene 5 casos de prueba:

```
nombre;direccion;lat;lon;rubro
Bar Centro Rosario;Córdoba 1200, Rosario;-32.9442;-60.6395;bar
Kiosco Pichincha;Ov. Lagos 300, Rosario;-32.9350;-60.6560;kiosco
Autoservicio Palermo;Thames 1500, CABA;-34.5890;-58.4310;autoservicio
Peluquería desconocida;Alsina 100, Bahía Blanca;-38.7180;-62.2660;peluqueria
Bar aislado;Ruta 33 km 500;-33.6000;-62.2000;bar
```

Corriendo `python asignar.py ejemplo_nuevos.csv` se obtiene:

| nombre | vendedor | tipo_vendedor | ciudad | confianza | motivo |
|---|---|---|---|---|---|
| Bar Centro Rosario | Sergio Raul Leonel Ramirez | HORECA | ROSARIO | OK | HORECA atiende ROSARIO (110 clientes) |
| Kiosco Pichincha | Eduardo Carranza | MINORISTA PLAZA | ROSARIO | OK | 12 de 15 clientes cercanos son de este vendedor |
| Autoservicio Palermo | Marta Elisa Dandl | ESPECIAL | CIUDAD DE BUENOS AIRES | OK | 13 de 15 clientes cercanos son de este vendedor |
| Peluquería desconocida | Sebastian Ariel Rodriguez | MINORISTA PLAZA | BAHÍA BLANCA | OK | rubro desconocido; 9 de 15 clientes cercanos son de este vendedor |
| Bar aislado | Eusebio Sergio Mauri | MINORISTA CAMPA | ARIAS | REVISAR | sin HORECA en ARIAS; 11 de 15 clientes cercanos son de este vendedor |

Los cinco son los resultados esperados: el bar del centro de Rosario va al vendedor HORECA que atiende la ciudad de Rosario; el kiosco y la peluquería (rubro no reconocido, tratado como no-HORECA) caen en vendedores Minorista Plaza; el autoservicio de Palermo cae en un vendedor Especial de Buenos Aires; y el "bar aislado", en medio del campo, cae en una localidad (Arias) donde no hay vendedor HORECA, así que se decide por vecindad — pero el cliente más cercano está a más de 14 km, por lo que queda `REVISAR` para confirmar a mano.

`ejemplo_nuevos_asignados.csv` no se sube al repositorio (está en `.gitignore`); se genera cada vez que corrés el comando.

### Qué significa cada columna que agrega la salida

- **legajo / vendedor**: legajo y nombre del vendedor asignado.
- **tipo_vendedor**: `HORECA`, `MINORISTA PLAZA`, `MINORISTA CAMPA` (Campaña) o `ESPECIAL`.
- **zona**: zona del vendedor ganador (la más frecuente entre los clientes cercanos que ya atiende ese vendedor).
- **sucursal**: sucursal del vendedor asignado.
- **ciudad**: ciudad inferida del punto (la más frecuente entre los 15 clientes actuales más cercanos). Es la que define si aplica la regla HORECA.
- **dist_vecino_m**: distancia en metros al cliente de referencia más cercano.
- **pct_ganador**: qué parte del peso total de los 15 clientes cercanos (ponderados por distancia) corresponde al vendedor ganador; cerca de 1 es un resultado claro, cerca de 0,5 es un borde disputado.
- **segundo_legajo / segundo_vendedor**: el vendedor que quedó segundo en la votación.
- **confianza**: `OK` si el vecino más cercano está a menos de 5.000 m; `REVISAR` si está más lejos; `SIN DATOS` si no había ningún cliente de referencia cerca.
- **motivo**: cómo se llegó al resultado (p. ej. "HORECA atiende ROSARIO (110 clientes)", "sin HORECA en ARIAS", "12 de 15 clientes cercanos son de este vendedor", o "rubro desconocido" si el rubro no está en `rubros.csv`).

Si el archivo de entrada ya tenía una columna con alguno de estos nombres, se conserva con el sufijo `_entrada` (por ejemplo `zona_entrada`) para no perder información.

### Cómo se decide el vendedor, en criollo

Primero se deduce la ciudad del punto: la más frecuente entre los 15 clientes actuales más cercanos (así no depende de cómo venga escrita la ciudad en el scraping). Si el rubro es HORECA (bar, café, restorán, etc.) y algún vendedor HORECA ya tiene clientes en esa ciudad, el negocio se le asigna a ese vendedor, sin importar a cuántos metros esté su cliente más cercano; si en la ciudad hay más de un HORECA, gana el que tiene más clientes cerca del punto. Si en la ciudad no hay HORECA (o el rubro no lo es), se miran los 15 clientes actuales más cercanos de vendedores Plaza/Campaña/Especial. Cada uno de esos clientes suma para el vendedor que ya lo atiende, con un peso de `1 / (distancia_m + 50)`, así los más cercanos pesan más. Se queda con el negocio el vendedor que más peso acumula; la zona es la más frecuente entre los clientes cercanos de ese vendedor. Un rubro que no figura en `rubros.csv` se trata como no-HORECA y el motivo dice "rubro desconocido".

## Cómo ajustar `rubros.csv`

Define qué rubros son HORECA y cuáles no. Se edita con Excel o un editor de texto: CSV separado por `;`, columnas `rubro` y `es_horeca` (`SI`/`NO`), en UTF-8 (si lo editás en Excel, al guardar elegí "CSV UTF-8 (delimitado por comas)" y mantené el `;` como separador). No importan mayúsculas, acentos ni espacios de más ("Café", "cafe" y "CAFÉ " son lo mismo). Para agregar un rubro, alcanza con agregar una fila; el cambio se aplica en la próxima corrida de `asignar.py` o `generar_mapa.py`.

## Cómo ajustar `config.json`

| Clave | Qué controla | Valor actual |
|---|---|---|
| `k_vecinos` | Cuántos clientes actuales cercanos se miran para decidir el vendedor y para inferir la ciudad | 15 |
| `umbral_revisar_m` | Distancia a partir de la cual la confianza pasa a `REVISAR` | 5.000 |
| `suavizado_m` | Metros que se suman a la distancia al ponderar los votos | 50 |
| `eps_agrupamiento_m` | Distancia máxima para agrupar clientes en un polígono de zona | 3.000 |
| `hex_m` | Distancia entre centros de las celdas de la grilla de dominio del mapa (más chico = hexágonos más finos, pero la generación tarda más y el archivo pesa más) | 500 |

Después de cambiar cualquiera de estos valores hay que volver a correr `generar_mapa.py` para que el mapa lo refleje; `asignar.py` usa el valor nuevo automáticamente en cada corrida.

## Cómo correr los tests

```
python -m pytest -q
```

Corre 132 tests: limpieza de datos, regla de asignación, manejo de errores del CLI, CSV de salida, polígonos de zona, grilla del mapa, la regla de reemplazos, los criterios de reparto y la reestructura, la lógica de filtros, y paridad entre la lógica en Python y en JavaScript del popup. Los tests de reemplazos, de filtros y de paridad JS necesitan tener Node instalado; sin Node esos tests se saltan o fallan, sin afectar al resto.

## Limitaciones

- No geocodifica direcciones: hace falta lat/lon de cada negocio nuevo, no alcanza con el texto de la dirección.
- Las zonas del mapa son polígonos aproximados según dónde están los clientes actuales de cada vendedor, no son límites "oficiales".
- La grilla de dominio solo se calcula donde ya hay clientes.
- La regla HORECA depende del campo ciudad de la base de clientes: si una ciudad está mal cargada o dividida en localidades (típico en el Gran Buenos Aires), un HORECA que atiende la localidad de al lado no se considera "en la ciudad".
- Entre Plaza, Campaña y Especial, el asignador de negocios nuevos decide solo por cercanía; los criterios parejos existen solo en Reemplazos.
