# Referencias HD a tamaño real (6.34.0)

La mejora de las versiones iniciales partía de imágenes que ya contenían más detalle. El filtrado de un sprite pequeño no puede recuperar fielmente información que no está en él. Esta ruta importa imágenes de mayor definición **propias o para las que se dispone de permiso de uso y adaptación**, y las combina con el ACT suministrado, sin generar vistas ni copiar una misma animación a todas las acciones.

## Uso individual y masivo

1. Mantén la pareja `ENTRADA/MiMob.spr` y `ENTRADA/MiMob.act`.
2. Registra **uno** de estos orígenes en `REFERENCIAS_HD` (la aplicación crea la carpeta al arrancar):

| Origen | Estructura requerida |
| --- | --- |
| `REFERENCIAS_HD/MiMob.spr` | Un SPR de mayor resolución suministrado, mismo número y orden de celdas de cada banco. Su ACT no se utiliza. |
| `REFERENCIAS_HD/MiMob/` | PNG RGBA numerados: `frame_000.png`, `frame_001.png`, etc. para indexadas; `rgba_000.png`, `rgba_001.png`, etc. para RGBA. |
| `REFERENCIAS_HD/MiMob.gif` | Una animación suministrada con exactamente las celdas del SPR en el mismo orden y un solo banco. No se transfieren tiempos del GIF. |
| `REFERENCIAS_HD/MiMob.png` | Un solo PNG para una sola celda, o APNG con exactamente las celdas ordenadas de un solo banco. |

3. Ejecuta **MEJORA GRÁFICA A TAMAÑO REAL** y confirma los permisos de tratamiento y adaptación. Individual y lote siguen el mismo procedimiento sin menú adicional.

Los nombres `frame_NNN.png` y `rgba_NNN.png` corresponden al índice SPR de cada banco, no a la acción o al fotograma ACT. Se empieza en 000. Si el SPR contiene ocho celdas indexadas, se necesitan ocho imágenes correspondientes a esas ocho poses. Un GIF de 51 imágenes no se puede asociar automáticamente a ocho poses distintas; no se intenta inventar las restantes. Para GIF con varias poses no ordenadas, usa el juego de PNG correspondiente. No se solicita una referencia diferente para cada fotograma ACT que reutiliza la misma celda.

Las imágenes deben tener fondo transparente y representar la misma pose y proporciones. Se recomienda conservar el mismo lienzo relativo y punto de apoyo. Si están recortadas, se alinean uniformemente al centro horizontal y apoyo de la celda original; deben aportar suficiente resolución para hacerlo sin aumentarlas. No hay búsqueda en Internet ni descarga automática de arte de terceros. La confirmación del usuario cubre el material registrado localmente.

## Resultado

- Si hay un juego completo de referencias compatibles, se utiliza la mayor resolución común 2x, 3x o 4x disponible dentro del límite de 256 px por lado y con los límites de SPR/RLE vigentes. No se aumenta el número de celdas. La paleta opaca se reconstruye desde las imágenes HD en el banco indexado (máximo 255 colores opacos; RGBA conserva su naturaleza). Si hay más de 255 colores, la cuantización puede perder detalle; no se promete preservar todos los tonos. El alfa del banco indexado es binario en esta ruta.
- El validador comprueba similitud de contornos y colores (`IoU >= 0.65`, error RGB medio `<= 65`, relación de aspecto de las cajas visibles dentro de un factor 1.20), compatibilidad de número/orden de celdas y altura final dentro de 2 px del objetivo. Estos criterios son heurísticos; no identifican poses semánticamente ni reemplazan la revisión visual. No se trata de una reconstrucción automática a partir de un SPR pequeño.
- El ACT conserva su versión, acciones, referencias de celdas, intervalos, eventos, capas y anclajes. Se ajusta proporcionalmente su geometría de acuerdo con la resolución del SPR y la calibración de tamaño real, incluso ACT 2.3. No se modifica ENTRADA ni la referencia suministrada.
- Si faltan referencias registradas, se aplica el filtrado conservador de 6.33.0 y el resultado dice **SOLO FILTROS · sin HD**. Si hay una referencia registrada pero inválida o incompleta, se informa el error, sin sustituir el SPR/ACT de salida anterior. No se mezclan automáticamente celdas HD y filtradas de un mismo mob.
- El informe `PROYECTOS/MiMob/MEJORA_GRAFICA.json` identifica la fuente, el factor, la coincidencia por celda, el estado de la paleta/alfa, los pesos y los cambios. La comparación de colores mide diferencias, no determina calidad por sí sola. El lote indica cuántas parejas usaron HD y cuántas solo filtros.

Las pruebas reproducibles usan únicamente diseños sintéticos originales e incluyen referencias PNG, GIF y SPR, colores de mayor detalle, exportación de los dos bancos, factores hasta 4x, ACT 2.3/2.5, protección de salidas, y ausencia de red:

```
python -m unittest discover -s tests -p test_hd_references.py -v
```

La calidad visual a tamaño de juego debe comprobarse en el cliente. No se requiere IA ni suscripción. Una textura mayor puede aumentar el peso aunque el número de celdas y de fotogramas no cambie.
