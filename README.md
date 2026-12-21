# HikariRO Mob & NPC Creator

## Historial de cambios
### 6.31.0

- Recuperación selectiva de la preparación gráfica clásica (motor anterior a 6.21): muestreo por vecino más próximo en pixel art original y límite de textura de 128 px, combinado con el rig actual y el remuestreo premultiplicado cúbico en interiores opacos de ilustraciones detalladas. Elección automática, sin nueva opción de menú.
- El primer reposo visible conserva la pose base sin deformación; si existe una animación original etiquetada, se respetan sus poses en el gesto y dirección correspondientes. Se conservan los colores del pixel art en el rig, antes de la cuantización indexada.
- La mayor resolución de trabajo solo se usa cuando la fuente la aporta; puede aumentar los bytes por celda, pero no el presupuesto SPR, fotogramas ACT, intervalos ni altura visible calibrada. Se mantiene la lectura ACT 2.3 con/sin anclajes y la exportación ACT 2.5 del constructor de plantillas.
- Aplicado a las tres rutas de ilustraciones propias/reutilizables. La identificación por nombre, autorización, caché y tratamiento de referencias pendientes se mantienen. No requiere IA ni dependencia nueva. Ver [MEJORA_GRAFICA.md](docs/MEJORA_GRAFICA.md).

### 6.30.0

- Mejora del motor ilustrado de diseños originales: reutilización acotada de poses observadas en una animación original con gesto explícito (solo su acción y dirección), selección de la figura completa entre hasta 24 poses de una referencia animada, preparación al límite de resolución en una sola reducción, deformación y proyección combinadas en un único muestreo premultiplicado y recuperación conservadora de contraste interior (sin modificar alfa ni añadir colores fuera del rango local).
- La paleta indexada se cuantiza sin utilizar la entrada transparente como color candidato para píxeles opacos. Evita sustituir contornos negros por colores ajenos.
- Compatibilidad ACT 2.3: lectura de la escala uniforme, rotación y banco SPR correctos, con/sin tabla de anclajes; normalización de referencias legacy con tipo incorrecto solo si el banco RGBA está vacío y el índice existe en el banco indexado. Se conservan rotaciones, eventos, intervalos y anclajes; se valida antes de publicar.
- No se cambia el menú, el presupuesto SPR, el número de fotogramas ACT de las plantillas ni la calibración común Tarou/Rattata y C. Raydric. Las fichas de personajes de juegos conocidos siguen siendo informativas. La mejora gráfica no usa IA de pago ni genera reproducciones de sus recursos.
- Ver [MEJORA_GRAFICA.md](docs/MEJORA_GRAFICA.md) y [ARQUITECTURA_FORMATOS_SPR_ACT.md](docs/ARQUITECTURA_FORMATOS_SPR_ACT.md).

### 6.29.0

- El menú MOB / NPC EXISTENTE vuelve a tener únicamente **ESCALADO 2X**, **TAMAÑO REAL** y **NUEVO DESDE PLANTILLA**; la mejora gráfica se incorpora automáticamente a la preparación del motor ilustrado. Selección automática de plantilla sin confirmación adicional cuando existe un perfil compatible.
- Las tres entradas (SPR/ACT existente, nombre e imagen propia) comparten el rig, el filtro adaptativo de referencias pequeñas y el escalado final sin añadir celdas ni una segunda ampliación del SPR.
- Cada ejecución con una referencia elegible guarda las PNG únicas indexadas/RGBA y `ACT_PLAN.json` (bancos, referencias, geometría, fotogramas, tiempos y ACT exacto) en `PROYECTOS/<mob>/.../ANIMACIONES`; se valida antes de sustituir `RESULTADOS/<mob>.spr/.act`.
- El catálogo reconocido se consulta por nombre/alias, solo como identificación: no se recrean recursos gráficos de personajes de juegos de terceros. Sin referencia apta se mantiene pendiente, no se genera un sustituto.
- Se conserva la calibración Tarou/Rattata y C. Raydric; no requiere servicios de IA. Consulta [MEJORA_GRAFICA.md](docs/MEJORA_GRAFICA.md).

### 6.28.0

- **MEJORA GRÁFICA** compara tres filtros locales sobre la misma celda SPR: píxel original 2x, bordes adaptativos y suavizado conservador. Para diseños originales propios permite exportar el filtro elegido, individualmente o en lote, sin buscar imágenes ni utilizar IA. Para personajes de juegos reconocidos la comparación es únicamente visual en pantalla.
- Se preservan la máscara de transparencia, la paleta indexada, la cantidad de imágenes SPR, los conteos ACT originales y los tiempos, índices y geometría proporcional de las animaciones. Se rechazan texturas incompatibles y salidas con referencias inválidas antes de sustituir resultados.
- Calibración global revisada con **Tarou/Rattata: 30 cm = 22 px visibles** y **C. Raydric/Onix: 880 cm = 164,125 px visibles**. El extremo inferior de 20 cm equivale a 20,327941 px. Volver a ajustar todo el catálogo para no mezclar escalas.
- Consulta [MEJORA_GRAFICA.md](docs/MEJORA_GRAFICA.md) para el alcance, los filtros y sus límites. No integra filtros en el cliente de juego.

