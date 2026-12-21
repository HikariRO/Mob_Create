# Generación local guiada por ilustraciones (6.27.0)

## Flujo de usuario

1. En MOB / NPC EXISTENTE, pulsa PROCESAR SPR/ACT SELECCIONADO o PROCESAR TODOS LOS SPR/ACT y elige NUEVO DESDE PLANTILLA.
2. El perfil individual selecciona la plantilla de locomoción. Se conserva la altura del catálogo/caché y la calibración común (20,327941–164,125 px visibles en el rango configurado). Si no hay altura, se solicita una medida de diseño.
3. Para un identificador original, se prioriza una referencia propia importada con el nombre exacto; se reutiliza por alias solo si no existe conflicto. Después se buscan ilustraciones reutilizables por nombre normalizado y alias. Wikimedia Commons es la primera fuente; Openverse, la alternativa.
4. Si el identificador de ENTRADA corresponde a un personaje de juego conocido, se consulta su nombre localizado y canónico solo como catálogo informativo. No se descargan imágenes de ese personaje ni se genera una reproducción o una criatura genérica bajo su nombre.
5. Con una figura aislada apropiada, el motor aplica el rig directamente sobre la ilustración. Si falta material elegible, falla el proveedor, existen referencias ambiguas, repetidas o no aptas, se marca **PENDIENTE REF.** y continúa el resto del lote. No se sobrescribe ninguna salida anterior.
6. La pareja final conserva la estructura de la plantilla y se publica en RESULTADOS. ENTRADA no se modifica.

CREAR DESDE CERO utiliza **Buscar ilustración por nombre** por defecto; **Diseño original procedural** permite generar de forma explícita una criatura independiente. CREAR DESDE IMAGEN importa una ilustración original propia/autorizada y emplea exactamente el mismo rig. La opción de actualizar referencias fuerza una consulta donde procede.

## Identificación y selección

- Se eliminan extensiones y prefijos de exportación, por ejemplo, `Mob_004_MossBeast.spr` se busca como «Moss Beast». Se mantienen las partes del nombre que identifican diseños distintos, incluidos números integrados.
- Los nombres de catálogo con identificadores numéricos se resuelven localmente. Los nombres alternativos de diseños propios pueden declararse con el archivo opcional `ALIAS_REFERENCIAS.json`. Por ejemplo, para un diseño original que realmente utilice estos dos nombres:

```json
{"aliases":{"Centinela de corteza":["Bark sentinel"]}}
```

  No se inventan sinónimos visuales o conceptos de locomoción. Los alias que se asignen a más de un diseño se rechazan.
- El título de una referencia debe contener el nombre completo o un alias exacto, con descriptores de presentación controlados. Se prioriza el nombre principal y una representación completa/aislada. Se descartan coincidencias parciales, otros personajes, arte de juegos, fan art, fotografías y material sin metadatos de licencia elegible. Los descriptores desconocidos pueden dejar una ilustración válida pendiente: es una elección conservadora.
- Se consideran varios candidatos por consulta rápida, con un máximo de tres descargas intentadas por proveedor, respetando pausas, cuotas y caché. Se comprueba la figura real (transparencia o fondo simple, dimensiones visibles, componente conexo dominante) antes del rig. No se confunde una hoja con varias figuras ni se premia el tamaño de un fondo vacío.
- El manifiesto `REFERENCIAS_VISUALES.json` registra consultas, candidatos, coincidencia, puntuación heurística, calidad visible y motivos de descarte. Las fichas de catálogo de personajes existentes contienen metadatos informativos, no archivos gráficos. Las cachés de arte se revalidan con las reglas nuevas.
- La coincidencia es textual y la calidad gráfica se mide geométricamente: no identifica semánticamente una criatura ni garantiza que dos ilustraciones del mismo nombre tengan idéntico aspecto. Deben verificarse origen, autor y licencia antes de distribuir.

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

Cuando se elige explícitamente diseño procedural, se escribe PROCESAMIENTO_PROCEDURAL.json y su vista previa. El informe masivo distingue las ilustraciones efectivamente aplicadas de los pendientes, con consultas, manifiesto y aviso si se conserva una salida anterior. El autor y la licencia declarada deben contrastarse en origen antes de distribuir.

## API y funcionamiento sin red

- `generation_mode="illustrated", online_guidance=True`: busca referencias automáticamente por nombre y deja pendiente cuando no hay una apta.
- `generation_mode="illustrated", online_guidance=False`: prueba la referencia original importada por nombre o alias; no consulta Internet y deja pendiente si no hay una apta.
- `generation_mode="references"`: modo explícito que requiere material elegible y no crea una criatura alternativa si falta.
- `generation_mode="procedural"`: motor original, sin utilizar píxeles externos. La opción `online_guidance` solo habilita inspiración genérica. Se mantiene como valor predeterminado para llamadas API históricas.

La búsqueda utiliza servicios públicos sin IA de pago, sujetos a disponibilidad y cuotas; el procesamiento de la ilustración y el generador procedural independiente se ejecutan en el PC mediante Pillow, NumPy y OpenCV. La estructura validada no acredita calidad artística ni jugabilidad: revisa las vistas, movimientos, tamaño y punto de apoyo en el cliente HikariRO antes de distribuir.

Desde 6.29.0 la mejora adaptativa de ilustraciones pequeñas está integrada en el flujo, sin botón adicional. Ver [preparación gráfica](MEJORA_GRAFICA.md) y el plano de celdas PNG / ACT_PLAN.json que permite reconstruir la pareja final.

Desde 6.30.0 se busca la figura de referencia mejor resuelta entre hasta 24 poses originales, se muestrea la deformación en una sola pasada y se recupera contraste interior de forma limitada. Las acciones conservan la estructura de la plantilla; las animaciones originales con gesto explícito pueden aportar poses observadas únicamente a esa acción/dirección, sin asignar etiquetas arbitrariamente.
