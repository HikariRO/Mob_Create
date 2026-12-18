# HikariRO Automatic Mob Creator


## Historial de cambios

### 6.9.0
- Procesamiento masivo sin IA ni API: busca referencias web y reconstruye los SPR/ACT a partir de fotogramas reales compuestos desde las capas de cada frame ACT original.
- El SPR/ACT original se usa como fuente de identidad y movimiento, nunca como plantilla de salida ni se sobrescribe.
- Distribuye los frames recuperados en cinco grupos de ocho direcciones y genera un par SPR/ACT nuevo.
- Guarda un informe por mob con referencias, frames extraídos, acciones/direcciones ausentes, fallbacks y validación visual.
- Los movimientos que no existen en los recursos de origen no se inventan; quedan señalados como incompletos.

### 6.8.0
- Diagnóstico de animaciones SPR/ACT: acciones vacías o estáticas, secuencias repetidas y referencias SPR inválidas.
- Importación universal de secuencias PNG organizadas por acción y dirección para crear SPR/ACT sin plantilla.
- El programa informa de acciones y direcciones que usan frames de fallback; no declara completa una animación sin movimiento visual detectado.
- En el modo de mob existente se puede generar un nuevo SPR/ACT desde PNG sin modificar el original.
- Búsqueda de frames con extensiones PNG no sensibles a mayúsculas y orden natural de nombres.


Aplicación de escritorio para crear y revisar sprites SPR/ACT de mobs y personajes de Ragnarok Online (rAthena).

## Versión 6.9.0

- Procesamiento de mobs existentes SPR/ACT con escalado sin alterar los originales.\n- Procesamiento masivo reconstruye pares SPR/ACT nuevos usando las capas de animación reales del ACT original; consulta referencias online, pero no usa IA, APIs generativas ni servicios de pago.
- Diagnóstico de animación para detectar acciones vacías, acciones con un solo frame visual, referencias SPR inválidas y secuencias de acciones repetidas.
- El diagnóstico no asigna nombres universales a los índices ACT: informa por índice porque la semántica puede depender del tipo de sprite y del cliente.
- Búsqueda individual y masiva de referencias visuales desde Wikimedia Commons, conservando el origen y la licencia disponible.
- Búsqueda inteligente por nombres técnicos como `Poke_004_Salameche`, con alias localizados como `Charmander`.
- Creación autónoma SPR 0x0200 + ACT 2.3, sin requerir una plantilla SPR/ACT.
- Importación universal de PNG organizados por acciones y direcciones.
- Validación de referencias entre capas ACT e imágenes SPR antes de exportar.
- Informe JSON con las acciones y direcciones que usan secuencias de fallback. No se presentan como animaciones completas las acciones que faltan.

## Inicio

En Windows 10/11, instala Python 3.10 o superior y ejecuta `INICIAR.bat`.

## Crear un mob desde cero

En la pestaña **CREAR DESDE CERO** puedes elegir una carpeta de PNG y generar el SPR/ACT de cualquier mob o personaje. También se conserva la descarga automática de referencias y frames Pokémon mediante PokéAPI.

Para crear animaciones diferenciadas, organiza las imágenes así:

```text
mis_frames/
  idle/
    0/
      frame_001.png
      frame_002.png
    1/
      frame_001.png
    ...
    7/
      frame_001.png
  walk/
    0/
      frame_001.png
      frame_002.png
    ...
    7/
      frame_001.png
  attack/
    0/
      frame_001.png
    ...
    7/
      frame_001.png
  damage/
    0/
      frame_001.png
    ...
    7/
      frame_001.png
  death/
    0/
      frame_001.png
    ...
    7/
      frame_001.png
```

También se admiten PNG directamente dentro de cada carpeta de acción; en ese caso se comparte la misma secuencia entre las ocho direcciones. Si solo hay PNG en la raíz, se interpretan como secuencia de reposo. Las acciones o direcciones no aportadas usan reposo como fallback para mantener un ACT utilizable, pero quedan identificadas en el informe y la interfaz advierte que la animación está incompleta. El programa no inventa movimientos a partir de una ilustración estática.

