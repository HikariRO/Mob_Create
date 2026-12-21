# Preparación gráfica automática (6.29.0)

La opción independiente MEJORA GRÁFICA de 6.28.0 se elimina del menú. El flujo único es **MOB / NPC EXISTENTE → PROCESAR SPR/ACT SELECCIONADO / TODOS → NUEVO DESDE PLANTILLA**. **CREAR DESDE CERO** por nombre y **CREAR DESDE IMAGEN** con material propio elegible usan el mismo motor. Se elige automáticamente la plantilla compatible, se identifica el nombre y sus alias, se busca una referencia original reutilizable o se usa la importada, se prepara la figura, se genera el rig local, se compacta el banco SPR y se calibra el ACT. No se recrean personajes de juegos conocidos: se identifican a efectos de catálogo y quedan pendientes sin sustituir sus archivos.

El filtro adaptativo Scale2x sustituye la antigua ampliación por vecino más próximo de las ilustraciones de hasta 64 px. Mantiene alfa y colores originales; las referencias con resolución suficiente pasan directamente al rig. No se amplía de nuevo el SPR compactado. No requiere IA ni consume cuotas de IA; la búsqueda puede requerir conexión y los servidores pueden fallar. La preparación gráfica no inventa detalles ni perspectivas observadas: una sola ilustración produce vistas 2D aproximadas.

## Material de creación

En la ejecución de PROYECTOS se conservan la referencia preparada, las vistas, el rig y ANIMACIONES/CELDAS (una PNG por celda única del SPR, no una por fotograma ACT). ACT_PLAN.json contiene la paleta original del banco generado, el formato, referencias de índices, intervalos, offsets, escalas y datos ACT exactos. El plan se actualiza al tamaño real antes de publicar el par en RESULTADOS. Se comprueba que las PNG coinciden con el SPR final y que los conteos de la plantilla y la altura visual se mantienen. El SPR/ACT previo no se sustituye si la generación o validación falla.

## Calibración Tarou/Rattata

Se mide la mediana de la altura visible de las animaciones en reposo, excluyendo transparencia y respetando capas y escala ACT. Tarou: 22 px visibles, 28 celdas SPR, 40 acciones y 512 fotogramas ACT. Referencia física de Rattata: 30 cm. Se conserva el máximo de C. Raydric (164,125 px a 880 cm).

La recta común es `22 + (altura_cm - 30) * (164.125 - 22) / (880 - 30)`. El mínimo de 20 cm resulta 20,327941 px. Rattata pasa de aproximadamente 28,10 a 22 px; no es una bonificación exclusiva. Es una adaptación lineal de diferencias, no una escala física 1:1. Si se regeneran tamaños, debe aplicarse la misma calibración a todo el catálogo. Las medidas del juego real dependen también del zoom y de la proyección; se requiere revisión en el cliente.
