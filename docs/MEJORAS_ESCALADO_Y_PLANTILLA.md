# Tamaño físico y animaciones desde plantilla

## Escalar a tamaño real

La operación **TAMAÑO REAL** no solicita SPR/ACT de personaje humano ni usa píxeles de capturas de pantalla.

1. El programa busca la altura física del personaje en fuentes públicas.
2. Para Pokémon identificados por número/nombre, consulta PokéAPI (altura en decímetros).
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

1. Se usa el mob seleccionado como plantilla de estructura: se conservan exactamente las acciones e intervalos originales, sin ampliar automáticamente a 40.
2. Se consultan referencias del personaje y búsquedas específicas para reposo, caminar, atacar, recibir daño y morir.
3. Los GIF se leen completos, sin reducirlos a cuatro fotogramas (máximo de seguridad: 1000 frames por archivo).
4. Los grupos semánticos se asignan únicamente a los índices que existen en el ACT: bloques de ocho direcciones por estado. Se respeta también el número de frames de cada acción del ACT como máximo de frames para la secuencia web.
5. Si no se encuentra una referencia animada fiable para caminar, atacar, daño, muerte o una dirección, el slot permanece vacío y el informe lo marca como incompleto. No se repite una pose estática para fingir movimiento ni se inventa una animación mediante deformaciones 2D.
6. Las acciones del ACT que no tienen una referencia animada compatible quedan vacías y se enumeran en el informe. Si el ACT de entrada solo contiene reposo, el resultado no puede incluir caminar/atacar/morir sin utilizar una plantilla con esas acciones.

La salida conserva el nombre original: `<nombre>.spr` + `<nombre>.act`. Los originales de `ENTRADA` no se modifican. `RESULTADOS` contiene únicamente los pares SPR/ACT; los informes y archivos auxiliares se guardan en `PROYECTOS`.

## Fuentes de datos

- [PokéAPI](https://pokeapi.co/): altura de Pokédex en decímetros.
- [Wikidata](https://www.wikidata.org/): propiedad de altura física P2048, cuando está declarada.
- [rAthena mob database documentation](https://github.com/rathena/rathena/wiki/Custom-Mobs): la propiedad Scale distingue Small, Medium y Large, pero no define centímetros.
- [rAthena ACT documentation](https://github.com/rathena/rathena/wiki/Acts): explica que las acciones numeradas cubren estados como estar de pie, sentarse, correr, atacar y morir, y que cada acción puede tener direcciones.

## Correcciones tras pruebas de usuario

- **Tamaño real:** no extrae cada frame del ACT para volver a reconstruir un SPR. Conserva cada celda original o la amplía una sola vez (2x seguro), conserva paleta y cantidad de imágenes, y aplica la geometría y los multiplicadores de capa ACT según la calibración visual. El número de acciones y frames ACT debe ser idéntico antes y después.
- **Nuevo desde plantilla:** no amplía automáticamente un ACT corto a 40 acciones. Conserva exactamente las acciones, sus intervalos y el número de frames por acción del ACT de entrada. Las referencias web se asignan solo a los slots que existen; si un GIF supera el número de frames del slot, se seleccionan frames distribuidos uniformemente.
- **Nombres:** los archivos SPR/ACT de salida conservan el nombre base original, sin sufijos `_REAL` ni `_TEMPLATE`. Si ya existen, la interfaz pregunta antes de reemplazarlos; nunca modifica ENTRADA.
- **RESULTADOS:** únicamente los dos archivos SPR y ACT; informes y caché permanecen en PROYECTOS.

## Caché persistente de PROYECTOS

- Las búsquedas de Wikimedia Commons y el catálogo de The Spriters Resource se guardan en manifiestos dentro de `PROYECTOS/<mob>/REFERENCIAS_WEB`.
- Los sprites de Pokémon descargados se conservan en `REFERENCIAS.json`; los resultados de imágenes de Wikimedia se conservan por separado en `REFERENCIAS_WEB.json`.
- Las alturas físicas consultadas se guardan en `PROYECTOS/<mob>/ALTURA_FISICA.json`.
- En ejecuciones posteriores se reutilizan los manifiestos y los archivos locales. Si falta un archivo referenciado, la caché se considera incompleta y se vuelve a consultar.
- La casilla **Actualizar referencias online** permite ignorar la caché expresamente y volver a buscar. Por defecto no se repiten búsquedas.
- Las carpetas de referencias descargadas no se eliminan al regenerar las animaciones; solo se reconstruye la subcarpeta temporal `ANIMACIONES`.

Los índices ACT representan variantes direccionales: cada estado se organiza en bloques de ocho direcciones (reposo 0–7, caminar 8–15, atacar 16–23, daño 24–31 y muerte 32–39). Se conserva exactamente el número de acciones del ACT de entrada; no se inventan acciones para completar 40. Los índices disponibles se interpretan en bloques de ocho direcciones por estado. Se registra también el número de frames de cada acción del ACT original. Cada secuencia se rellena únicamente con referencias animadas reales. Si una referencia tiene más frames que los indicados por el ACT de plantilla, se selecciona una muestra uniforme hasta el máximo original; nunca se multiplica una secuencia para rellenar frames. Se extraen todos los frames del GIF original, no miniaturas aplanadas, y no se crean poses artificiales para rellenar estados sin referencias.

## Procesamiento masivo

La operación se elige una sola vez antes de iniciar el lote. En tamaño real se consultan las alturas de cada mob y solo se pregunta manualmente por las que no se encuentran. En modo plantilla, cada mob utiliza su propio SPR/ACT como plantilla.
