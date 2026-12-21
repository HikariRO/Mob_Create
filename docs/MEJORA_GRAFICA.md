# Mejora gráfica a tamaño real

Desde 6.34.0 la ruta automática prioriza referencias HD propias o autorizadas por celda. Ver [REFERENCIAS_HD.md](REFERENCIAS_HD.md). La sección siguiente describe el filtrado de respaldo de 6.33.0.

## Filtrado de respaldo (6.33.0)

La interfaz de escritorio tiene una sola vista de SPR/ACT existentes. **MEJORA GRÁFICA A TAMAÑO REAL** se aplica individualmente o en lote sobre las celdas de los archivos SPR/ACT suministrados, con confirmación del permiso de tratamiento. No busca imágenes, no genera personajes, no cambia el ACT por otra plantilla y no utiliza IA. Las otras opciones son ESCALADO 2X y TAMAÑO REAL. Las plantillas, referencias y motores de creación permanecen como código interno.

### Comparación de filtros

Ejecutar `python tests/benchmark_graphics.py`. Se dibujan cuatro figuras sintéticas originales de 48×48 (cristal y farol con paleta indexada, esfera RGBA y esfera con vetas RGBA). Se reducen a 24×24 por vecino más próximo y se reconstruyen con cada filtro. Se mide el error absoluto medio de los canales RGB (0–255; menor es mejor), en la intersección opaca de la referencia y la máscara 2x, igual para todos los métodos.

| Banco | Vecino próximo | Scale2x | Suavizado conservador |
|---|---:|---:|---:|
| Indexado | 6,3067 | **5,6811** | 6,2767 |
| RGBA | 6,3133 | 6,3028 | **6,1000** |

En estas cuatro pruebas, Scale2x reduce el error medio indexado un 9,9 % y el suavizado conservador reduce el error medio RGBA un 3,4 % frente al vecino próximo. Todos conservaron exactamente la máscara alfa 2x. Se elige automáticamente el filtro ganador para cada banco, sin otro menú. Este pequeño benchmark mide reconstrucción de textura sintética, no garantiza el mismo porcentaje ni una mejora significativa en todos los diseños. No recupera detalles anatómicos ausentes.

Se conservan los bancos y la paleta originales, celdas, conteos, capas, índices, rotaciones, eventos e intervalos ACT; los desplazamientos y escalas se ajustan proporcionalmente a tamaño real. Las celdas se amplían 2x con un máximo de 256 px. Puede aumentar el peso en bytes, pero no la cantidad de imágenes ni de fotogramas. Si las dimensiones, RLE, índices o altura final no son válidos, no se sustituye el resultado previo. En el informe `PROYECTOS/<mob>/MEJORA_GRAFICA.json` se registran los filtros y los píxeles distintos del escalado básico. La operación conserva la versión de entrada ACT, incluido 2.3. Debe revisarse la apariencia en el cliente.

La mejora trabaja sin conexión y requiere confirmación de permiso para procesar los archivos existentes. No consulta la identidad del personaje como condición de filtrado. El nombre sirve para el archivo de salida y la recuperación de la altura física local/caché o manual. Las parejas incompletas o incompatibles se informan como errores técnicos; no se piden referencias gráficas. No se alteran los archivos de ENTRADA.

### Separación técnica

- `pixel_filters.py`: tres filtros deterministas, sin referencias externas y sin generar celdas adicionales.
- `graphic_enhancer.py`: lee las parejas suministradas, aplica el filtro por banco, ajusta el ACT original con el escalador común y valida la escritura. Cada celda de salida proviene de una celda de entrada; no se añade una pose.
- `illustration_preparation.py`: preparación de ilustraciones del motor interno de creación. Comparte las operaciones raster, pero no es una dependencia del procesamiento de pares. La búsqueda y las condiciones de creación por ilustración no cambian.

Las pruebas usan únicamente arte sintético original. Una prueba verifica que dos archivos con bytes idénticos y nombres distintos producen los mismos SPR/ACT; otra comprueba que el módulo de filtrado no importa motores de generación. Los filtros de 6.32.0 no se modifican. Se comprueba también que el SPR reabierto contiene exactamente las celdas filtradas y que la salida no coincide con la ruta de un archivo fuente. La operación no reconstruye rasgos, dibujos ni perspectivas adicionales.

## Historial del motor ilustrado (API interna)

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