### 6.27.0

- **NUEVO DESDE PLANTILLA** y **CREAR DESDE CERO → Buscar ilustración por nombre** identifican el nombre completo del mob, limpian prefijos técnicos, normalizan acentos y aprovechan los alias de catálogo y los definidos en `ALIAS_REFERENCIAS.json`.
- Wikimedia Commons y Openverse: coincidencia estricta de nombre/alias, preferencia por una figura completa y aislada, comprobación de transparencia y resolución visible, descarte de mosaicos, referencias ajenas y material no elegible. El manifiesto registra criterios, puntuaciones, búsquedas, resultados y descartes.
- Si falta una referencia original apta, queda **PENDIENTE REF.**; no se sustituye por un concepto genérico ni se sobrescribe una salida anterior. Los personajes de juego reconocidos se identifican por nombre y alias únicamente a efectos de catálogo, sin descargar sus ilustraciones ni generar reproducciones.
- **Diseño original procedural** queda como elección explícita e independiente en CREAR DESDE CERO. No es una alternativa silenciosa al modo ilustrado.
- No se cambia la calibración real, los perfiles de movimiento, el rig, el presupuesto SPR ni los tiempos ACT. El procesamiento local no depende de IA de pago.

### 6.26.0

- **NUEVO DESDE PLANTILLA** y **CREAR DESDE CERO → Ilustración automática** buscan una ilustración reutilizable por nombre. Wikimedia Commons y Openverse funcionan sin servicios de IA de pago. Se reutilizan las referencias propias y la caché. Los identificadores de personajes conocidos buscan conceptos independientes por familia de locomoción, no su arte oficial.
- Nuevo rig 2D local: aisla una figura, estima pivotes y zonas articuladas según la silueta y el arquetipo y deforma la ilustración con OpenCV. Las vistas no observadas se aproximan mediante espejos/proyecciones; no reconstruye una vista posterior real. Las tres rutas de creación comparten el motor.
- Si no hay una imagen elegible, está repetida en el lote, no es apta para el rig o falla la red, se usa el generador procedural original. El informe indica si se utilizó una ilustración o la alternativa; guarda fuente, autor, licencia, rig y vistas.
- Se mantienen la selección de plantilla por mob, la calibración real común, los intervalos y conteos ACT exactos y los límites SPR de cada banco. Sin modificar ENTRADA ni depender de suscripciones, cuotas de IA o modelos generativos.
- Ver [MOTOR_ILUSTRACIONES.md](docs/MOTOR_ILUSTRACIONES.md) para el flujo completo y sus limitaciones.

### 6.25.0

- **NUEVO DESDE PLANTILLA** analiza automáticamente hasta ocho vistas del SPR/ACT de ENTRADA: familia cromática, proporción general y densidad visual. No reutiliza sus píxeles, contornos, paletas exactas ni rasgos identificativos.
- Nuevo motor de anatomías orgánicas originales (tres morfologías por cada familia de locomoción), con paletas propias orientadas por esas categorías. El identificador sigue siendo una semilla y no una instrucción para reproducir personajes.
- Búsqueda gráfica auxiliar automática de conceptos genéricos con Wikimedia Commons y Openverse, sin IA ni suscripciones. El lote limita la búsqueda a una por familia y reutiliza la caché; usa consultas rápidas, sin esperas de reintento en este modo. Solo se extraen categorías generales de material elegible. Un fallo de conexión, cuota o falta de referencias no bloquea la generación.
- Si falta un input visual válido, se usa una categoría de la referencia genérica disponible o una alternativa procedural propia. El informe indica explícitamente el origen del perfil y el resultado de la búsqueda.
- Se conserva el mismo menú, la calibración real, las plantillas y los máximos SPR/ACT. La interfaz activa la búsqueda auxiliar automáticamente; la API permite ejecutar de forma exclusivamente local con `online_guidance=False`.

### 6.24.1

- El menú MOB / NPC EXISTENTE se reduce a **ESCALADO 2X**, **TAMAÑO REAL** y **NUEVO DESDE PLANTILLA**, tanto en modo individual como masivo.
- La generación masiva procedural usa siempre la variante 0: cada identificador tiene su propio diseño. Al regenerar un mob individual con un diseño anterior válido, se puede repetir o generar un diseño alternativo sin introducir números.
- La generación masiva con imágenes se traslada a **CREAR DESDE IMAGEN → GENERAR LOTE DESDE REFERENCIAS**. CREAR DESDE CERO conserva el modo de referencia gráfica y su actualización online. Las demás operaciones reutilizan las alturas y referencias guardadas; consultan solo si falta un dato necesario.
- No se modifica el motor procedural, la calibración real, las plantillas, ni el límite SPR/ACT.

### 6.24.0

