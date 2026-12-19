# Motor procedural original (desde 6.24.0)

## Flujo de usuario

1. **MOB / NPC EXISTENTE**: PROCESAR SPR/ACT SELECCIONADO o PROCESAR TODOS LOS SPR/ACT.
2. Elegir **NUEVO DESDE PLANTILLA**. La variante 0 es automática en el lote y en la primera generación individual.
3. El perfil local elige una plantilla de movimiento. En el modo individual puede elegirse otra.
4. Se utiliza la altura física guardada localmente, o se solicita una altura de diseño si no existe. No hay consulta online en el modo procedural.
5. Se genera una pareja SPR/ACT a la escala real global, conservando el nombre de salida. Los originales de ENTRADA no se leen para obtener arte ni se sobrescriben.

**CREAR DESDE CERO** usa el mismo motor por defecto. Un identificador igual, una misma plantilla/arquetipo y una misma variante dan un diseño reproducible. Internamente las variantes son enteros entre 0 y 999999; no cambian la altura asignada. Desde 6.24.1, al regenerar una salida con un informe procedural válido anterior, el usuario puede repetir el diseño (con la misma plantilla) o generar otro de forma automática, sin seleccionar un número. El modo de referencias gráficas sigue disponible en CREAR DESDE CERO y como lote en CREAR DESDE IMAGEN.

## Diseños originales y movimiento

Cada diseño está definido por una semilla SHA-256 de la versión del motor, el identificador, el arquetipo y la variante. Los nombres se emplean solo como identificadores y semillas; no generan rasgos, paletas ni siluetas de personajes de otros juegos. El perfil aporta locomoción, no apariencia. Las medidas del catálogo se conservan como medidas de diseño para mantener la escala del lote.

| Familia | Modelos originales | Articulaciones |
| --- | --- | --- |
| Terrestre | Corredor acorazado, perforador de basalto, vagante de seis patas | Patas, rodillas, cabeza, cola |
| Volador | Planeador, polilla mecánica, centinela de aletas | Alas, membranas, articulaciones de vuelo |
| Saltarín | Resorte mineral, esporón, cápsula bípeda | Rodillas, apoyo, compresión y salto |
| Flotante | Farol abisal, drón de anillos, medusa de cristal | Aletas, tendones y sustentación |
| Cuerpo a cuerpo | Guardián de placas, forjado de piedra, centinela insectoide | Piernas, brazos, torso, puño |
| A distancia | Canalizador prismático, vigía de bobinas, chamán de armadura | Piernas, brazos, foco prismático |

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

- DISENO_PROCEDURAL.json: semilla, familia, variante, paleta, dimensiones relativas, estilo y motor.
- VISTAS.png: hoja con vistas de las ocho direcciones, no un SPR.
- PROCESAMIENTO_PROCEDURAL.json: procedencia, perfil, validación, conteos, peso y escala real final.

Las parejas SPR/ACT válidas quedan en RESULTADOS. La validación no certifica el acabado artístico ni la reproducción exacta de cada movimiento en el cliente. Se recomienda probar una criatura por familia, en reposo, desplazamiento, combate y muerte, antes de desplegar un lote.
