# HikariRO Automatic Mob Creator

Aplicación de escritorio para trabajar con sprites de mobs de Ragnarok Online (rAthena).

## Versión 6.3

- Procesamiento y escalado de mobs existentes SPR/ACT.
- Descarga de referencias de personajes mediante PokéAPI.
- Extracción automática de frames PNG desde el sprite animado cuando está disponible; si no, usa el sprite frontal como frame único.
- Carga automática de los frames descargados en la pestaña de creación, sin seleccionar manualmente una carpeta.
- **Creación desde cero sin plantilla:** genera SPR 0x0200 y ACT 2.3 a partir de una carpeta de PNG.
- Crea 40 acciones genéricas en el ACT, reutilizando la secuencia PNG aportada.
- Validación estructural y protección contra sobrescritura.

## Inicio

En Windows 10/11, instala Python 3.10 o superior y ejecuta `INICIAR.bat`.

## Crear un mob sin plantilla

1. Escribe el nombre del personaje y pulsa **DESCARGAR REFERENCIAS**.
2. La aplicación descarga las referencias y extrae automáticamente los frames PNG del sprite animado de PokéAPI cuando está disponible. Si no hay animación, carga el sprite frontal como un único frame.
3. Los frames quedan cargados automáticamente; no es necesario elegir una carpeta.
4. Pulsa **CREAR SPR + ACT**.
5. Los archivos se guardan en `RESULTADOS/<nombre>.spr` y `RESULTADOS/<nombre>.act`.

El ACT inicial incluye 40 acciones genéricas, cada una reproduciendo la secuencia PNG completa. No se requieren mobs existentes ni archivos SPR/ACT de plantilla. Estas acciones no distinguen todavía entre caminar, atacar, recibir daño o morir; para ello habrá que definir secuencias específicas por acción y dirección.

## Pruebas

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```