- **Nuevo desde plantilla (procedural)** y **Crear desde cero** generan por defecto diseños originales locales, sin imágenes externas, IA ni consultas a buscadores.
- Motor articulado proyectado a ocho direcciones, con seis familias de locomoción y tres morfologías por familia. La semilla depende únicamente del identificador, arquetipo y variante: no reconstruye personajes de juegos ni reutiliza sus píxeles.
- Animaciones de reposo, desplazamiento, ataque, daño y caída; gestos propios para acciones adicionales. Se preservan exactamente el número de acciones, fotogramas, huecos e intervalos ACT de la plantilla. Cupos SPR por banco, deduplicación, RLE y escala real común permanecen vigentes.
- La altura procede del catálogo local o de la caché; en criaturas nuevas sin dato local se introduce explícitamente la altura de diseño. No se busca en Internet en modo procedural.
- Se añade una variante reproducible (0–999999), ficha JSON de parámetros y hoja PNG con ocho vistas en PROYECTOS. El SPR/ACT final conserva el nombre de salida elegido.
- El modo secundario **Nuevo desde referencia gráfica** conserva la búsqueda Wikimedia/Openverse y la importación autorizada. CREAR DESDE IMAGEN mantiene su funcionamiento. La calidad y semántica visual deben revisarse en el cliente.

### 6.23.0

- Buscador alternativo Openverse, usando su API pública v1 sin claves ni servicios de IA. Se consulta automáticamente cuando Wikimedia Commons no proporciona una ilustración apta; Openverse indexa varias colecciones.
- Filtros CC0/CC BY e ilustraciones, coincidencia de nombre y exclusión de material de juegos, fotos y resultados no relacionados. Se registra buscador, colección, autor y ficha de origen. Los metadatos de Openverse deben verificarse en origen antes de distribuir.
- Reintentos y pausas independientes para Wikimedia y Openverse; se respetan los límites de consulta y se reutilizan las referencias en caché.
- Los mobs que necesitan referencias propias/autorizadas se contabilizan como pendientes y no como errores de generación. La creación no realiza consultas inútiles para copiar personajes conocidos de juegos de terceros. Las búsquedas de catálogo siguen siendo solo informativas.
- Se preservan las plantillas, los límites SPR, los intervalos ACT y la calibración real.

### 6.22.1

- Reintentos limitados ante saturación de Wikimedia, pausa temporal de consultas si sigue sin responder y mensajes separados para caída del servicio, ausencia de material y referencia autorizada requerida.
- Los manifiestos vacíos, incluidos los antiguos, ya no impiden repetir una búsqueda. Las referencias gráficas válidas siguen reutilizándose.
- CREAR DESDE IMAGEN incorpora **IMPORTAR CARPETA DE REFERENCIAS**: asocia los archivos propios o autorizados a los SPR/ACT de ENTRADA por nombre exacto, alias o identificador, sin modificar los originales. Las coincidencias múltiples y ausentes se muestran como pendientes.
- La generación mantiene la misma calibración y estructura de plantilla; no se copian sprites de juegos ni se requiere un servicio de IA.

### 6.22.0

- Unificación de NUEVO DESDE PLANTILLA (individual y masivo), CREAR DESDE CERO y CREAR DESDE IMAGEN: nueva referencia visual, plantilla, generación local, compactación y tamaño real.
- Búsqueda por nombre y alias en Wikimedia Commons; se admiten ilustraciones originales CC0/CC BY con procedencia registrada y referencias propias/autorizadas importadas desde PC o URL HTTPS.
- El catálogo de personajes de juegos de terceros sirve para identificar nombres y alturas, no para copiar sus sprites. No se reutiliza el SPR de ENTRADA si faltan referencias; el informe identifica qué mob necesita material.
- Se activa CREAR DESDE IMAGEN. El procesamiento se efectúa en el PC sin servicios de IA.

### 6.21.3

- **NUEVO DESDE PLANTILLA** genera y adapta automáticamente a tamaño real, tanto para el mob seleccionado como para todos los SPR/ACT. Se elimina el submenú redundante de TAMAÑO REAL, que ahora escala directamente el original sin reconstruirlo.
- Las 151 alturas del catálogo de Pokédex están disponibles localmente en `ALTURAS_POKEMON.json` (datos de PokéAPI, en centímetros). Se reutiliza una altura válida ya almacenada; solo se consulta Internet si no hay dato local o se solicita actualizar referencias.
- El SPR compacto no se vuelve a ampliar; el tamaño real se aplica mediante ACT según la calibración común. La pareja sin escalar queda en una carpeta temporal y no se publica en RESULTADOS.
- El informe registra altura física, fuente, tamaño visible objetivo y obtenido, y cantidad de resultados ajustados a tamaño real. Si no puede obtenerse una altura válida, no se genera una salida sin calibrar.

### 6.21.2

- El informe distingue los SPR/ACT estructuralmente validados y pendientes de revisión visual de los resultados con incidencias reales. La generación desde plantilla ya no cuenta automáticamente como incompleta.
- El resumen masivo conserva los errores y las incidencias de validación. Se muestran los indicios de diagnóstico (acciones estáticas, vacías, secuencias repetidas o direcciones reutilizadas) sin presentarlos como una prueba visual dentro del cliente.
- El informe copiado utiliza saltos de línea reales, oculta campos de escala no aplicables y muestra las dimensiones máximas de las celdas generadas.
- No se cambia el motor de animación, los límites SPR, la compresión, los tiempos ACT ni la calibración física de 6.21.1.

### 6.21.1

