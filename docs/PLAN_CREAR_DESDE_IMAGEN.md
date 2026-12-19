# Plan: CREAR DESDE IMAGEN

## Objetivo

Añadir un tercer flujo de creación de mobs/personajes a partir de una imagen aportada por el usuario, independiente de MOB EXISTENTE y CREAR DESDE CERO.

## Estado actual

La interfaz inicial está incorporada en la pestaña **CREAR DESDE IMAGEN**:

- Selección de una imagen desde el PC.
- Campo para introducir una URL de imagen.
- El botón de generación SPR/ACT permanece desactivado.
- No se descarga, transforma ni procesa ninguna imagen en este modo todavía.

## Flujo funcional previsto

1. **Origen:** importar desde el PC o proporcionar una URL HTTP/HTTPS.
2. **Validación:** comprobar que el archivo es una imagen admitida, que puede decodificarse y que sus dimensiones/tamaño son razonables. Para URLs, validar el esquema, redirecciones, tipo de contenido y tamaño descargado; evitar rutas locales, esquemas no HTTP y respuestas que no sean imágenes.
3. **Vista previa:** mostrar la imagen original y sus dimensiones antes de procesarla.
4. **Preparación:** permitir recortar el personaje, retirar o tratar el fondo y definir el encuadre/lienzo sin deformar las proporciones.
5. **Construcción:** convertir la imagen preparada a uno o varios frames SPR y crear una estructura ACT válida.
6. **Animación:** incorporar poses y secuencias reales cuando estén disponibles. Una sola imagen estática no permite deducir de forma fiable caminar, atacar, recibir daño, morir ni ocho direcciones. No se deben simular como movimiento auténtico mediante duplicados, espejos o deformaciones.
7. **Validación:** comprobar frames no vacíos, transparencia, referencias SPR válidas, dimensiones, acciones y compatibilidad estructural SPR/ACT.
8. **Salida:** guardar únicamente el par final `.spr` y `.act` en `RESULTADOS`; conservar imágenes intermedias, configuración e informes en `PROYECTOS`.

## Reglas de diseño

- Mantener este modo separado de MOB EXISTENTE y CREAR DESDE CERO.
- No modificar nunca el archivo de imagen original.
- Mantener la relación de aspecto; cualquier escalado debe ser explícito y verificable.
- Conservar la imagen de origen y metadatos de procedencia en la carpeta del proyecto.
- No declarar una animación completa si solo existe una imagen estática.
- La implementación debe reutilizar las rutinas existentes de construcción SPR/ACT y validación siempre que encajen, sin acoplar la importación de imagen al procesamiento de mobs existentes.

## Fases propuestas

- **Fase 1:** importación PC/URL, validación y vista previa.
- **Fase 2:** recorte, transparencia/fondo y normalización de lienzo.
- **Fase 3:** generación de SPR y ACT mínimo válido a partir de la imagen.
- **Fase 4:** sistema para incorporar poses y animaciones reales adicionales.
- **Fase 5:** pruebas automatizadas y verificación en el cliente Ragnarok Online.

La pestaña actual cubre únicamente la preparación visual de la Fase 1 (controles de origen); no debe confundirse con la implementación de importación, generación o animación.
