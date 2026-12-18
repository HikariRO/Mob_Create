# HikariRO Automatic Mob Creator

Aplicación de escritorio para trabajar con sprites de mobs de Ragnarok Online (rAthena).

## Versión 6.3

- Procesamiento y escalado de mobs existentes SPR/ACT.
- Descarga de referencias de personajes mediante PokéAPI.
- **Creación desde cero sin plantilla:** genera SPR 0x0200 y ACT 2.3 a partir de una carpeta de PNG.
- Crea 40 acciones genéricas en el ACT, reutilizando la secuencia PNG aportada.
- Validación estructural y protección contra sobrescritura.

## Inicio

En Windows 10/11, instala Python 3.10 o superior y ejecuta `INICIAR.bat`.

## Crear un mob sin plantilla

1. (Opcional) Descarga referencias desde PokéAPI.
2. Pulsa **PREPARAR BASE CON SPRITE DESCARGADO** o selecciona una carpeta con PNG.
3. Los PNG se ordenan alfabéticamente y cada uno se convierte en un sprite RGBA.
4. Indica el nombre del mob y pulsa **CREAR SPR + ACT**.
5. Los archivos se guardan en `RESULTADOS/<nombre>.spr` y `RESULTADOS/<nombre>.act`.

El ACT inicial incluye 40 acciones genéricas, cada una reproduciendo la secuencia PNG completa. No se requieren mobs existentes ni archivos SPR/ACT de plantilla. Estas acciones no distinguen todavía entre caminar, atacar, recibir daño o morir; para ello habrá que definir secuencias específicas por acción y dirección.

## Pruebas

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```
