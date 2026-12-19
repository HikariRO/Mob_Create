# Tamaño físico y animaciones desde plantilla

## Escalar a tamaño real

La operación **TAMAÑO REAL** no solicita SPR/ACT de personaje humano ni usa píxeles de capturas de pantalla.

1. El programa busca la altura física del personaje en fuentes públicas.
2. Para Pokémon identificados por número/nombre, consulta PokéAPI (altura en decímetros).
3. Para otras criaturas, consulta Wikidata y solo acepta una altura física asociada a una entidad cuyo nombre coincide. Si no encuentra una medida fiable, permite introducir centímetros manualmente.
4. También conserva las estimaciones de referencia aportadas al proyecto: Arch Mage 170 cm, Cardinal/Arch Bishop 168 cm y Deep Sea Sedora 128 cm. Estas estimaciones tienen incertidumbre aproximada de ±5–15% y se identifican como estimaciones, no como medidas oficiales.
5. La escala base de Mob_Create aplica el escalado 2x; dentro de esa escala, 170 cm es la referencia neutral. Se aplica el factor `2 × altura_encontrada_cm / 170` sobre todos los frames extraídos del SPR/ACT de entrada. Se mantienen el número de acciones y sus intervalos ACT.
6. La salida se guarda como `*_REAL.spr` + `*_REAL.act`; la fuente, altura y factor quedan en `PROYECTOS/CREAR_<nombre>/ESCALADO_TAMANO_REAL.json`.

**Importante:** rAthena y bases de datos como Divine Pride publican la categoría de tamaño Small/Medium/Large para reglas de juego; esa categoría no es una altura en centímetros y no se convierte automáticamente a una medida física. La altura base de 170 cm es el patrón de escala del generador, no una equivalencia universal de píxeles SPR. Validar en el cliente Ragnarok Online.

## Nuevo desde plantilla: animaciones

1. Se usa el mob seleccionado como plantilla de estructura: se conserva el número de acciones y los intervalos del ACT.
2. Se consultan referencias del personaje y búsquedas específicas para reposo, caminar, atacar, recibir daño y morir.
3. Los GIF se leen completos, sin reducirlos a cuatro fotogramas (máximo de seguridad: 1000 frames por archivo).
4. Los grupos semánticos se asignan a los slots de estado/dirección estándar del constructor: 5 estados × 8 direcciones. Se asigna únicamente una dirección cuando solo existe esa referencia; las demás quedan vacías.
5. Si no se encuentra una referencia animada fiable para caminar, atacar, daño, muerte o una dirección, el slot permanece vacío y el informe lo marca como incompleto. No se repite una pose estática para fingir movimiento ni se inventa una animación mediante deformaciones 2D.
6. Las acciones ACT adicionales de la plantilla (por encima de los cinco estados estándar) se conservan en número e intervalo, pero quedan sin asignar hasta disponer de referencias compatibles.

La salida se guarda como `*_TEMPLATE.spr` + `*_TEMPLATE.act`. Los originales de `ENTRADA` no se modifican. `RESULTADOS` contiene únicamente los pares SPR/ACT; los informes y archivos auxiliares se guardan en `PROYECTOS`.

## Fuentes de datos

- [PokéAPI](https://pokeapi.co/): altura de Pokédex en decímetros.
- [Wikidata](https://www.wikidata.org/): propiedad de altura física P2048, cuando está declarada.
- [rAthena mob database documentation](https://github.com/rathena/rathena/wiki/Custom-Mobs): la propiedad Scale distingue Small, Medium y Large, pero no define centímetros.
- [rAthena ACT documentation](https://github.com/rathena/rathena/wiki/Acts): explica que las acciones numeradas cubren estados como estar de pie, sentarse, correr, atacar y morir, y que cada acción puede tener direcciones.

## Caché persistente de PROYECTOS

- Las búsquedas de Wikimedia Commons y el catálogo de The Spriters Resource se guardan en manifiestos dentro de `PROYECTOS/<mob>/REFERENCIAS_WEB`.
- Los sprites de Pokémon descargados se conservan en `REFERENCIAS.json`; los resultados de imágenes de Wikimedia se conservan por separado en `REFERENCIAS_WEB.json`.
- Las alturas físicas consultadas se guardan en `PROYECTOS/<mob>/ALTURA_FISICA.json`.
- En ejecuciones posteriores se reutilizan los manifiestos y los archivos locales. Si falta un archivo referenciado, la caché se considera incompleta y se vuelve a consultar.
- La casilla **Actualizar referencias online** permite ignorar la caché expresamente y volver a buscar. Por defecto no se repiten búsquedas.
- Las carpetas de referencias descargadas no se eliminan al regenerar las animaciones; solo se reconstruye la subcarpeta temporal `ANIMACIONES`.

En plantillas ACT compactas con menos de ocho acciones, las acciones se asignan como estados diferenciados (reposo, caminar, atacar, daño y muerte) en vez de interpretar cada índice como una dirección de reposo. En ACT con ocho o más acciones se conserva la distribución estándar de ocho direcciones por estado. Cada secuencia conserva todos los fotogramas reales disponibles del GIF; no se crean poses artificiales para rellenar estados sin referencias.

## Procesamiento masivo

La operación se elige una sola vez antes de iniciar el lote. En tamaño real se consultan las alturas de cada mob y solo se pregunta manualmente por las que no se encuentran. En modo plantilla, cada mob utiliza su propio SPR/ACT como plantilla.
