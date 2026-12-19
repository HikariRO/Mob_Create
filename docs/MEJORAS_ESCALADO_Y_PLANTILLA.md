# Tamaño físico y animaciones desde plantilla

## Generación procedural guiada (6.25.0)

El modo predeterminado **NUEVO DESDE PLANTILLA** analiza categorías generales del SPR, intenta obtener inspiración gráfica genérica y genera dibujos orgánicos originales con un modelo articulado en ocho direcciones. Si no hay red o referencia apta, el proceso continúa localmente. El modo de referencia gráfica conserva el flujo basado en imágenes documentado a continuación. Ambos conservan la escala real común y los límites SPR/ACT. Consulta [MOTOR_PROCEDURAL.md](MOTOR_PROCEDURAL.md).

## Escalar a tamaño real

La operación **TAMAÑO REAL** no solicita SPR/ACT de personaje humano ni usa píxeles de capturas de pantalla.

1. El programa reutiliza una altura válida almacenada, o busca en fuentes públicas cuando no existe un dato local.
2. Desde 6.21.3, el catálogo inicial de 151 Pokémon utiliza `ALTURAS_POKEMON.json` (alturas de PokéAPI convertidas de decímetros a centímetros, con fuente y SHA del archivo de datos). No necesita consultas a Internet salvo ausencia de una altura local o actualización solicitada en CREAR DESDE CERO (modo referencia).
3. Para otras criaturas, consulta Wikidata y solo acepta una altura física asociada a una entidad cuyo nombre coincide. Si no encuentra una medida fiable, permite introducir centímetros manualmente.
4. También conserva las estimaciones de referencia aportadas al proyecto: Arch Mage 170 cm, Cardinal/Arch Bishop 168 cm y Deep Sea Sedora 128 cm. Estas estimaciones tienen incertidumbre aproximada de ±5–15% y se identifican como estimaciones, no como medidas oficiales.
5. Se mide la altura visible del mob en los fotogramas de referencia ACT (mediana por dirección entre las acciones 0–7, o el primer bloque con contenido). Se excluye la transparencia y se tienen en cuenta posiciones, escalas, rotaciones y capas; no se usa el tamaño del lienzo SPR.
6. Se utiliza una **calibración visual lineal de dos referencias** en `ESCALA_TAMANO_REAL.json`:
   - **Mínimo:** 20 cm físicos = 26,5 px visibles. Los 20 cm corresponden a Diglett, la altura mínima del catálogo original de 151 Pokémon según [PokéAPI](https://github.com/PokeAPI/pokeapi/blob/master/data/v2/csv/pokemon.csv). Los 26,5 px se han medido sobre `Poke_017_Roucoups` (Pidgeotto) después de reproducir su escalado anterior `2 × 110 / 170`.
   - **Máximo:** 880 cm físicos = 164,125 px visibles. Se asocia al mayor Pokémon del catálogo (Onix) la silueta mediana medida de `PLANTILLAS_MOB/c_raydric.spr` + ACT, referencia visual elegida para evitar tamaños exagerados.
7. Se calcula `altura_objetivo_px = 26,5 + (altura_cm - 20) × (164,125 - 26,5) / (880 - 20)`, seguida de `factor_visual = altura_objetivo_px / altura_visible_original_px`. Es una adaptación lineal de las diferencias de altura, no una réplica física 1:1: mantiene el orden y las diferencias proporcionales dentro del intervalo, sin bonificaciones individuales.
8. Se evita generar celdas SPR demasiado grandes. Se conserva el original o se amplía exactamente 2x si las celdas resultantes no superan 256 px y son representables por el formato SPR (incluida la longitud RLE). El tamaño visible restante se aplica mediante los multiplicadores X/Y del ACT: `factor_capa = factor_visual / factor_SPR`. Las posiciones y anclajes siguen el factor visual total; las dimensiones explícitas ACT 2.5 acompañan exclusivamente a la textura SPR. Los SPR originales de 50×50 del catálogo se generan a 100×100, incluso para Onix.
9. La salida conserva el nombre original: `<nombre>.spr` + `<nombre>.act`; fuente, calibración, alturas visibles original/objetivo/obtenida, factores SPR/ACT y dimensiones quedan en `PROYECTOS/<nombre>/ESCALADO_TAMANO_REAL.json`.

**Importante:** el intervalo se comparte entre todos los procesamientos individuales y masivos, y el lote usa una única lectura de la configuración. Para una criatura fuera de 20–880 cm debe ajustarse el rango de calibración y regenerarse todo el catálogo, en lugar de limitarla individualmente. El umbral de 256 px es una precaución para no introducir texturas sobredimensionadas, no un límite del cliente confirmado: si la textura original ya es mayor, se conserva. La generación debe validarse en el cliente Ragnarok Online.

rAthena y bases de datos como Divine Pride publican la categoría de tamaño Small/Medium/Large para reglas de juego; esa categoría no es una altura en centímetros y no se convierte automáticamente a una medida física.

## Nuevo desde plantilla: animaciones

**Desde 6.21.3:** esta opción genera el SPR/ACT y aplica a continuación la calibración común de tamaño real, en modo individual o masivo. La pareja intermedia se guarda temporalmente fuera de RESULTADOS, y el SPR compacto permanece sin ampliación adicional; el tamaño visual se expresa mediante el ACT. TAMAÑO REAL conserva la animación original y únicamente la escala. No existe un submenú adicional de regeneración.


Desde 6.21.0 se clasifica cada mob de forma independiente, con perfiles locales de `PERFILES_MOBS.json`.

| Arquetipo | Plantilla | Imágenes SPR | Acciones / fotogramas ACT |
|---|---|---:|---:|
| melee | raydric | 72 | 40 / 544 |
| ranged | c_raydric_archer | 64 | 40 / 512 |
| jumping | poporing | 49 | 72 / 968 |
| quadruped | cramp | 28 | 40 / 600 |
| flying | creamy | 36 | 40 / 720 |
| floating | crystal_1 o crystal_2 | 18 | 40 / 400 |

Las cifras corresponden a las parejas del catálogo actual y se calculan leyendo cada archivo, no se fijan en el constructor.

1. El perfil se resuelve por excepción explícita, identidad del catálogo (151 Pokémon originales) o una regla de nombre no ambigua. Si no hay perfil o plantilla compatible, se informa el error de ese mob y se continúa el lote. En modo individual se permite la selección manual.
2. Se normaliza el nombre de ENTRADA y se busca una referencia visual nueva, con prioridad para imágenes propias/autorizadas importadas. Se prepara una vista aislada; si faltan otras direcciones, se registran como aproximadas. Si no hay referencia apta, el mob no se genera.
3. Se componen las poses de la plantilla en un lienzo común. OpenCV calcula flujo óptico Farneback por dirección y fotograma y lo aplica exclusivamente a los píxeles de la referencia visual nueva. Se reutilizan resultados de poses repetidas para reducir cálculo.
4. Desde 6.21.1 se recorta la transparencia exterior sin reescalar ni cambiar el punto de apoyo. Se conserva la paridad de cada dimensión (hasta un píxel transparente de seguridad) y se compensa el centro con los offsets ACT. Poses idénticas que solo se desplazan comparten una celda. Se seleccionan poses representativas si se excede el presupuesto de la plantilla y se eliminan duplicados tras cuantizar. Se permite usar menos celdas y no hay celdas de relleno ni sin referencia.
5. Se escribe SPR 2.1 con compresión RLE si todas las longitudes codificadas caben en uint16 y el archivo completo es menor; si no, SPR 2.0. El ACT 2.5 conserva exactamente los índices de acción, número y orden de fotogramas por acción (incluidos vacíos) e intervalos; cada banco SPR tiene como máximo las celdas de la plantilla. Cada frame visible usa una capa compuesta con dimensiones explícitas y offset propio. No se copian capas, arte, paleta, anclajes, sonidos ni eventos de la plantilla.
6. Se reabren los archivos y se verifican píxeles codificados, límites de ambos bancos, ausencia de celdas sin uso, conteos, posiciones, dimensiones, intervalos y referencias SPR. La estructura exacta no garantiza calidad visual: las poses son aproximadas y requieren comprobarse en el cliente.

La salida conserva el nombre original y los originales de ENTRADA no se modifican. RESULTADOS contiene los pares SPR/ACT; el diagnóstico de cada ejecución queda en PROYECTOS/<nombre>/PLANTILLA/EJECUCIONES.

### Personalizar perfiles

En `PERFILES_MOBS.json`, `archetypes` contiene las plantillas preferidas en orden, `pokemon` asocia identificadores de catálogo con arquetipos y `approximate_ids` señala morfologías sin una plantilla suficientemente específica. Las excepciones en `overrides` tienen prioridad, por ejemplo:

```json
"overrides": {
  "MiMob": {"archetype": "flying", "template": "creamy"},
  "OtroMob": "quadruped"
}
```

Para añadir una plantilla, copia su pareja SPR/ACT a PLANTILLAS_MOB y añade su nombre base al perfil compatible o a una excepción. No es necesario instalar modelos de IA. La clasificación describe un movimiento representativo, no las estadísticas AttackRange del emulador. Para serpientes, criaturas acuáticas y otras siluetas especiales conviene añadir plantillas específicas.

Al combinar generación con tamaño real se mantiene el SPR compacto sin segunda ampliación raster; toda diferencia restante de tamaño se aplica a los multiplicadores ACT. No afecta al modo de escalado directo de una pareja existente.

## Fuentes de datos

- [PokéAPI](https://pokeapi.co/): altura de Pokédex en decímetros.
- [Wikidata](https://www.wikidata.org/): propiedad de altura física P2048, cuando está declarada.
- [rAthena mob database documentation](https://github.com/rathena/rathena/wiki/Custom-Mobs): la propiedad Scale distingue Small, Medium y Large, pero no define centímetros.
- [rAthena ACT documentation](https://github.com/rathena/rathena/wiki/Acts): explica que las acciones numeradas cubren estados como estar de pie, sentarse, correr, atacar y morir, y que cada acción puede tener direcciones.

## Correcciones tras pruebas de usuario

- **Tamaño real:** no extrae cada frame del ACT para volver a reconstruir un SPR. Conserva cada celda original o la amplía una sola vez (2x seguro), conserva paleta y cantidad de imágenes, y aplica la geometría y los multiplicadores de capa ACT según la calibración visual. El número de acciones y frames ACT debe ser idéntico antes y después.
- **Nuevo desde plantilla:** respeta los máximos SPR y conserva la estructura temporal del ACT de la plantilla seleccionada individualmente, no los del ACT de ENTRADA. Los píxeles se generan proceduralmente. En los flujos de referencia gráfica proceden de la nueva referencia visual, no de ENTRADA.
- **Nombres:** los archivos SPR/ACT de salida conservan el nombre base original, sin sufijos `_REAL` ni `_TEMPLATE`. Si ya existen, la interfaz pregunta antes de reemplazarlos; nunca modifica ENTRADA.
- **RESULTADOS:** únicamente los dos archivos SPR y ACT; informes y caché permanecen en PROYECTOS.

## Caché persistente de PROYECTOS

- Las búsquedas de Wikimedia Commons y el catálogo de The Spriters Resource se guardan en manifiestos dentro de `PROYECTOS/<mob>/REFERENCIAS_WEB`.
- El nuevo motor conserva ilustraciones reutilizables y su procedencia en `REFERENCIAS_VISUALES_WEB/REFERENCIAS_VISUALES.json`, e imágenes propias/autorizadas en `REFERENCIAS_PROPIAS`. No reutiliza las cachés gráficas antiguas. Los nombres de personajes de juegos de terceros sirven para localizar metadatos y enlaces; no se descargan sus sprites.
- Las alturas físicas consultadas se guardan en `PROYECTOS/<mob>/ALTURA_FISICA.json`.
- En ejecuciones posteriores se reutilizan los manifiestos y los archivos locales. Si falta un archivo referenciado, la caché se considera incompleta y se vuelve a consultar.
- En CREAR DESDE CERO, la casilla **Actualizar referencias online** del modo referencia permite ignorar la caché expresamente y volver a buscar. Por defecto no se repiten búsquedas; desde 6.24.1 el menú de operaciones de SPR/ACT no muestra esa casilla.
- Las carpetas de referencias descargadas no se eliminan al regenerar las animaciones; solo se reconstruye la subcarpeta temporal `ANIMACIONES`.

Los índices ACT se conservan sin atribuirles un significado universal. Los bloques de ocho direcciones se usan para seleccionar las poses base, no para inventar estados o acciones que no existan en la plantilla.

## Procesamiento masivo

Desde 6.21.2 el estado de estructura validada y revisión visual pendiente es independiente de las incidencias de generación. Un par que respeta los máximos SPR, los conteos ACT, los intervalos y las referencias se contabiliza como válido; la calidad de las poses todavía requiere verificarlo en el cliente. El informe indica las alertas de diagnóstico y los perfiles aproximados. No era necesario regenerar los pares producidos por 6.21.1 para corregir ese mensaje; las parejas creadas solo desde plantilla con versiones anteriores a 6.21.3 sí necesitan ajustar su tamaño real.


La operación se elige una sola vez antes de iniciar el lote. En tamaño real se consultan las alturas de cada mob y solo se pregunta manualmente por las que no se encuentran. En modo plantilla procedural, cada mob selecciona su patrón de movimiento mediante perfiles locales y analiza el SPR y genera su diseño original. La búsqueda de inspiración genérica es auxiliar y su fallo no interrumpe el lote. El lote procedural usa la variante 0 automáticamente. Para procesar con imágenes importadas o referencias web aptas, se ofrece **GENERAR LOTE DESDE REFERENCIAS** en CREAR DESDE IMAGEN y se informa de los pendientes si falta material apto. No utiliza servicios de IA.