- Las imágenes SPR de la plantilla pasan a ser un límite máximo por banco, no un número obligatorio. No se crean celdas de relleno ni se dejan imágenes sin referencia ACT.
- Se recorta la transparencia exterior de cada pose y se conserva la posición del centro de la capa ACT, incluida la paridad del lienzo. Las poses que solo se desplazan reutilizan una imagen SPR; se conserva su movimiento en los offsets ACT. También se eliminan duplicados después de cuantizar.
- Los SPR se exportan como 2.1 (RLE) si todos los tamaños comprimidos son representables y el archivo resulta menor; en otro caso se usa 2.0. No se modifica la resolución de la pose para ahorrar bytes.
- Los ACT conservan acciones, frames (incluidos vacíos) e intervalos. El diagnóstico considera la posición y geometría de capas, no solo el índice SPR; el compositor de vista previa respeta el centro ACT.
- Al regenerar desde plantilla y adaptar a tamaño real no se duplica de nuevo el tamaño de las texturas compactas: se ajusta mediante ACT. El escalado de SPR/ACT existentes conserva su comportamiento anterior.
- El informe muestra el peso SPR real, formato, celdas usadas frente al límite y el resultado de la comprobación temporal.

### 6.21.0

- NUEVO DESDE PLANTILLA clasifica automáticamente cada mob del lote mediante perfiles locales editables: cuerpo a cuerpo, distancia, saltarín, terrestre, volador y flotante.
- Se incorporan los 151 identificadores del catálogo inicial de Pokémon; los casos con morfología aproximada quedan señalados. Un mob desconocido sin regla compatible se informa sin bloquear el resto del lote.
- Se reutilizan las poses del SPR/ACT de ENTRADA y se transfiere el movimiento mediante OpenCV en el PC, sin descargar referencias, IA ni servicios externos.
- El nuevo constructor conserva exactamente la cantidad de imágenes de cada banco SPR, los índices de acción, la cantidad de fotogramas por acción, los fotogramas vacíos y los intervalos ACT de la plantilla. Compone una capa por fotograma visible; no replica las capas, eventos, sonidos ni anclajes originales.
- Se reutilizan poses similares para respetar el presupuesto SPR y se informa de las celdas sobrantes. La coincidencia estructural no implica que la animación anatómica esté verificada.
- El escalado a tamaño real puede regenerar con el perfil individual sin modificar la calibración 6.20.2.

### 6.19.0

- Se elimina la deformación global de una pose de reposo usando los bounding boxes de todos los frames de Raydric/plantilla: ese método generaba cientos de imágenes que parecían frames, pero no contenían movimiento anatómico real y podían recortarse.
- La plantilla elegida se valida y queda registrada como referencia de arquetipo, pero sus índices ACT no se asignan a reposo/caminar/ataque/daño/muerte sin un perfil semántico verificado.
- La salida provisional utiliza 5 grupos x 8 direcciones y solo rellena acciones con clips independientes reales.
- Las acciones/direcciones ausentes permanecen vacías; nunca se rellenan con poses de reposo. El resultado se marca incompleto en lugar de simular una animación.
- Se añade una prueba para impedir que caminar, atacar, recibir daño o morir reutilicen silenciosamente la pose idle.

### 6.18.0
- Se reorganiza la ventana principal con un divisor vertical ajustable entre el espacio de trabajo y el panel de actividad.
- El estado actual, la barra de progreso y el registro quedan agrupados en una zona informativa más visible, con desplazamiento vertical del log.
- Se elimina la versión repetida de la cabecera visual; la versión se conserva en los metadatos de la aplicación.
- Se actualiza la identidad visible a HikariRO Mob & NPC Creator y se amplían los textos para incluir mobs y NPC.
- Se incorpora la carga asíncrona del logo oficial desde hikariro.com, guardándolo en PROYECTOS/ASSETS para reutilizarlo. Si no hay conexión, permanece visible el nombre de marca y la aplicación sigue funcionando.

### 6.16.4
- NUEVO DESDE PLANTILLA y CREAR DESDE CERO transfieren ahora los fotogramas visibles de cada acción del ACT seleccionado al personaje nuevo; ya no se limitan a reutilizar las poses de entrada en los primeros slots.
- La transferencia utiliza flujo óptico denso Farneback para aplicar el movimiento local de cada fotograma de plantilla a los píxeles del personaje nuevo, conservando índices, secuencias e intervalos ACT.
- Se incluyen todas las acciones con fotogramas visibles, también las acciones especiales de plantillas grandes como Poporing; no se asignan nombres semánticos sin verificar el perfil.
- El informe identifica el método como retargeting 2D por flujo óptico. No copia píxeles de la plantilla ni comprende anatomía; requiere una morfología compatible y validación visual en el cliente RO.
- Se añade una prueba que verifica que dos acciones de plantilla con geometrías diferentes producen secuencias distintas en el personaje nuevo.

### 6.16.3
- El mapeo de plantillas informa explícitamente qué grupos semánticos (incluida muerte) carecen de referencias reales.
- Las acciones posteriores a los primeros 40 slots se registran como acciones especiales sin perfil semántico validado; no se les inventa una función por su índice.
- El informe de generación incorpora el perfil de acciones conocido, el mapeo aplicado, los grupos ausentes y las acciones especiales pendientes. La generación sigue marcada incompleta si faltan secuencias o hay acciones vacías.

