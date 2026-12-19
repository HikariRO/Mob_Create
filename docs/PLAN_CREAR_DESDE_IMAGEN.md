# CREAR DESDE IMAGEN

## Implementado desde 6.22.0

1. Introducir el nombre del mob y seleccionar una imagen del PC o una URL HTTPS pública.
2. Confirmar que la imagen es propia o que existe permiso para adaptarla.
3. Elegir la plantilla de movimiento (propuesta automática) y resolver la altura física.
4. Validar formato, tamaño (20 MiB, 16 megapíxeles) y procedencia; conservar la referencia en PROYECTOS.
5. Aislar el personaje (transparencia o fondo simple), recortar y reducir la resolución de procesamiento.
6. Transferir el movimiento de la plantilla local con OpenCV, compactar SPR y conservar sus conteos, secuencias e intervalos ACT; ajustar la altura visual con la calibración real común.
7. Validar estructura y publicar el par SPR/ACT en RESULTADOS, con informe de procedencia en PROYECTOS.

Las referencias importadas pueden reutilizarse en las otras rutas mediante el mismo nombre, sin volver a descargarlas. No se copia el archivo original a RESULTADOS ni se modifica. No se usa un servicio de IA.

## Importación por lotes (6.22.1)

Para evitar importar una imagen cada vez, pulsa **IMPORTAR CARPETA DE REFERENCIAS** en CREAR DESDE IMAGEN. Selecciona una carpeta que contenga imágenes propias o con permiso de adaptación y confirma su uso. Se asocian a las parejas SPR/ACT detectadas en ENTRADA por nombre base (prioridad), alias conocido o ID del catálogo. Si hay varias coincidencias o falta la imagen, se informa como pendiente y nunca se elige al azar. Las referencias importadas reemplazan solo la referencia activa del proyecto, no la pareja de ENTRADA ni RESULTADOS. Después ejecuta PROCESAR TODOS LOS SPR/ACT → NUEVO DESDE PLANTILLA.

Si Wikimedia está saturado o no responde, se reintenta un máximo de dos veces y se pausa la consulta temporalmente. Un manifiesto sin imágenes no impide una consulta posterior. Los detalles técnicos quedan en PROYECTOS; la ventana diferencia el fallo de servicio de la falta de imágenes aptas.

## Limitaciones pendientes

- No hay calibración anatómica, reconstrucción 3D ni creación de perspectivas auténticas a partir de una sola vista.
- No hay editor de recorte/segmentación ni selección manual de múltiples vistas. En imágenes con fondo complejo debe prepararse previamente el personaje aislado.
- La validación estructural no sustituye a la revisión visual en el cliente Ragnarok Online.
