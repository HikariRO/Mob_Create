# HikariRO Automatic Mob Creator — Plan de desarrollo 6.2

## Estado de partida

Esta rama se ha creado para preparar la funcionalidad **Crear mob desde cero**. En el momento de iniciar el trabajo, la rama `main` solo contiene el README inicial; todavía no está disponible el código fuente de la aplicación ni sus recursos de prueba. Por tanto, este documento define el alcance y los criterios técnicos, pero no afirma que la funcionalidad esté implementada.

## Objetivo

Crear un mob nuevo para rAthena a partir de una plantilla de mob existente, reutilizando la estructura de animación ACT y sustituyendo los gráficos por los del personaje nuevo, sin alterar nunca los archivos originales.

## Flujo previsto

1. **Elegir personaje y referencias**
   - Buscar/descargar las referencias disponibles del personaje.
   - Registrar el origen y la resolución de cada imagen.
   - Distinguir claramente entre ilustración conceptual e imágenes utilizables como frames del sprite.

2. **Elegir plantilla**
   - Explorar los mobs disponibles en las carpetas de recursos indicadas por el usuario.
   - Mostrar nombre/ID y una previsualización cuando exista.
   - Permitir cambiar de plantilla antes de generar.
   - Copiar los recursos de la plantilla a un espacio de trabajo temporal; nunca editar los originales.

3. **Preparar gráficos**
   - Importar y analizar el SPR y ACT de la plantilla.
   - Inventariar acciones, frames, capas, índices de sprite, offsets y paletas/transparencias que soporte el formato.
   - Asociar los frames gráficos nuevos a las referencias de la plantilla.
   - Permitir revisar y corregir el mapeo antes de reconstruir.

4. **Adaptar y reconstruir**
   - Mantener la estructura temporal de animación de la plantilla cuando sea compatible.
   - Ajustar tamaño, anclajes/offsets y transparencia con previsualización.
   - Reconstruir SPR y ACT sin descartar datos desconocidos del ACT.
   - Si una característica del formato no puede conservarse con seguridad, detener la exportación y mostrar un error claro en vez de producir archivos posiblemente corruptos.

5. **Validar y exportar**
   - Validar referencias de sprites, índices, dimensiones y consistencia SPR/ACT.
   - Mostrar advertencias y errores antes de exportar.
   - Exportar a una carpeta final limpia dentro de `RESULTADOS`, sin directorios intermedios innecesarios.
   - Asignar identidad/nombre de salida independiente de la plantilla.
   - No sobrescribir resultados anteriores sin confirmación explícita.

## Principios de seguridad de datos

- Los archivos originales de la plantilla son solo lectura.
- Todo el trabajo se realiza sobre copias en un directorio de proyecto/temporal.
- La exportación crea un mob independiente.
- No se modifica ningún mob del servidor ni archivos de datos originales.
- Las operaciones de escritura deben ser atómicas cuando sea posible: generar primero en una carpeta temporal, validar y después mover al destino final.

## Límite importante: referencias estáticas y animación

Una ilustración estática descargada de una API no contiene por sí sola los fotogramas necesarios para caminar, atacar, recibir daño, morir, etc. La plantilla puede aportar el calendario y la estructura de animación, pero para obtener una animación visual coherente del nuevo personaje se necesitan frames del personaje, ya sea de sprites existentes, material proporcionado por el usuario o un proceso explícito de creación/edición de frames. No se debe presentar una imagen estática escalada como si fuera una animación nueva completa.

## Criterios de aceptación

- Se puede seleccionar y cambiar la plantilla.
- La aplicación conserva una copia intacta de los recursos originales.
- El usuario puede inspeccionar el mapeo gráfico antes de reconstruir.
- La salida contiene SPR y ACT coherentes y verificables.
- El mob exportado es independiente de la plantilla.
- Los resultados quedan en una carpeta final clara y no se sobrescriben silenciosamente.
- Los errores de formato o de mapeo impiden exportaciones inválidas.

## Próximo paso técnico bloqueante

Incorporar a este repositorio el código fuente completo de la última versión real disponible (por ejemplo, 6.0 o 6.1 si existe), incluyendo `src/`, recursos de referencia, ejemplos y archivos de configuración. Con esa base se podrá adaptar la arquitectura existente en lugar de crear una segunda aplicación incompatible.