### 6.16.2
- CREAR DESDE CERO permite seleccionar una plantilla oficial SPR/ACT, igual que NUEVO DESDE PLANTILLA.
- La plantilla aporta el número de acciones, los fotogramas por acción y los intervalos ACT; las imágenes del mob oficial no se copian al nuevo personaje.
- Ambos flujos comparten la preparación de referencias, el mapeo de secuencias y el constructor/validador SPR 0x0201 + ACT 2.5.
- Se elimina la diferencia obsoleta por la que CREAR DESDE CERO generaba siempre un ACT genérico de 40 acciones.

### 6.16.1
- Se añade un botón para copiar el informe completo del procesamiento masivo, con resumen, estado por mob, rutas SPR/ACT y motivos de los incompletos/errores.
- Se añade una vista previa bajo demanda del mob seleccionado, en una ventana independiente para no reducir el espacio del listado ni del registro.
- Cada reconstrucción verifica que el ACT de salida conserve el número de acciones y frames extraídos y que no contenga referencias SPR inválidas; cualquier discrepancia se marca como incompleta.

### 6.16.0
- MOB EXISTENTE vuelve a utilizar el SPR/ACT del mob seleccionado como fuente real de movimiento; no sustituye sus animaciones por referencias estáticas de Internet.
- La extracción conserva todos los índices de acción del ACT, sin limitarse a cinco grupos ni a 40 acciones.
- Cada acción original se reconstruye por separado y los fotogramas comparten un lienzo común para mantener estable el punto de apoyo y evitar saltos al caminar o atacar.
- Se corrige la lectura del tipo de sprite en las capas ACT 2.4/2.5: el campo de flags ya no se interpreta erróneamente como tipo SPR.
- El constructor genera ACT con el número real de acciones recibido; la creación desde cero usa una plantilla oficial seleccionada.
- Las acciones sin fotogramas visibles se informan como incompletas y no se rellenan con poses de reposo falsas.

### 6.15.3
- Se elimina la generación de caminar, ataque, daño y muerte mediante rotaciones, escalados, tintes y deformaciones de una imagen estática.
- Se conservan únicamente los fotogramas reales de la referencia animada; las vistas no disponibles no se espejan ni rotan artificialmente.
- Las acciones y direcciones ausentes usan fallbacks explícitos del ACT y se marcan como animación incompleta; no se presentan como movimientos reales.

### 6.15.2
- La creación desde PNG exporta SPR 0x0201 con compresión RLE, en lugar de SPR 0x0200 sin compresión.
- La creación desde PNG exporta ACT 0x0205 con capas de 44 bytes y tabla de anclajes por frame.
- El lector ACT admite las dos variantes ACT 2.4 observadas: capas de 40 bytes sin anclajes y capas de 36 bytes con tabla de anclajes; ACT 2.5 usa capas de 44 bytes con tabla de anclajes.
- Se incorporan pruebas de lectura de las parejas oficiales de PLANTILLAS y de los nuevos formatos de salida.


### 6.15.1
- `RESULTADOS` contiene exclusivamente los archivos finales `.spr` y `.act`, listos para copiar al servidor.
- Los informes de validación de la creación desde PNG se guardan en `PROYECTOS/CREAR_<nombre>/VALIDACION_GENERACION.json`.
- La interfaz comprueba colisiones únicamente contra los SPR/ACT finales; los JSON de diagnóstico no aparecen en `RESULTADOS`.

### 6.15.0
- Se incorpora una consulta del catálogo de Ragnarok Online de The Spriters Resource para identificar mobs por nombre y ofrecer enlaces a sus fichas.
- La búsqueda normaliza prefijos técnicos, separadores y acentos, y prioriza coincidencias exactas para reducir falsos positivos.
- Solo se guardan nombres, puntuaciones y enlaces en `SPRITERS_RESOURCE_CATALOGO.json`; no se descargan ni incorporan imágenes de esa web al SPR/ACT.
- Se conserva la búsqueda de referencias visuales existente como fuente independiente para la generación automática.
- El informe de cada mob incluye las coincidencias del catálogo y la advertencia de uso/licencia.


### 6.14.2
- Se limita a cuatro el número de fotogramas seleccionados de GIFs de referencia largos, distribuidos a lo largo del ciclo y eliminando duplicados consecutivos.
- Se reducen los ciclos procedurales por dirección a 3 frames de caminar, 3 de ataque, 2 de daño y 3 de muerte.
- Para un GIF largo, la preparación genera aproximadamente 120 imágenes SPR únicas en el flujo automático (32 de reposo y 88 procedurales), en lugar de replicar decenas de frames en ocho direcciones.
- El informe registra los frames disponibles, los seleccionados y una estimación del total generado.


### 6.14.1
- Si ya existe un SPR/ACT generado, la interfaz pregunta si se desea sobrescribirlo o guardar con otro nombre; cancelar detiene la operación.
- La sobrescritura afecta únicamente a RESULTADOS y los datos de trabajo del proyecto; nunca modifica los SPR/ACT originales de ENTRADA.
- La generación directa desde PNG permite reemplazar una salida existente al confirmar desde la interfaz.


