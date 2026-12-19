# Operaciones de tamaño real y creación desde plantilla

## Escalar a tamaño real

1. Seleccionar **TAMAÑO REAL** antes de procesar un mob o un lote.
2. Elegir un par SPR/ACT de un personaje humano nativo del cliente HikariRO. No se debe usar una captura de pantalla como referencia de píxeles SPR.
3. Introducir la altura real en centímetros de ese personaje humano.
4. Para Pokémon identificados por su ID o nombre, el programa consulta la altura oficial de PokéAPI. Si no puede resolver el mob o falla la consulta, solicita la altura corporal manualmente.
5. El programa extrae los frames ACT, calcula la mediana de la altura opaca de los frames y obtiene un factor relativo entre el mob y la referencia humana. Reescala los PNG conservando las secuencias por índice y los intervalos ACT.
6. La salida se valida estructuralmente y se guarda como `*_REAL.spr` + `*_REAL.act`. El detalle del cálculo queda en `PROYECTOS/CREAR_<nombre>/ESCALADO_TAMANO_REAL.json`.

La conversión es relativa a la referencia nativa seleccionada; no existe una conversión universal de centímetros a píxeles SPR. La mediana reduce el impacto de efectos puntuales, pero el programa no puede identificar automáticamente armas, alas o accesorios que formen parte del contorno. Hay que revisar el resultado en el cliente Ragnarok Online con zoom neutro y comprobar que la medida corporal elegida sea representativa.

## Generar desde un mob existente como plantilla

1. Seleccionar **NUEVO DESDE PLANTILLA**.
2. El nombre del archivo se usa para resolver la identidad y buscar referencias visuales. Los nombres técnicos como `Poke_003_Florizarre` se normalizan mediante el resolvedor de nombres/ID.
3. El SPR/ACT seleccionado se utiliza como plantilla de estructura: se conservan el número de acciones y sus intervalos.
4. Solo los frames reales obtenidos de las referencias se asignan al primer slot ACT. Los demás slots quedan vacíos hasta disponer de referencias animadas que permitan asignarlos con certeza. No se copian las imágenes del mob plantilla ni se simulan movimientos.
5. La reconstrucción actual crea una capa centrada por frame; no conserva la topología de capas ni los offsets originales del ACT. Esto queda indicado en los metadatos del proyecto.

La salida se guarda como `*_TEMPLATE.spr` + `*_TEMPLATE.act`. Los originales de `ENTRADA` no se modifican. `RESULTADOS` contiene únicamente los pares SPR/ACT; los informes y archivos auxiliares se guardan en `PROYECTOS`.

## Procesamiento masivo

La operación se elige una sola vez antes de iniciar el lote. Para tamaño real se selecciona una única referencia humana y se resuelven las alturas de cada mob; para plantilla, cada mob utiliza su propio SPR/ACT como plantilla. Los mobs sin ACT se registran como error sin detener el resto del lote.
