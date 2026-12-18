# HikariRO Automatic Mob Creator

Aplicación de escritorio para trabajar con sprites de mobs de Ragnarok Online (rAthena).

## Versión 6.2

- Escalado de mobs existentes SPR/ACT.
- Descarga de referencias de personajes mediante PokéAPI.
- Creación de un mob independiente a partir de una plantilla SPR + ACT y una secuencia de frames PNG aportados por el usuario.
- Validación estructural y protección de los archivos originales.

## Inicio

En Windows 10/11, instala Python 3.10 o superior y ejecuta `INICIAR.bat`.

## Crear un mob desde una plantilla

1. Añade pares de plantilla `.spr` + `.act` a `PLANTILLAS/` o utiliza pares en `ENTRADA/`.
2. En la pestaña **CREAR DESDE CERO**, selecciona la plantilla.
3. Selecciona una carpeta que contenga exactamente un PNG por cada imagen del SPR, en orden alfabético.
4. Indica un nombre nuevo y pulsa **CREAR SPR + ACT**.
5. Revisa `RESULTADOS/` y prueba el mob en el cliente Ragnarok Online.

La plantilla aporta estructura de animación y tiempos. Los PNG aportan los gráficos. La aplicación no inventa automáticamente los frames de animación que no se hayan proporcionado.

## Pruebas

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```