### 6.14.0
- Nuevo resolvedor automático de identidad: mobs `Poke_NNN_*` se resuelven por número de Pokédex y descargan sprites animados/estáticos desde archivos raw del repositorio público de sprites, sin consultar API.
- Para mobs genéricos, las referencias de Wikimedia se ordenan por coincidencia textual del título y se descartan resultados sin relación con el nombre (evita falsos positivos como vagones de tren).
- Se priorizan GIF animados sobre imágenes estáticas al preparar los frames; se conserva el ciclo de origen cuando existe.


### 6.13.0
- MOB EXISTENTE guarda el nuevo SPR/ACT en RESULTADOS conservando exactamente el nombre base del SPR de ENTRADA; permite regenerar esa salida sin añadir sufijos.
- Se añade protección de cuantización para evitar frames SPR vacíos cuando los píxeles opacos terminan asignados al índice transparente; si el PNG no contiene contenido visible se cancela con un error específico.
- Se reduce el espacio vertical de los paneles de creación y se amplía el registro inferior para mostrar más actividad.


### 6.12.0
- Se descartan automáticamente PNGs completamente transparentes antes de construir el SPR, evitando frames vacíos por referencias/GIFs o transformaciones.
- Se recortan los márgenes transparentes de cada frame y se informa en el registro cuando se descarta una imagen vacía.
- Se amplía la zona visible del registro de actividad y se compactan cabecera, pestañas y filas de la lista de mobs.

### 6.11.0
- MOB EXISTENTE ya no extrae ni reutiliza frames, acciones o direcciones del SPR/ACT de ENTRADA: usa el nombre del mob para buscar referencias y crear un sprite nuevo desde cero.
- MOB EXISTENTE y CREAR DESDE CERO comparten el mismo generador basado en referencias visuales; solo cambia el nombre/sufijo de salida.
- Búsqueda Wikimedia ampliada: se elimina el filtro restrictivo `filetype:bitmap`, se admiten respuestas de búsqueda con distintas estructuras y se registran los errores/consultas realizadas.
- Las salidas repetidas reciben un sufijo incremental para evitar que una ejecución anterior bloquee el siguiente proceso.
- Los informes distinguen explícitamente que el SPR/ACT original no se ha usado como plantilla ni como fuente de animación.

### 6.10.0
- Simplificación de la interfaz: MOB EXISTENTE muestra únicamente PROCESAR MOB SELECCIONADO y PROCESAR TODOS LOS MOBS; CREAR DESDE CERO muestra únicamente PROCESAR MOB.
- Ambos modos ejecutan un flujo único: búsqueda online de referencias, preparación de PNG de animación y generación de SPR/ACT nuevos.
- La creación desde cero prepara localmente los fotogramas reales de las referencias encontradas; no inventa movimientos cuando no existe una animación de origen.

### 6.9.0
- Procesamiento masivo sin IA ni API: busca referencias web y reconstruye los SPR/ACT a partir de fotogramas reales compuestos desde las capas de cada frame ACT original.
- El SPR/ACT original se usa como fuente de identidad y movimiento, nunca como plantilla de salida ni se sobrescribe.
- Distribuye los frames recuperados en cinco grupos de ocho direcciones y genera un par SPR/ACT nuevo.
- Guarda un informe por mob con referencias, frames extraídos, acciones/direcciones ausentes, fallbacks y validación visual.
- Los movimientos que no existen en los recursos de origen no se inventan; quedan señalados como incompletos.

### 6.8.0
- Diagnóstico de animaciones SPR/ACT: acciones vacías o estáticas, secuencias repetidas y referencias SPR inválidas.
- Importación universal de secuencias PNG organizadas por acción y dirección para crear SPR/ACT sin plantilla.
- El programa informa de acciones y direcciones que usan frames de fallback; no declara completa una animación sin movimiento visual detectado.
- En el modo de mob existente se puede generar un nuevo SPR/ACT desde PNG sin modificar el original.
- Búsqueda de frames con extensiones PNG no sensibles a mayúsculas y orden natural de nombres.


Aplicación de escritorio para crear y revisar sprites SPR/ACT de mobs, NPC y personajes de Ragnarok Online (rAthena).

## Documentación técnica de SPR/ACT

La referencia principal sobre cómo se relacionan los dos formatos, sus estructuras, versiones admitidas, reglas de transformación y validaciones obligatorias está en:

- **[Arquitectura técnica SPR + ACT](docs/ARQUITECTURA_FORMATOS_SPR_ACT.md)** — explica cómo las capas ACT apuntan a imágenes SPR, cómo se componen las animaciones y qué debe conservar cada operación.
- [Tamaño físico y generación desde plantilla](docs/MEJORAS_ESCALADO_Y_PLANTILLA.md) — reglas específicas de esas operaciones.


## Versión 6.17.0

- Selector de arquetipo de animación para las operaciones NUEVO DESDE PLANTILLA y CREAR DESDE CERO.
- Raydric queda como plantilla predeterminada para mobs humanoides de combate cuerpo a cuerpo.
- Raydric Archer queda como plantilla predeterminada para mobs humanoides de ataque a distancia.
- Poporing queda reservado como plantilla especializada para criaturas saltarinas o tipo slime.
- La selección sigue siendo editable y permite elegir cualquier pareja SPR/ACT oficial disponible.
- La selección predeterminada no sustituye silenciosamente una plantilla ausente por otra locomoción incompatible.
- El catálogo sigue detectando PLANTILLAS_MOB y PLANTILLAS_NPC; las plantillas NPC no se ofrecen como patrón predeterminado para mobs.

