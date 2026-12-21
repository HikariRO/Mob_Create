# Arquitectura técnica SPR + ACT de Ragnarok Online

> Documento de referencia para desarrollar, revisar y validar Mob_Create. Describe la relación entre los dos archivos, qué datos pertenecen a cada uno y qué invariantes deben respetar las operaciones. Está escrito según los formatos que implementa actualmente este repositorio; no sustituye la validación en el cliente HikariRO.


> Desde 6.27.0 el modo predeterminado busca ilustraciones originales reutilizables por nombre y las articula mediante un rig 2D local; cuando no hay una apta, queda pendiente sin sustitución. Comparte el empaquetador SPR/ACT y la escala real sin depender de un servicio de IA. Consulta [MOTOR_ILUSTRACIONES.md](MOTOR_ILUSTRACIONES.md).

## 1. La idea fundamental

Un mob o personaje no es una animación guardada dentro de un único archivo. Normalmente se representa mediante una pareja con el mismo nombre base:

- `Nombre.spr`: almacén de imágenes gráficas. Contiene las celdas/imágenes que el cliente puede dibujar.
- `Nombre.act`: guion de animación. Contiene acciones, fotogramas de animación y capas. Cada capa indica qué imagen del SPR debe dibujarse y cómo colocarla o transformarla.

El ACT **no contiene normalmente los píxeles del personaje**: contiene referencias a imágenes SPR. El SPR **no sabe por sí solo cuándo ni en qué orden se muestran sus imágenes**: esa secuencia la define el ACT.

Por eso los dos archivos forman una unidad lógica. Un SPR válido acompañado de un ACT incorrecto puede mostrar imágenes equivocadas, partes desplazadas, capas ausentes o nada. Un ACT bien formado con índices que no existen en el SPR tiene referencias rotas.

## 2. Cómo se relacionan

```mermaid
flowchart TD
    A["Cliente Ragnarok Online"] --> B["Carga Nombre.act"]
    A --> C["Carga Nombre.spr"]
    B --> D["Acción elegida"]
    D --> E["Fotograma ACT"]
    E --> F["Una o varias capas"]
    F --> G["Tipo de imagen + índice SPR"]
    G --> H["Imagen indexada o RGBA"]
    H --> I["Aplicar posición, escala, giro, espejo y tinte"]
    I --> J["Componer capas y mostrar el fotograma"]
    C --> H
```

Ejemplo conceptual: el fotograma 2 de una acción puede tener tres capas:
1. cuerpo: imagen indexada 12 del SPR;
2. arma: imagen RGBA 4 del SPR;
3. efecto: imagen indexada 18 del SPR.

El cliente compone las tres capas con sus parámetros. El número de fotogramas ACT no tiene por qué coincidir con el número de imágenes SPR: varias acciones pueden reutilizar una imagen, una acción puede usar muchas imágenes y un fotograma ACT puede combinar varias capas.

## 3. Qué contiene un SPR

El lector de este proyecto (`src/hikariro_toolkit.py:read_spr`) reconoce:

| Versión | Contenido que entiende Mob_Create |
|---|---|
| `0x0100` | Imágenes indexadas y paleta |
| `0x0200` | Imágenes indexadas, imágenes RGBA y paleta |
| `0x0201` | Igual que 0x0200, con compresión RLE para las imágenes indexadas |

### 3.1 Imágenes indexadas (BMP/paleta)

- Cada píxel almacena un índice de 0 a 255, no un color RGB completo.
- El índice se interpreta consultando la paleta de 256 entradas.
- En el formato RO, el índice 0 se reserva para transparencia.
- Cambiar o reconstruir una paleta sin volver a cuantizar correctamente los píxeles puede alterar colores o volver invisibles partes del personaje.
- En SPR 0x0201 los datos indexados se codifican con RLE; el lector debe descomprimir exactamente el número de píxeles declarado.

### 3.2 Imágenes RGBA (TGA)

- Son imágenes de color verdadero con canal alfa por píxel.
- En SPR 0x0200 y posteriores se almacenan después de las imágenes indexadas.
- Una capa ACT selecciona el banco de imágenes mediante el tipo de sprite, además del índice dentro de ese banco.
- En el lector/validador actual, tipo 0 apunta al banco indexado y tipo 1 al banco RGBA.

### 3.3 Consecuencia práctica

