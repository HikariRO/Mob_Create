# HikariRO Automatic Mob Creator


## Historial de cambios

### 6.8.0
- Diagnóstico de animaciones SPR/ACT: acciones vacías o estáticas, secuencias repetidas y referencias SPR inválidas.
- Importación universal de secuencias PNG organizadas por acción y dirección para crear SPR/ACT sin plantilla.
- El programa informa de acciones y direcciones que usan frames de fallback; no declara completa una animación sin movimiento visual detectado.
- En el modo de mob existente se puede generar un nuevo SPR/ACT desde PNG sin modificar el original.
- Búsqueda de frames con extensiones PNG no sensibles a mayúsculas y orden natural de nombres.


Aplicación de escritorio para crear y revisar sprites SPR/ACT de mobs y personajes de Ragnarok Online (rAthena).

## Versión 6.8.0

- Procesamiento de mobs existentes SPR/ACT con escalado sin alterar los originales.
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

## Búsqueda de referencias online

En la pestaña **MOB EXISTENTE** puedes buscar referencias para un mob seleccionado o para todos los SPR detectados. Los resultados se guardan por mob en `PROYECTOS/<mob>/REFERENCIAS_WEB` junto con un manifiesto de fuentes y licencias. Son referencias visuales: deben revisarse y no garantizan ser sprites originales ni animaciones.

## Pruebas

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

La validación automática comprueba estructura y variedad de referencias, pero la compatibilidad final debe verificarse en el cliente Ragnarok Online utilizado por el servidor.
