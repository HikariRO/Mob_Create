# Generación local guiada por ilustraciones (6.26.0)

## Flujo de usuario

1. En MOB / NPC EXISTENTE, pulsa PROCESAR SPR/ACT SELECCIONADO o PROCESAR TODOS LOS SPR/ACT y elige NUEVO DESDE PLANTILLA.
2. El perfil individual selecciona la plantilla de locomoción. Se conserva la altura del catálogo/caché y la calibración común (26,5–164,125 px visibles en el rango configurado). Si no hay altura, se solicita una medida de diseño.
3. Para un identificador original, se prioriza una referencia propia previamente importada y luego se buscan ilustraciones reutilizables por nombre normalizado y variantes. Wikimedia Commons es la primera fuente; Openverse, la alternativa. La búsqueda rápida limita consultas y descargas, utiliza caché y respeta las pausas de cada servicio.
4. Si el identificador de ENTRADA corresponde a un personaje de juego conocido, se buscan conceptos independientes por familia de locomoción (p. ej., lagarto, polilla, rana o gólem). No se busca ni reconstruye el personaje existente. El conjunto de conceptos es deliberadamente limitado; una vez agotadas las referencias elegibles únicas se usa la alternativa procedural.
5. Con una figura apropiada, el motor usa directamente su representación visual. Si no existe material elegible, el proveedor falla, la referencia está repetida en el lote o no se puede articular, genera una criatura original procedural, manteniendo el nombre de salida y la altura.
6. La pareja final conserva la estructura de la plantilla y se publica en RESULTADOS. ENTRADA no se modifica.

CREAR DESDE CERO utiliza **Ilustración automática** por defecto; **Solo referencia gráfica web / importada** queda como modo estricto sin alternativa. CREAR DESDE IMAGEN importa una ilustración original propia/autorizada y emplea exactamente el mismo rig. La opción de actualizar referencias fuerza una consulta donde procede. En la regeneración de un diseño procedural, la elección de diseño anterior/alternativo se aplica si es necesario volver a usar la ruta procedural.

## Rig 2D

- Pillow valida y prepara una figura aislada con transparencia o fondo plano, recorta el lienzo y limita el tamaño de trabajo. Escenas complejas y hojas de sprites no son adecuadas.
- La máscara visible y la proporción de la figura proponen pivotes y zonas de influencia por arquetipo: patas, brazos, cabeza, alas, aletas y cola. Se comprueba que las zonas tengan soporte sobre píxeles opacos. No es detección semántica de anatomía.
- OpenCV calcula un campo de deformación continuo de las zonas, con rotación alrededor de pivotes, desplazamiento y mezcla local para cada gesto. La textura procede de la propia ilustración, conservando su apariencia en la vista observada; no se sustituye por primitivas procedurales.
- La única vista observada conserva el recorte original. Las otras siete direcciones se estiman con compresión horizontal y espejo. No son perspectivas verdaderas ni muestran detalles ocultos. Con una sola vista no se puede reconstruir la anatomía tridimensional.
- Las poses de reposo, desplazamiento, ataque, daño y caída siguen el arquetipo. Las acciones adicionales reciben gestos genéricos; la semántica de todas las acciones no está garantizada.
- El punto de apoyo se conserva en las celdas compactas. Avance, salto y desplazamiento de raíz se expresan como offsets ACT. Se deduplican poses y se priorizan dentro del presupuesto SPR de la plantilla; se conservan acciones, frames (incluidos huecos) e intervalos. No se copian las imágenes de la plantilla.

## Informes

En PROYECTOS/<identificador>/PLANTILLA/EJECUCIONES/<id> (o PREPARACION):

- RIG.json: zonas, pivotes, dirección observada, aproximaciones y limitaciones.
- RIG.png: anclajes dibujados sobre la ilustración.
- VISTAS.png: hoja de revisión de 8 direcciones.
- PROCESAMIENTO_REFERENCIA.json o PROCESAMIENTO_NUEVO.json: procedencia, licencia, búsqueda, plantilla, límites, tamaño real y validación.

Cuando se usa la alternativa procedural, se escribe PROCESAMIENTO_PROCEDURAL.json y su vista previa, con el estado y motivo de búsqueda. El informe masivo separa las ilustraciones efectivamente aplicadas de los diseños alternativos. El autor y la licencia declarada deben contrastarse en origen antes de distribuir.

## API y funcionamiento sin red

- `generation_mode="illustrated", online_guidance=True`: busca referencias automáticamente y recurre al motor procedural si faltan.
- `generation_mode="illustrated", online_guidance=False`: prueba la referencia original importada por nombre; no consulta Internet.
- `generation_mode="references"`: modo explícito que requiere material elegible y no crea una criatura alternativa si falta.
- `generation_mode="procedural"`: motor original, sin utilizar píxeles externos. La opción `online_guidance` solo habilita inspiración genérica. Se mantiene como valor predeterminado para llamadas API históricas.

La búsqueda utiliza servicios públicos sin IA de pago, sujetos a disponibilidad y cuotas; el procesamiento de la ilustración y el generador de respaldo se ejecutan en el PC mediante Pillow, NumPy y OpenCV. La estructura validada no acredita calidad artística ni jugabilidad: revisa las vistas, movimientos, tamaño y punto de apoyo en el cliente HikariRO antes de distribuir.
