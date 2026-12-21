# IA local — 6.35.0

## Uso

La operación existente **MEJORA GRÁFICA A TAMAÑO REAL** funciona para una
pareja o un lote de SPR/ACT propios o autorizados. No hay opciones nuevas.
Orden de decisión: referencia HD compatible ya registrada > modelos locales
si son apropiados > filtros clásicos. Una referencia HD registrada pero inválida
continúa siendo un error explícito para evitar sustituir una salida correcta.

En Windows, `INICIAR.bat` crea un entorno Python aislado en `.venv` e instala
las dependencias si faltan. La primera instalación puede requerir Internet;
los pesos están incluidos y verificados por SHA-256. Las ejecuciones posteriores
no requieren conexión. No hay API, cuenta, clave, cuota, facturación ni envío
de SPR, ACT o imágenes. El coste es únicamente el equipo y electricidad propios.
No se descarga arte ni se identifica o redibuja un personaje por nombre.

## Selección automática

- **Pixel model**: modelo estadístico de vecindad entrenado con 2200 figuras
  geométricas originales a 48 px, reducidas a 24/12 px. Predice subpíxeles según
  igualdad de índices de una ventana 3×3. Conserva exactamente los índices
  disponibles en la vecindad y el alfa, con Scale2x si no reconoce un patrón con
  suficiente soporte y confianza. Su inferencia es ligera y se usa en CPU
  incluso con GPU: no requiere OpenCV contrib ni un acelerador.
- **ESPCN**: red convolucional preentrenada para superresolución de color.
  Se aplica únicamente a bancos RGBA con degradados continuos compatibles.
  Se evalúa una inferencia real con OpenCV DNN en CPU y, si el runtime los
  ofrece, CUDA/OpenCL. Solo se elige un destino que reproduzca el control CPU
  y sea materialmente más rápido. Los wheels estándar de OpenCV pueden no
  incluir CUDA/OpenCL utilizable; no se presupone que una tarjeta NVIDIA/AMD/Intel
  implique aceleración. Si falla el acelerador durante el lote, reintenta CPU
  para todo el banco; si tampoco es fiable, vuelve a filtros.
- RAM disponible y procesadores lógicos se detectan automáticamente.
  Se limita el uso de hilos OpenCV a la mitad de los lógicos, máximo cuatro.
  Presupuesto de preparación 64 MiB por pareja (texturas), además de comprobar
  RAM disponible, dimensión máxima 256 px y longitud RLE uint16 de SPR 2.1.
  4x solo cuando todas las celdas miden como máximo 16 px por lado; 2x en otro caso.
  Un factor mayor de textura no cambia la altura real: se compensa en ACT.
- No se añaden celdas ni poses, y los píxeles de celdas idénticas se calculan
  una sola vez por pareja. Se preservan alfa y paleta originales. Se utiliza
  un tratamiento estable por banco; los cambios no generan nuevos movimientos.
  Si el modelo no aporta cambios respecto al filtro, se usa el filtro habitual.

La vía de escalado existente conserva la calibración real, ACT 2.3/2.5,
referencias, geometría proporcional, duración, acciones, anclajes y fotogramas.
El informe distingue HD, IA local, CPU/destino probado y filtros de respaldo.
El peso puede aumentar por resolución de cada celda, no por más fotogramas.

## Comparación previa

Pruebas reproducibles: `python tests/benchmark_local_ai.py`.
El error de índices usa 200 figuras sintéticas no usadas en entrenamiento,
con semilla independiente y máscara alfa idéntica. Menor es mejor.
La métrica RGBA es error absoluto medio de RGB compuesto sobre fondo fijo,
en resolución común 48×48; no es una puntuación subjetiva de calidad.

| Grupo | Filtro anterior / Scale2x repetido | Modelo | Error relativo menor |
|---|---:|---:|---:|
| Índices, 2x | 7,199 % | 5,643 % | 21,6 % |
| Índices, 4x | 12,776 % | 11,082 % | 13,3 % |
| RGBA degradado, 12→48 | 4,423 | 3,965 | 10,4 % |
| RGBA degradado, 24→48 | 2,634 | 2,530 | 3,9 % |
| RGBA vetas, 12→48 | 8,989 | 9,147 | empeora |
| RGBA vetas, 24→48 | 5,996 | 6,310 | empeora |

También se ejecutaron los pesos FSRCNN x2/x4 y Real-ESRGAN
(realesr-animevideov3, ncnn CPU) sobre las cuatro formas originales de
`benchmark_graphics.py`. En promedio no mejoraron el filtro previo en esa
muestra; Real-ESRGAN tendía a suavizar/modificar más los detalles. No se
distribuyen ni activan esos modelos. ESPCN solo se activa para degradados
compatibles; el resto de RGBA conserva los filtros previstos.

Estas pruebas se ejecutaron en CPU; no había GPU disponible para comprobar
aceleración física. Las pruebas de detección y control de destino se hacen
en cada ordenador. No se garantiza una mejora en todos los sprites, ni se
pueden recuperar detalles que no están en los píxeles originales. Para una
mejora artística más fuerte se necesitan celdas HD propias/autorizadas
correspondientes a las mismas poses. La revisión visual en el cliente sigue
siendo necesaria.

## Pesos

Ver `MODELOS_IA/README.md`. El modelo de vecindad se puede volver a entrenar
con `python tests/train_pixel_shape.py /ruta/nuevo_modelo.npz`; la aplicación
no entrena durante el procesamiento de los mobs.
