# HikariRO Automatic Mob Creator — Plan de desarrollo 6.2

## Objetivo

Crear mobs nuevos para rAthena a partir de una plantilla existente, reutilizando la estructura de animación ACT y sustituyendo sus gráficos, sin modificar los archivos originales.

## Flujo previsto

1. Buscar y descargar referencias del personaje, identificando cuáles son ilustraciones conceptuales y cuáles pueden utilizarse como frames.
2. Seleccionar una plantilla existente y previsualizarla; permitir cambiarla antes de generar.
3. Copiar SPR/ACT de la plantilla a un espacio de trabajo independiente y analizar acciones, frames, capas, índices, offsets y transparencias.
4. Asociar los gráficos nuevos a los frames de la plantilla y permitir revisar/corregir el mapeo.
5. Adaptar dimensiones, anclajes y transparencias; reconstruir SPR y ACT conservando la estructura compatible.
6. Validar índices, referencias, dimensiones y coherencia de los archivos.
7. Exportar el mob independiente a una carpeta final limpia dentro de RESULTADOS, sin sobrescribir salidas existentes silenciosamente.

## Protección de originales

- Los archivos originales de la plantilla serán de solo lectura.
- Todo el trabajo se hará sobre copias.
- La exportación generará un mob nuevo, independiente de la plantilla.
- La generación se realizará en temporal, se validará y solo entonces se moverá al destino final.

## Límite técnico importante

Una ilustración estática no contiene los fotogramas necesarios para animaciones como caminar, atacar, recibir daño o morir. La plantilla aporta la estructura y los tiempos, pero hacen falta frames del nuevo personaje (sprites existentes, material aportado o creación/edición explícita de frames). No se debe presentar una imagen estática escalada como una animación completa.

## Criterios de aceptación

- Selector de plantillas con previsualización y opción de cambiar.
- Originales intactos.
- Mapeo gráfico revisable antes de reconstruir.
- SPR y ACT coherentes y validados.
- Mob de salida independiente.
- Exportación clara y sin sobrescrituras silenciosas.

## Base de código necesaria

El repositorio debe contener el código fuente completo de la última versión real disponible, incluyendo `src/`, recursos, ejemplos y configuración. En el momento de crear este plan, la rama `main` solo contenía el README inicial; por tanto, la implementación debe comenzar después de incorporar esos archivos.