El índice de una imagen SPR es una identidad utilizada por el ACT. Si se reordenan o eliminan imágenes del SPR, hay que actualizar **todas** las referencias ACT afectadas. Si se sustituyen píxeles manteniendo el mismo índice y dimensiones compatibles, las referencias pueden permanecer iguales.

El escalador de tamaño real actual conserva el orden y el número de imágenes indexadas y RGBA; cambia sus dimensiones y sus píxeles, no su identidad.

## 4. Qué contiene un ACT

Un ACT describe una colección de acciones. Su estructura conceptual es:

```text
ACT
 ├─ Cabecera: versión y número de acciones
 ├─ Acción 0
 │   ├─ Fotograma 0
 │   │   ├─ Datos de rango/cabecera del fotograma
 │   │   ├─ Capa 0 -> tipo + índice SPR + transformaciones
 │   │   ├─ Capa 1 -> tipo + índice SPR + transformaciones
 │   │   ├─ Evento
 │   │   └─ Anclajes (según versión)
 │   ├─ Fotograma 1
 │   └─ ...
 ├─ Acción 1
 ├─ ...
 ├─ Tabla de eventos
 └─ Intervalo/tiempo por acción (versiones compatibles)
```

### 4.1 Acción

Una acción es una secuencia reproducible de fotogramas. El ACT almacena cuántos fotogramas tiene cada acción. No debe suponerse que todos los mobs tienen el mismo número de acciones.

Los índices pueden representar reposo, caminar, atacar, recibir daño, morir, sentarse u otras acciones según el sprite, el cliente y la convención del recurso. **No existe en este proyecto una tabla universal validada que permita asignar siempre el mismo significado a cada índice ACT.** El diagnóstico informa por índice y no etiqueta automáticamente una acción como caminar o ataque.

### 4.2 Fotograma ACT

Un fotograma es una composición, no necesariamente una imagen única. Puede tener cero, una o varias capas. También puede incluir un identificador de evento y, en versiones compatibles, puntos de anclaje.

Los 32 bytes iniciales de datos de rango/cabecera se conservan sin reinterpretarlos en las transformaciones seguras actuales: algunas referencias los tratan como campos legacy o no utilizados y otras muestras pueden contener datos empaquetados.

### 4.3 Capa

Una capa es la unión entre el ACT y el SPR. Incluye, según versión:

- posición X/Y de la capa;
- índice de imagen SPR;
- flags, por ejemplo espejo;
- tinte RGBA;
- escala y rotación;
- tipo de imagen (indexada o RGBA);
- ancho/alto explícitos en ACT 2.5.

El orden de las capas importa: determina cómo se superponen las partes del personaje.

### 4.4 Anclajes y eventos

- Los anclajes permiten posicionar elementos relativos a otros (por ejemplo, equipo o accesorios) en versiones que los incluyen.
- Los eventos están asociados a fotogramas y pueden activar sonidos u otros efectos soportados por el cliente.
- No se deben eliminar, reordenar ni reconstruir sin una razón técnica y pruebas: pueden ser parte del comportamiento visible o sonoro.

## 5. Versiones ACT que admite actualmente el parser

El parser seguro (`parse_act`) admite ACT 2.3, 2.4 y 2.5:

| Versión | Tamaño de capa interpretado | Anclajes | Observación |
|---|---:|---|---|
| 2.3 | 32 bytes | Sí | Layout implementado por el parser |
| 2.4 | 40 bytes | No | Variante legacy |
| 2.4 | 36 bytes | Sí | Variante observada en plantillas |
| 2.5 | 44 bytes | Sí | Incluye dimensiones de capa |

ACT 2.4 tiene dos layouts observados en los recursos de este proyecto. El parser intenta ambas interpretaciones; si ambas parecen estructuralmente posibles, actualmente prioriza la variante legacy de 40 bytes. Ante un archivo ambiguo hay que revisar la plantilla y probarla con herramientas/clientes compatibles antes de modificarla.

El proyecto no debe afirmar compatibilidad con versiones que no estén implementadas y cubiertas por pruebas.

## 6. Reglas que no se deben romper