La distribución de los 40 slots generados es de cinco grupos de ocho direcciones, en este orden: reposo, caminar, atacar, daño y muerte. Los subdirectorios numéricos `0` a `7` son slots direccionales; no se presupone que correspondan a una orientación cardinal concreta en todos los clientes.

Los archivos se guardan en `RESULTADOS/<nombre>.spr` y `RESULTADOS/<nombre>.act`, con un informe `<nombre>_VALIDACION.json`.

## Mob existente

En **MOB EXISTENTE**, selecciona un mob y pulsa **ANALIZAR ANIMACIÓN** para revisar el ACT/SPR sin modificarlo. También puedes pulsar **GENERAR NUEVO SPR/ACT DESDE PNG** para crear un par independiente a partir de secuencias organizadas; el archivo original no se utiliza como plantilla ni se sobrescribe. Al procesar un mob, el diagnóstico también se añade al resultado. Detecta:
- Acciones sin frames o sin capas que referencien SPR.
- Acciones que solo muestran una imagen visual.
- Secuencias idénticas reutilizadas por varias acciones.
- Referencias a índices SPR inexistentes.

El procesamiento de un mob existente conserva el número de acciones y frames originales; no inventa las acciones que falten. Las referencias descargadas desde Wikimedia Commons son material visual de consulta y no se convierten automáticamente en animaciones, porque una ilustración no contiene los fotogramas de caminar, atacar o morir.

## Procesamiento masivo sin IA

En **MOB EXISTENTE**, el botón **PROCESAR TODOS LOS MOBS** realiza una reconstrucción local:
1. Busca referencias visuales en Wikimedia Commons y guarda el manifiesto con URL/licencia disponible.
2. Lee el SPR/ACT de entrada y compone cada frame visible a partir de las capas y referencias SPR del ACT.
3. Clasifica los índices de acción en cinco grupos de ocho direcciones (reposo, caminar, atacar, daño y muerte), de acuerdo con la distribución usada por el generador de esta herramienta.
4. Para acciones que falten, genera ciclos 2D procedurales a partir de la pose idle de cada dirección disponible: desplazamiento, escala, rotación y tinte. No requiere modelos ni servicios externos.
5. Genera un SPR/ACT nuevo en `RESULTADOS/<mob>_REBUILD.spr/.act`; nunca sobrescribe los archivos de `ENTRADA`.
6. Ejecuta el validador y guarda `PROYECTOS/<mob>/RECONSTRUCCION_LOCAL/PROCESAMIENTO_MASIVO.json`.

No requiere IA, clave API, conexión a un servicio generativo ni pagos. La conexión a Internet solo se utiliza para descargar referencias visuales.

**Límite importante:** una imagen estática no contiene información suficiente para deducir anatomía ni poses nuevas auténticas. Para evitar dejar huecos, las acciones ausentes se aproximan mediante transformaciones 2D del sprite de reposo. El resultado sí tiene movimiento entre fotogramas, pero puede parecer rígido o poco natural: el informe separa los frames nativos de los procedurales. Las direcciones sin una pose de reposo propia continúan señaladas como fallback. Las referencias web se guardan para consulta, pero no se convierten automáticamente en animaciones porque podrían representar otra pose, escala o personaje.

## Búsqueda de referencias online

En la pestaña **MOB EXISTENTE** puedes buscar referencias para un mob seleccionado o para todos los SPR detectados. Los resultados se guardan por mob en `PROYECTOS/<mob>/REFERENCIAS_WEB` junto con un manifiesto de fuentes y licencias. Son referencias visuales: deben revisarse y no garantizan ser sprites originales ni animaciones.

## Pruebas

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

La validación automática comprueba estructura y variedad de referencias, pero la compatibilidad final debe verificarse en el cliente Ragnarok Online utilizado por el servidor.
