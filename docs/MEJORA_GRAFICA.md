# Preparación gráfica automática (6.31.0)

La opción independiente MEJORA GRÁFICA de 6.28.0 se elimina del menú. El flujo único es **MOB / NPC EXISTENTE → PROCESAR SPR/ACT SELECCIONADO / TODOS → NUEVO DESDE PLANTILLA**. **CREAR DESDE CERO** por nombre y **CREAR DESDE IMAGEN** con material propio elegible usan el mismo motor. Se elige automáticamente la plantilla compatible, se identifica el nombre y sus alias, se busca una referencia original reutilizable o se usa la importada, se prepara la figura, se genera el rig local, se compacta el banco SPR y se calibra el ACT. No se recrean personajes de juegos conocidos: se identifican a efectos de catálogo y quedan pendientes sin sustituir sus archivos.

El filtro adaptativo Scale2x sustituye la antigua ampliación por vecino más próximo de las ilustraciones de hasta 64 px. Mantiene alfa y colores originales; las referencias con resolución suficiente pasan directamente al rig. No se amplía de nuevo el SPR compactado. No requiere IA ni consume cuotas de IA; la búsqueda puede requerir conexión y los servidores pueden fallar. La preparación gráfica no inventa detalles ni perspectivas observadas: una sola ilustración produce vistas 2D aproximadas.

## Recuperación selectiva del motor clásico (6.31.0)

El motor anterior preparaba cada figura a partir de sus píxeles y muestreaba la textura del personaje por vecino más próximo durante el retargeting. Se recupera este último método para pixel art original de alfa binario, hasta 64 colores visibles y hasta 128 px de lado. Las figuras con antialias o más colores usan interpolación cúbica en interior opaco y lineal en bordes transparentes; la máscara alfa conserva el muestreo lineal. La clasificación es heurística y se registra en el informe. Ambas rutas utilizan las transformaciones y el punto de apoyo del rig actual, no el flujo óptico antiguo de la plantilla ni sus píxeles.

El límite de preparación pasa de 104 a 128 px por lado (como en el antiguo retargeting). No se obliga a las referencias pequeñas a crecer hasta ese límite. La primera pose de reposo visible sin animación etiquetada se conserva directamente en la dirección observada; las vistas no observadas siguen siendo aproximaciones. Con animación etiquetada se mantiene la política de 6.30. Los colores y alfa binario del pixel art se preservan durante el muestreo; el SPR indexado final sigue sujeto a su paleta compartida de 255 colores opacos.

El número de celdas, las acciones, fotogramas, tiempos y calibración no cambian de política. Una celda de mayor resolución puede ocupar más bytes, aunque la compresión y deduplicación se conservan. ACT 2.3 sigue siendo una entrada compatible: el nuevo par generado utiliza ACT 2.5 con los conteos e intervalos heredados. La calidad visual debe comprobarse en el cliente; el método no reconstruye vistas ocultas. La búsqueda y el acceso a material reutilizable no cambian.

## Calidad de la referencia y textura (6.30.0)

Una referencia animada original puede comenzar con un fotograma pequeño o incompleto. El motor inspecciona hasta 24 instantes distribuidos por la animación, descarta composiciones separadas y usa la figura mejor resuelta y completa. El informe indica el fotograma seleccionado. Si el título/nombre del archivo de una animación original indica un único gesto (por ejemplo, idle, walk o attack), hasta 12 poses observadas se conservan solo para esa acción y su dirección nativa. El resto se genera por rig. Si no hay etiqueta inequívoca, no se asigna el bucle a ninguna acción. El presupuesto SPR y los intervalos de la plantilla prevalecen siempre.

El rig compone la transformación corporal y el campo articular inverso antes de muestrear la textura RGBA premultiplicada. Así evita la doble interpolación. Aplica una recuperación moderada de contraste solo dentro de la figura opaca, acotada al rango de colores vecinos, y mantiene intacta la pose neutral observada. La cuantización SPR excluye el índice 0 al buscar colores opacos (especialmente negro). La resolución real no aumenta ni se añaden celdas adicionales.

Una prueba sintética original con detalle interior mostró un incremento del contraste medio de gradientes de 85,36 a 88,31 en una pose deformada, aproximadamente 3,5 %. No es un índice universal de calidad ni permite inferir el resultado visual de personajes de terceros. La prueba antigua aportada solo se utilizó para inspección del formato ACT y medición, sin generar recursos de ese personaje.

## Material de creación

En la ejecución de PROYECTOS se conservan la referencia preparada, las vistas, el rig y ANIMACIONES/CELDAS (una PNG por celda única del SPR, no una por fotograma ACT). ACT_PLAN.json contiene la paleta original del banco generado, el formato, referencias de índices, intervalos, offsets, escalas y datos ACT exactos. El plan se actualiza al tamaño real antes de publicar el par en RESULTADOS. Se comprueba que las PNG coinciden con el SPR final y que los conteos de la plantilla y la altura visual se mantienen. El SPR/ACT previo no se sustituye si la generación o validación falla.

## Calibración Tarou/Rattata

Se mide la mediana de la altura visible de las animaciones en reposo, excluyendo transparencia y respetando capas y escala ACT. Tarou: 22 px visibles, 28 celdas SPR, 40 acciones y 512 fotogramas ACT. Referencia física de Rattata: 30 cm. Se conserva el máximo de C. Raydric (164,125 px a 880 cm).

La recta común es `22 + (altura_cm - 30) * (164.125 - 22) / (880 - 30)`. El mínimo de 20 cm resulta 20,327941 px. Rattata pasa de aproximadamente 28,10 a 22 px; no es una bonificación exclusiva. Es una adaptación lineal de diferencias, no una escala física 1:1. Si se regeneran tamaños, debe aplicarse la misma calibración a todo el catálogo. Las medidas del juego real dependen también del zoom y de la proyección; se requiere revisión en el cliente.