1. **Pareja:** SPR y ACT deben compartir nombre base y pertenecer al mismo mob/recurso.
2. **Referencias válidas:** cada índice ACT debe existir en el banco SPR indicado por su tipo.
3. **Banco correcto:** no interpretar una referencia RGBA como indexada ni al revés.
4. **Orden:** no reordenar imágenes SPR sin remapear todas las referencias ACT.
5. **Capas:** preservar su orden y cantidad salvo que la operación cambie deliberadamente la composición.
6. **Tiempo:** preservar el número de fotogramas por acción y los intervalos cuando la operación sea solo de escala.
7. **Anclajes y eventos:** preservar su contenido y sus asociaciones.
8. **Geometría:** al cambiar el tamaño de las imágenes hay que revisar posiciones, dimensiones explícitas y anclajes para que las capas sigan alineadas.
9. **Canvas común:** al reconstruir una acción desde imágenes separadas, los frames de esa acción deben compartir un lienzo y un punto de apoyo coherentes; recortar cada pose a su propio bounding box provoca saltos.
10. **Sin animación ficticia:** una imagen estática no aporta poses reales de caminar, ataque o muerte. No se deben presentar espejos, rotaciones o deformaciones como movimiento auténtico.
11. **No asumir 40 acciones:** 40 (cinco bloques de ocho) es una convención de algunos generadores/plantillas, no una regla universal del formato ACT.
12. **No confundir cantidades:** imágenes SPR, fotogramas ACT, capas ACT y acciones ACT son cuatro recuentos diferentes.

## 7. Qué debe hacer cada operación de Mob_Create

### 7.1 MOB EXISTENTE: reconstrucción conservando animación

Flujo esperado:
1. Leer el SPR y el ACT originales.
2. Recorrer todas las acciones y fotogramas del ACT, sin truncar el número de acciones.
3. Resolver cada capa mediante su tipo e índice SPR.
4. Componer las capas en el orden correcto sobre un lienzo común y conservar el punto de apoyo.
5. Extraer cada fotograma compuesto como imagen de trabajo, conservando su relación con acción y número de fotograma.
6. Reconstruir un SPR nuevo y un ACT nuevo con referencias coherentes.
7. Validar conteos, índices, acciones vacías y variedad visual.

Esta operación puede volver a empaquetar las imágenes, por lo que el número de imágenes SPR resultante puede cambiar. Lo que debe preservarse es la estructura de animación y la correspondencia correcta de cada capa/fotograma, no necesariamente el número original de celdas SPR.

### 7.2 TAMAÑO REAL: escalado geométrico sin reconstruir animaciones

Esta operación no necesita extraer cada fotograma ACT ni generar imágenes nuevas a partir de las acciones.

1. Leer todas las imágenes indexadas y RGBA del SPR.
2. Conservar cada celda original o ampliarla exactamente 2x cuando resulte representable por el formato y no cree texturas mayores de 256 px. Mantener el orden, la paleta y el número de imágenes.
3. Mantener el número de acciones y fotogramas ACT, así como sus capas y referencias SPR.
4. Escalar las posiciones X/Y de las capas y los anclajes con el factor visual total.
5. En ACT 2.5, actualizar ancho/alto explícitos con el factor de textura SPR, no con el factor visual total.
6. Multiplicar la escala X/Y existente de cada capa por el cociente entre factor visual y factor SPR. Conservar intervalos, eventos, flags, tintes, índices, tipo de imagen y rotaciones.
7. Volver a abrir ambos archivos, medir nuevamente la altura visible y comprobar la integridad estructural.