## Versión 6.16.0

- Procesamiento de mobs existentes SPR/ACT conservando todos los índices de acción y fotogramas originales, sin alterar los originales.
- Procesamiento masivo reconstruye pares SPR/ACT a partir de las capas de animación reales del ACT original.
- Diagnóstico de animación para detectar acciones vacías, acciones con un solo frame visual, referencias SPR inválidas y secuencias de acciones repetidas.
- El diagnóstico no asigna nombres universales a los índices ACT: informa por índice porque la semántica puede depender del tipo de sprite y del cliente.
- Búsqueda individual y masiva de referencias visuales desde Wikimedia Commons, conservando el origen y la licencia disponible.
- Búsqueda inteligente por nombres técnicos como `Poke_004_Salameche`, con alias localizados como `Charmander`.
- Creación autónoma SPR 0x0201 + ACT 2.5, sin reutilizar una plantilla visual.
- Importación universal de PNG organizados por acciones y direcciones.
- Validación de referencias entre capas ACT e imágenes SPR antes de exportar.
- Informe JSON con las acciones y direcciones que usan secuencias de fallback. No se presentan como animaciones completas las acciones que faltan.

## Inicio

En Windows 10/11, instala Python 3.10 o superior y ejecuta `INICIAR.bat`.

## Interfaz y procesamiento

### MOB EXISTENTE
La pestaña muestra la lista de SPR/ACT de `ENTRADA` y solo dos botones:
- **PROCESAR MOB SELECCIONADO**
- **PROCESAR TODOS LOS MOBS**

Este modo utiliza el SPR/ACT original como fuente de animación. Extrae todas las acciones y fotogramas definidos por el ACT, sin limitarse a 40 acciones o cinco grupos, y reconstruye el par manteniendo un lienzo común y los intervalos de cada acción. El SPR/ACT original nunca se sobrescribe; el nuevo par se guarda en `RESULTADOS` con el mismo nombre base. Las acciones sin fotogramas visibles se informan como incompletas.

#### Tamaño real adaptado al juego (6.20.2)

El modo **TAMAÑO REAL** usa dos referencias globales: 30 cm físicos (Rattata) = silueta medida de Tarou (22 px visibles) y 880 cm físicos = silueta de C. Raydric (164,125 px visibles); de esa recta se deduce el extremo inferior de 20 cm = 20,327941 px visibles. La altura visual se interpola linealmente entre ambos extremos, manteniendo las diferencias de altura proporcionales, sin bonificaciones individuales. Se mide la figura visible a partir de los SPR/ACT, no su lienzo completo.

Para evitar texturas sobredimensionadas, se mantiene el SPR original o se amplía únicamente 2x cuando el formato lo permite y ninguna celda nueva supera 256 px. El ACT aplica el resto de la escala visual sin reconstruir las animaciones. El modo **ESCALADO 2X** sigue funcionando igual.

La configuración compartida se encuentra en `ESCALA_TAMANO_REAL.json`. Si se modifica el intervalo o se incorpora una criatura fuera de sus extremos, hay que regenerar todos los resultados de tamaño real para no mezclar escalas. Se debe validar el resultado en el cliente.

