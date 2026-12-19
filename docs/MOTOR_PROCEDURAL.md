# Motor procedural original (desde 6.24.0)

> Desde 6.27.0 este motor se elige explícitamente en CREAR DESDE CERO; no sustituye automáticamente referencias ausentes. El flujo primario se explica en [MOTOR_ILUSTRACIONES.md](MOTOR_ILUSTRACIONES.md). Los pasos siguientes describen solo la ruta procedural.

## Flujo de usuario

1. **CREAR DESDE CERO**: introducir un identificador de criatura original.
2. Elegir **Diseño original procedural**. La variante 0 es automática en la primera generación.
3. El perfil local elige una plantilla de movimiento. En el modo individual puede elegirse otra.
4. Se utiliza la altura física guardada localmente, o se solicita una altura de diseño si no existe.
5. En las llamadas API que proporcionan una pareja de entrada, se analiza localmente el primer bloque con hasta ocho vistas visibles del ACT (incluidas las capas SPR, escalas, rotaciones, transparencia y tintes).
6. La interfaz intenta una búsqueda auxiliar gratuita por familia (lizard, moth, frog, jellyfish, ogre, salamander) en Wikimedia Commons y Openverse. No busca arte identificativo de los personajes nombrados en los archivos. Limita la consulta a una por familia y lote, con caché, intentos rápidos sin pausas de reintento y caída automática al perfil local.
7. Se genera una pareja SPR/ACT a la escala real global, con el nombre de salida. Los originales de ENTRADA no se sobrescriben; los píxeles de la referencia no se copian.


**CREAR DESDE CERO** utiliza este motor solo cuando se elige el modo procedural. Un identificador igual, una misma plantilla/arquetipo, las mismas categorías de orientación y una misma variante dan un diseño reproducible. Una referencia web disponible o un cambio de categorías puede modificar la apariencia. Internamente las variantes son enteros entre 0 y 999999; no cambian la altura asignada. Desde 6.24.1, al regenerar una salida con un informe procedural válido anterior, el usuario puede repetir el diseño (con la misma plantilla) o generar otro de forma automática, sin seleccionar un número. El modo de referencias gráficas sigue disponible en CREAR DESDE CERO y como lote en CREAR DESDE IMAGEN.

## Diseños originales y movimiento

Cada diseño está definido por una semilla SHA-256 de la versión del motor, el identificador, el arquetipo, la variante y las categorías generales. Los nombres se emplean como identificadores y semillas; no generan rasgos, paletas ni siluetas de personajes de otros juegos. Las medidas del catálogo se conservan como dimensiones de diseño para mantener la escala del lote.

### Perfil visual e inspiración web (6.25.0)

El análisis calcula tres categorías amplias: familia de color (diez tonos), proporción (ancha/compacta/alta) y masa (densa/abierta). Descarta la transparencia y evita que los contornos negros decidan el color. No almacena ni transmite los píxeles del SPR, no captura puntos anatómicos y no copia colores exactos, patrones ni contornos. Se usan paletas y geometría independientes.

La búsqueda gráfica reutiliza Wikimedia/Openverse y sus filtros de material elegible. Si una ilustración aislada es apta, aporta el tono general de inspiración para un acento propio; si no existe un perfil local, aporta las categorías principales. Si no hay ninguna referencia válida, se genera un perfil orgánico genérico reproducible. No se envía el SPR a Internet ni se requiere un servicio de IA, clave o suscripción. Los resultados vacíos/fallidos se reutilizan solo durante el lote; los positivos se guardan en la caché de referencias. La API puede desactivar esta búsqueda con `online_guidance=False` (por defecto para llamadas programáticas); la interfaz la activa automáticamente.

| Familia | Nuevos modelos orgánicos propios | Articulaciones |
| --- | --- | --- |
| Terrestre | Briznario, trotador de corteza, cavador | Patas, cabeza, cola |
| Volador | Ventolín, planeador de seda, polilla de cañaveral | Alas, articulaciones de vuelo |
| Saltarín | Gota de patas, borlón, mucílago | Patas, compresión y salto |
| Flotante | Nadador de cintas, farol de arrecife, flotador | Aletas, sustentación |
| Cuerpo a cuerpo | Nudillo silvestre, roncador, vigía | Piernas, brazos, torso |
| A distancia | Silbador, esporero, lanzador | Piernas, brazos, foco de magia propio |

Se proyectan primitivas tridimensionales de cuerpo y extremidades a ocho direcciones ortográficas, ordenadas por profundidad y rasterizadas en pixel art con contorno y sombras. La cinemática modifica las articulaciones por estado, no deforma una sola imagen ni transfiere campos ópticos de un sprite existente. Las direcciones posteriores no reutilizan la cara frontal.

Los primeros cinco bloques de ocho direcciones se asignan a reposo, locomoción, ataque, daño y caída según la convención del catálogo de mobs. Los bloques adicionales conservan sus posiciones e intervalos, con gestos genéricos propios: no se afirma conocer automáticamente la semántica de todos los ACT posibles. Los NPC con plantillas cortas conservan los estados realmente disponibles. La variante de motor inicial es una aproximación estilizada, no un renderizador anatómico completo.

## SPR y ACT

- La plantilla proporciona únicamente presupuesto de celdas SPR por banco, presencia de frames, conteos por acción, orden e intervalos ACT.
- No se copian imágenes, armas, sonidos, paletas ni partes anatómicas de la plantilla.
- El proveedor de poses entrega imágenes en memoria; no escribe cientos de PNG por criatura.
- El recorte conserva el punto de apoyo. Los desplazamientos de raíz, saltos y avance se guardan como offsets ACT. Se reutilizan las celdas de poses idénticas y se priorizan direcciones y gestos antes de reducirlas al presupuesto.
- El constructor conserva los límites independientes indexado/RGBA, elimina duplicados y usa RLE si disminuye el tamaño de archivo.
- Se verifica la estructura de la pareja y se aplica la calibración lineal común de ESCALA_TAMANO_REAL.json. No se amplía de nuevo el SPR compactado; el ACT aplica la escala de capa, offsets y anclajes. El redondeo del cliente y del cálculo de extensión puede producir diferencias de unos píxeles.
- En plantillas con un presupuesto muy bajo, no todos los gestos pueden conservar una celda distinta por dirección. Se aproxima el gesto con poses cercanas y desplazamientos, sin generar más celdas que el SPR de referencia.

## Revisión

PROYECTOS/<identificador>/PLANTILLA/EJECUCIONES/<id> (o PREPARACION para Crear desde cero) contiene:

- DISENO_PROCEDURAL.json: semilla, familia, variante, paleta, dimensiones relativas, estilo, motor, categorías y origen del perfil (input/web/generic), estado de búsqueda y procedencia de la referencia auxiliar.
- VISTAS.png: hoja con vistas de las ocho direcciones, no un SPR.
- PROCESAMIENTO_PROCEDURAL.json: procedencia, perfil, validación, conteos, peso y escala real final.

Las parejas SPR/ACT válidas quedan en RESULTADOS. La validación no certifica el acabado artístico ni la reproducción exacta de cada movimiento en el cliente. Se recomienda probar una criatura por familia, en reposo, desplazamiento, combate y muerte, antes de desplegar un lote.