La calibración global de `ESCALA_TAMANO_REAL.json` establece dos referencias: 20 cm = 20,327941 px visibles (derivados de Tarou/Rattata: 30 cm = 22 px visibles) y 880 cm = 164,125 px visibles (Onix asociado al tamaño de C. Raydric). La altura visible del mob de origen se mide mediante la mediana de la extensión vertical opaca de los fotogramas ACT de reposo, excluyendo transparencia y respetando capas y transformaciones. Se interpola linealmente entre ambos extremos y se calcula `factor_visual = altura_objetivo_px / altura_visible_original_px`. Las diferencias de altura son proporcionales a lo largo del intervalo; las relaciones de altura física estricta no se mantienen, por compatibilidad visual con el juego. La altura física debe proceder de una fuente fiable o de una entrada manual identificada en el informe. Un mob fuera del intervalo requiere recalibrar el catálogo entero. La validación final siempre debe hacerse en el cliente. Consulta [la calibración del tamaño real](MEJORAS_ESCALADO_Y_PLANTILLA.md#escalar-a-tamaño-real).

### 7.3 NUEVO DESDE PLANTILLA

Este modo separa la identidad del mob nuevo de la estructura de animación oficial. La plantilla no debe limitarse a aportar el número de acciones y frames: sus fotogramas compuestos son también la fuente del movimiento.

Flujo vigente desde 6.22.0:
1. Leer la pareja SPR/ACT oficial seleccionada y extraer todos sus fotogramas visibles, agrupados por índice de acción, respetando el orden de frames.
2. Componer las capas ACT de cada frame en un lienzo común y conservar los índices de acción y sus intervalos.
3. Clasificar automáticamente cada mob según PERFILES_MOBS.json y preparar una nueva referencia visual a partir del nombre y sus alias. Se priorizan referencias importadas propias/autorizadas; la búsqueda automática solo incorpora ilustraciones originales reutilizables. La ficha de un personaje de juego de terceros no autoriza copiar sus imágenes.
4. Calcular el flujo óptico denso Farneback entre la pose neutra de cada dirección y cada frame de la acción.
5. Aplicar el campo de desplazamiento al sprite del personaje nuevo mediante remapeo de píxeles. No se copian píxeles, paleta ni partes del mob plantilla.
6. Escribir una secuencia PNG independiente por cada índice ACT que tenga frames visibles. Se conservan el número de frames por acción, el orden, los índices de acción y los intervalos originales.
7. Recortar la transparencia exterior, conservar la paridad del lienzo, compensar los centros ACT y reutilizar las celdas idénticas incluso cuando solo cambie su desplazamiento. Seleccionar poses representativas si hay más que el máximo de celdas por banco de la plantilla; eliminar duplicados codificados y no añadir relleno. Exportar SPR 2.1 si RLE reduce el peso y sus longitudes son representables, o 2.0 en otro caso. Escribir ACT 2.5 con una capa compuesta por frame visible; los frames vacíos se conservan. Se verifican ambos bancos, ausencia de celdas sin referencia, índices, conteos, intervalos, offsets y dimensiones antes de exportar. No se conservan anclajes, eventos, sonidos ni la topología multicapa del ACT de plantilla.

8. Aplicar automáticamente el escalado de tamaño real de la sección 7.2 al resultado, sin duplicar la resolución del SPR compacto. Solo se publica la pareja final una vez ajustada. La calibración de tamaño es la misma para todos los mobs del lote, con alturas del catálogo local o fuentes verificadas.

Esta transferencia incluye las acciones especiales de plantillas grandes, no solo los primeros 40 slots. No se asignan etiquetas como caminar, ataque o muerte a índices no verificados: se conserva cada acción en su índice original. Si la plantilla contiene una acción de muerte, sus fotogramas alimentan esa acción del nuevo personaje.

**Límite visual importante:** la versión 6.20.0 transfiere movimiento local 2D mediante flujo óptico denso. No reconstruye articulaciones ni anatomía independiente y no garantiza movimiento natural en siluetas incompatibles. La validación final requiere revisar las secuencias en el cliente Ragnarok Online.

La plantilla nunca se usa como fallback visual: solo se utilizan sus campos de movimiento y su secuencia temporal. Si una acción ACT no tiene fotogramas visibles, el slot queda vacío y se informa como incompleto.

### 7.4 CREAR DESDE CERO

Este modo ya no debe generar un ACT genérico fijo de 40 acciones. Antes de buscar y preparar las imágenes del personaje, debe seleccionar una pareja oficial válida de `PLANTILLAS` (o utilizar la selección automática). La plantilla aporta exactamente la estructura temporal ACT: número de acciones, cantidad de frames por acción e intervalos. Sus imágenes SPR, capas anatómicas y apariencia no se copian al personaje nuevo.

Después utiliza el mismo flujo de referencias, preparación de PNG, mapeo semántico y constructor SPR/ACT que NUEVO DESDE PLANTILLA. La diferencia es la identidad de entrada: CREAR DESDE CERO recibe un nombre, mientras NUEVO DESDE PLANTILLA parte de un mob custom de `ENTRADA`.

Los tres modos (incluido CREAR DESDE IMAGEN) comparten el constructor, la compactación, la calibración real y la validación. Las acciones de la plantilla se transfieren por sus índices originales sin afirmar una semántica que no se ha verificado; no se debe asumir que todos los ACT siguen cinco grupos de ocho direcciones. La imagen del mob oficial nunca debe aparecer como fallback visual del personaje nuevo.

## 8. Validaciones obligatorias antes de exportar

### 8.1 Validación estructural

- SPR se puede leer hasta el final y la paleta está presente.
- ACT se puede analizar por completo con un layout compatible.
- Cada referencia ACT apunta a una imagen existente del banco correcto.
- No hay índices negativos inesperados ni fuera de rango.
- El número de acciones y fotogramas coincide con lo que exige la operación.
- Los intervalos por acción, eventos y anclajes siguen presentes cuando deben conservarse.
- Los tamaños explícitos ACT 2.5 son coherentes con las imágenes SPR correspondientes.
- Los dos archivos de salida tienen el mismo nombre base.

### 8.2 Validación visual/animación

- Revisar cada acción, no solo el primer fotograma.
- Confirmar que no faltan cabeza, cuerpo, piernas, armas o accesorios.
- Comprobar el orden de capas y que no hay partes ocultas.
- Reproducir la animación y comprobar que el punto de apoyo no salta.
- Comparar poses consecutivas para detectar secuencias estáticas o duplicadas.
- Revisar las ocho direcciones solo cuando el recurso realmente las tenga.
- Probar en HikariRO a zoom habitual y en diferentes tamaños de ventana.

La herramienta `animation_validator.py` detecta referencias inválidas, acciones vacías, acciones visualmente estáticas y secuencias repetidas. Es un diagnóstico estructural y de variedad: **no puede decidir por sí solo si un movimiento es natural o si la semántica de la acción es correcta**.

## 9. Diagnóstico de problemas frecuentes

| Síntoma | Causa probable | Qué comprobar |
|---|---|---|
| Se ve una sombra o una línea | Tipo de imagen equivocado, índice incorrecto, paleta/transparencia o dimensiones ACT incompatibles | Tipo SPR, índice, paleta y dimensiones 2.5 |
| Falta media figura o las piernas | Una capa no se compone, índice incorrecto, recorte por frame o posición desplazada | Todas las capas del frame, canvas común y offsets |
| El personaje salta al caminar | Cada PNG se recortó con un origen distinto o se alteró el anclaje | Canvas común, línea de suelo y coordenadas |
| Tiene cientos de imágenes SPR sin necesidad | Se generó una imagen por cada frame extraído de todas las acciones en vez de reutilizar celdas o escalar el SPR directamente | Distinguir imágenes SPR de frames ACT; usar escalado directo para tamaño real |
| Solo reproduce reposo | El ACT plantilla no tiene acciones de movimiento o no hay referencias animadas para ellas | Conteo de frames por acción y referencias reales |
| El personaje aparece demasiado grande/pequeño | Factor físico equivocado o comparación con píxeles de captura/zoom | Fuente de altura, fórmula, escala base y prueba en cliente |
| Arma/efecto determina una altura absurda | Se midió el bounding box total en vez del cuerpo | Separar accesorios, armas, sombras y efectos |

## 10. Organización de archivos del proyecto

- `ENTRADA/`: parejas originales de solo lectura.
- `PLANTILLAS/`: recursos de referencia de solo lectura.
- `PROYECTOS/<nombre>/`: fuentes descargadas, PNG intermedios, cachés, manifiestos e informes.
- `RESULTADOS/`: exclusivamente los pares finales `.spr` y `.act` listos para copiar al servidor.

Las búsquedas y recursos ya guardados en `PROYECTOS` se reutilizan por defecto. Solo se vuelve a buscar cuando faltan recursos necesarios, la caché está incompleta o el usuario solicita actualizar referencias online. El motor visual 6.22.0 conserva manifiestos específicos con fuente, licencia, autor y hash de cada referencia; no utiliza cachés antiguas de sprites de juegos.

## 11. Referencias técnicas externas

Estas fuentes ayudan a contrastar el formato. Ante discrepancias, hay que probar los archivos reales de HikariRO y documentar la variante concreta:

- [Ragnarok Research Lab — SPR](https://ragnarokresearchlab.github.io/file-formats/spr/): imágenes indexadas, segmento RGBA y paleta.
- [Ragnarok Research Lab — ACT](https://ragnarokresearchlab.github.io/file-formats/act/): acciones, fotogramas, capas, eventos, tiempos y anclajes.
- [rAthena Wiki — Acts](https://github.com/rathena/rathena/wiki/Acts): uso de acciones, direcciones y capas en Ragnarok Online.
- [RagnarokFileFormats — SPR](https://github.com/rdw-archive/RagnarokFileFormats/blob/master/SPR.MD): estructura binaria SPR.
- [RagnarokFileFormats — ACT](https://github.com/rdw-archive/RagnarokFileFormats/blob/master/ACT.MD): estructura binaria ACT y campos de capa.

## 12. Regla para futuros cambios de código

Antes de modificar el tratamiento de SPR/ACT:

1. Identificar qué datos se van a cambiar: píxeles SPR, orden/índice SPR, estructura ACT, capas, posiciones, tiempos o anclajes.
2. Definir qué invariantes deben mantenerse para esa operación.
3. Añadir una prueba con una pareja real de `PLANTILLAS` y fixtures pequeños que cubran las variantes de formato.
4. Reabrir los archivos exportados con los propios lectores del proyecto.
5. Comprobar las referencias ACT contra los dos bancos SPR.
6. Documentar explícitamente cualquier dato que se descarte o transforme.
7. No declarar el resultado correcto hasta probarlo visualmente en el cliente HikariRO.

**Principio esencial:** el SPR aporta las imágenes; el ACT decide cómo se ensamblan y animan. Cualquier operación debe mantener coherentes ambos lados de esa relación.


## Retargeting de movimiento desde plantilla (6.21.1)

En el flujo **Nuevo desde plantilla**, el programa extrae las secuencias compuestas de cada índice ACT y conserva el número de acciones, el orden de fotogramas y los intervalos originales. La plantilla no aporta píxeles de color al sprite nuevo: se calcula un campo de flujo óptico denso (OpenCV Farneback) entre la pose neutra de referencia y cada fotograma, y ese campo de desplazamiento se aplica a la imagen del personaje nuevo.

El lienzo intermedio es de 160×160 para dejar margen a los desplazamientos. El SPR final contiene solo celdas recortadas con compensación de posición en ACT; su paridad se conserva y no se altera su resolución. Las secuencias se guardan como `action_NNN`, por lo que el constructor conserva los índices ACT originales. Se requiere `opencv-python-headless`.

**Límite importante:** el flujo óptico transfiere movimiento local 2D; no es un sistema de comprensión anatómica ni garantiza una pose natural para cualquier morfología. Debe usarse una plantilla compatible (Raydric para melee, Raydric Archer para ranged, Poporing para saltarines, Cramp para terrestres, Creamy para voladores y Crystal para flotantes). Las direcciones del ACT se conservan, pero si el personaje de origen solo tiene una vista, esa misma imagen base se utiliza como materia prima para todas las direcciones. La salida debe validarse visualmente en el cliente Ragnarok Online.


## Compatibilidad ACT 2.3 (6.30.0)

La capa ACT 2.3 tiene 32 bytes: el multiplicador uniforme se lee en +20, la rotación en +24 y el banco SPR en +28. Desde 2.4 se leen dos escalas y los siguientes campos se desplazan. Se comparten estas reglas entre lectura, medición, previsualización, extracción, diagnóstico y escritura. El parser admite tanto ACT 2.3 con tabla de anclajes como la variante legacy sin ella; no reinterpreta referencias inválidas cuando hay ambigüedad.

Algunas herramientas antiguas escribieron tipo 1 en capas de ACT 2.3 sin anclajes que solo contienen celdas indexadas. Si no existe banco RGBA y el índice existe en el banco indexado, se identifica esa anomalía; la escritura normaliza el tipo a 0 y registra cuántas referencias se corrigieron. Los originales no se modifican. La escala uniforme se modifica una sola vez: los bytes de rotación, eventos, tiempos y anclajes no se confunden con un segundo factor. En ACT con dos escalas se mantiene el comportamiento anterior.

Referencia de estructura: [Ragnarok Research Lab – ACT File Format](https://ragnarokresearchlab.github.io/file-formats/act/). Se han comprobado archivos sintéticos con y sin anclajes, bancos indexados y RGBA, y la lectura de la prueba antigua suministrada (30 px de altura visible, 40 acciones, 2.040 fotogramas; no se recreó el recurso).