Más información: [Tamaño físico y animaciones desde plantilla](docs/MEJORAS_ESCALADO_Y_PLANTILLA.md#escalar-a-tamaño-real).

#### Nuevo desde plantilla (6.27.0)

El botón **NUEVO DESDE PLANTILLA** crea una criatura original y ajusta automáticamente la altura de diseño a tamaño real, usando la misma calibración global que **TAMAÑO REAL**. El catálogo inicial de 151 identificadores dispone de alturas locales; se conservan como dimensiones de diseño, sin recrear su apariencia. Si falta la altura de otra criatura, se reutiliza la caché o se solicita una altura manual, sin conexión.

En el procesamiento masivo no se solicita un arquetipo común: cada mob selecciona su plantilla compatible. En el procesamiento individual se propone la selección automática y se permite cambiarla manualmente. Si falta una ilustración elegible, el mob queda pendiente y conserva cualquier resultado previo.

| Perfil | Plantilla predeterminada |
|---|---|
| Cuerpo a cuerpo | Raydric |
| A distancia | C. Raydric Archer |
| Saltarín | Poporing |
| Terrestre / cuadrúpedo | Cramp |
| Volador | Creamy |
| Flotante / acuático (aproximación) | Crystal 1 o 2 |

La clasificación utiliza `PERFILES_MOBS.json`, el identificador de catálogo o reglas de nombre conservadoras; no deduce el tipo de ataque del servidor ni comprende anatomía. Se pueden definir excepciones por nombre y ampliar las plantillas. El motor busca una ilustración original reutilizable por nombre completo y alias. Se comprueba la coincidencia del título, la procedencia y la figura aislada. Para identificadores de personajes de juegos conocidos, consulta solo fichas informativas por nombre, sin reconstruir el personaje. Si no existe material apto o falla el proveedor, queda pendiente en el informe; no se cambia su apariencia por un diseño genérico.

Se conserva como máximo el presupuesto SPR por banco y toda la secuencia temporal ACT de la plantilla. Se recorta la transparencia, se reutilizan poses idénticas con sus offsets ACT y se emplea RLE si reduce el peso. Las capas se sustituyen por poses del rig 2D de la ilustración; nunca se reutilizan píxeles de ENTRADA. La ilustración aporta una única vista observada; el resto son aproximaciones. Las animaciones quedan pendientes de revisión visual. Consulta [la documentación de perfiles y plantillas](docs/MEJORAS_ESCALADO_Y_PLANTILLA.md#nuevo-desde-plantilla-animaciones).

### CREAR DESDE IMAGEN
Introduce el nombre, selecciona una imagen propia o que puedas adaptar (archivo del PC o URL HTTPS pública) y confirma la autorización. La imagen debe tener un fondo transparente o simple. Se valida, recorta y adapta a la plantilla de movimiento y al tamaño real. Se guarda una copia y su procedencia en PROYECTOS para reutilizarla por nombre en las rutas de referencia gráfica. Para procesar todas las parejas de ENTRADA con imágenes, utiliza **GENERAR LOTE DESDE REFERENCIAS** después de importar una carpeta de referencias.

Una única imagen aporta una única vista real: las demás direcciones y poses son aproximaciones mediante transferencia de movimiento 2D y necesitan revisión. No se generan perspectivas nuevas. Consulta [CREAR DESDE IMAGEN](docs/PLAN_CREAR_DESDE_IMAGEN.md).

### Catálogo de The Spriters Resource
En los flujos de consulta de catálogo (no en el motor procedural), Mob_Create consulta el catálogo de Ragnarok Online para localizar fichas de enemigos y otros recursos por nombre. Los resultados se guardan como metadatos y enlaces en `PROYECTOS/<mob>/REFERENCIAS_WEB/SPRITERS_RESOURCE_CATALOGO.json`; también se incluyen en el informe de procesamiento. Esta integración no descarga ni utiliza los archivos gráficos de la web.

**Importante:** The Spriters Resource indica que sus contenidos no pueden utilizarse en proyectos comerciales sin permiso escrito de los titulares. HikariRO tiene monetización, por lo que Mob_Create limita esta fuente a identificación y consulta. Para incorporar un sprite de allí será necesaria autorización de su titular. Consulta [sus condiciones de uso](https://www.spriters-resource.com/page/tou/).

### CREAR DESDE CERO
Escribe un nombre o identificador de diseño, elige el perfil/plantilla y proporciona una altura si no existe localmente. Por defecto el programa busca una ilustración original reutilizable por nombre y aplica el rig local. Si no encuentra una apta, informa de una referencia pendiente sin generar un sustituto. La hoja de vistas y el manifiesto están en PROYECTOS.

Opcionalmente selecciona **Diseño original procedural** para crear una criatura independiente, sin necesidad de una ilustración. Al regenerar un resultado procedural anterior puedes repetir o cambiar su variante. Las búsquedas de personajes de juegos de terceros no se usan para recrear sus imágenes. Los alias opcionales de diseños propios se documentan en [MOTOR_ILUSTRACIONES.md](docs/MOTOR_ILUSTRACIONES.md).

Ambos motores comparten el empaquetador SPR/ACT, el presupuesto de imágenes y la calibración real. La calidad visual y la semántica de acciones deben verificarse en el cliente RO. La generación procedural no es un sistema de IA ni reconstruye personajes conocidos.

En RESULTADOS se guardan las parejas SPR/ACT finales. Los informes y las vistas de revisión quedan en PROYECTOS. Consulta [la documentación del motor procedural](docs/MOTOR_PROCEDURAL.md).


## Pruebas

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

La validación automática comprueba estructura y variedad de referencias, pero la compatibilidad final debe verificarse en el cliente Ragnarok Online utilizado por el servidor.


## Retargeting de movimiento desde plantilla (6.20.0)

En el flujo opcional **Referencia gráfica** de las pestañas de creación (motor de retargeting 2D), el programa extrae las secuencias compuestas de cada índice ACT y conserva el número de acciones, el orden de fotogramas y los intervalos originales. La plantilla no aporta píxeles de color al sprite nuevo: se calcula un campo de flujo óptico denso (OpenCV Farneback) entre la pose neutra de referencia y cada fotograma, y ese campo de desplazamiento se aplica a la imagen del personaje nuevo.

El lienzo de salida se amplía a 160×160 para dejar margen a los desplazamientos y reducir recortes. Las secuencias se guardan como `action_NNN`, por lo que el constructor conserva los índices ACT originales. Se requiere `opencv-python-headless`.

**Límite importante:** el flujo óptico transfiere movimiento local 2D; no es un sistema de comprensión anatómica ni garantiza una pose natural para cualquier morfología. Debe usarse una plantilla compatible (Raydric para humanoides melee, Raydric Archer para humanoides ranged y Poporing para slimes saltarines). Las direcciones del ACT se conservan, pero si el personaje de origen solo tiene una vista, esa misma imagen base se utiliza como materia prima para todas las direcciones. La salida debe validarse visualmente en el cliente Ragnarok Online.
