# HikariRO Automatic Mob Creator

Aplicación de escritorio para trabajar con sprites de mobs de Ragnarok Online (rAthena).

## Versión 6.5

- Procesamiento y escalado de mobs existentes SPR/ACT.
- Búsqueda y descarga de referencias visuales por nombre desde Wikimedia Commons en la pestaña MOB EXISTENTE; guarda origen y licencia cuando está disponible.
- La búsqueda no modifica ni sustituye los SPR/ACT originales y no confunde ilustraciones estáticas con animaciones utilizables.
- Descarga de referencias de personajes mediante PokéAPI.
- Extracción automática de frames PNG desde el sprite animado cuando está disponible; si no, usa el sprite frontal como frame único.
- Carga automática de los frames descargados en la pestaña de creación, sin seleccionar manualmente una carpeta.
- **Creación completa en un único botón:** descarga referencias, extrae frames PNG y genera SPR 0x0200 + ACT 2.3 sin seleccionar carpetas.
- SPR indexado con paleta compartida y transparencia reservada; las capas ACT apuntan a frames indexados con contenido visible.
- Validación que comprueba que el SPR contiene frames indexados no vacíos.
- Crea 40 acciones genéricas en el ACT, reutilizando la secuencia PNG aportada.
- Validación estructural y protección contra sobrescritura.

## Inicio

En Windows 10/11, instala Python 3.10 o superior y ejecuta `INICIAR.bat`.

## Crear un mob sin plantilla

1. Escribe el nombre del personaje y pulsa **CREAR PERSONAJE**.
2. La aplicación descarga las referencias, extrae automáticamente los frames PNG disponibles y genera el SPR + ACT.
3. Los archivos se guardan en `RESULTADOS/<nombre>.spr` y `RESULTADOS/<nombre>.act`.

El ACT inicial incluye 40 acciones genéricas, cada una reproduciendo la secuencia PNG completa. No se requieren mobs existentes ni archivos SPR/ACT de plantilla. Estas acciones no distinguen todavía entre caminar, atacar, recibir daño o morir; para ello habrá que definir secuencias específicas por acción y dirección.

## Pruebas

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```


## Búsqueda de referencias online para mobs existentes

En la pestaña **MOB EXISTENTE** puedes buscar referencias para el mob seleccionado o usar **BUSCAR REFERENCIAS DE TODOS** para recorrer todos los SPR detectados. La búsqueda prueba variantes del nombre (espacios, guiones y contexto Ragnarok Online), combina resultados y evita descargar duplicados. Los resultados se guardan por mob en `PROYECTOS/<mob>/REFERENCIAS_WEB` junto con un manifiesto de fuentes y licencias. La búsqueda masiva continúa aunque falle un mob. Los resultados de Wikimedia Commons son referencias visuales y deben revisarse: no garantizan ser sprites originales ni animaciones.


### Búsqueda inteligente por nombre de mob

El buscador normaliza nombres de archivo antes de consultar: separa guiones y guiones bajos, elimina prefijos técnicos como `Poke` o `Mob`, descarta identificadores numéricos independientes y genera consultas con el nombre limpio y términos de contexto. También contempla alias localizados frecuentes de Pokémon (por ejemplo, `Poke_004_Salameche` se busca como `Salameche` y `Charmander`). El nombre original del archivo se conserva para nombrar la carpeta del proyecto.
