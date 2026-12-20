# Mejora gráfica local (6.28.0)

El modo independiente **MOB / NPC EXISTENTE → PROCESAR SPR/ACT SELECCIONADO → MEJORA GRÁFICA** compara tres filtros sobre una misma celda visible de reposo y muestra las diferencias respecto al escalado 2x de píxel original. No descarga referencias, reconstruye anatomías ni utiliza servicios de IA.

- **Píxel original:** vecino más próximo, referencia de comparación.
- **Bordes adaptativos:** regla Scale2x limitada a la máscara alfa original; conserva los colores indexados existentes.
- **Suavizado conservador:** interpola RGB premultiplicado, mezcla con el original y conserva la máscara alfa. En SPR indexado restringe el resultado a índices presentes en la celda original, preservando la paleta.

En la prueba de una criatura geométrica original de 24 × 24 px, a 48 × 48 px, el vecino más próximo sirve de control (0 píxeles distintos), el adaptativo modifica 88 de 2304 píxeles y el suavizado conservador 18. Las máscaras opacas y los colores indexados existentes coinciden con el origen. El filtro adaptativo es el predeterminado para diseños propios, pues no interpola colores. La comparación es a igual ampliación, no una simulación del zoom del cliente. El efecto puede ser muy discreto en sprites con pocos píxeles: no recupera detalles que no están presentes.

## Exportación y validación

Solo para diseños originales propios confirmados, se puede aplicar el filtro a todas las celdas y procesar un lote. Para personajes de juegos reconocidos, la comparación permanece en pantalla, sin exportar el material modificado. No incluye una modificación del renderizador de HikariRO. No hay reproducibilidad de arte de terceros mediante este modo.

La resolución de cada celda aumenta 2x, no su número. Se conservan el banco SPR, la paleta, los índices, la máscara alfa, acciones, fotogramas, direcciones, eventos e intervalos ACT; los desplazamientos, dimensiones y multiplicadores ACT se ajustan a la altura de catálogo. Los archivos de ENTRADA no cambian. Las celdas incompatibles con la textura conservadora de 256 px o con RLE de SPR 2.1 se rechazan. Antes de publicar el par se verifica el formato, los conteos, la paleta, las referencias ACT y la altura visible (tolerancia 2 px). Los informes quedan en PROYECTOS/<nombre>/MEJORA_GRAFICA.json. El tamaño en bytes puede aumentar aunque no haya fotogramas adicionales; se registra el peso anterior y posterior.

## Calibración Tarou/Rattata

Se mide la mediana de la altura visible de las animaciones en reposo, excluyendo transparencia y respetando capas y escala ACT. Tarou: 22 px visibles, 28 celdas SPR, 40 acciones y 512 fotogramas ACT. Referencia física de Rattata: 30 cm. Se conserva el máximo de C. Raydric (164,125 px a 880 cm).

La recta común es `22 + (altura_cm - 30) * (164.125 - 22) / (880 - 30)`. El mínimo de 20 cm resulta 20,327941 px. Rattata pasa de aproximadamente 28,10 a 22 px; no es una bonificación exclusiva. Es una adaptación lineal de diferencias, no una escala física 1:1. Si se regeneran tamaños, debe aplicarse la misma calibración a todo el catálogo. Las medidas del juego real dependen también del zoom y de la proyección; se requiere revisión en el cliente.
