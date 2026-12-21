# Modelos locales

- `pixel_shape_model.npz`: modelo estadístico creado para este proyecto a partir
  de dibujos geométricos sintéticos originales. Código de entrenamiento:
  `tests/train_pixel_shape.py`. No contiene sprites de juegos ni archivos de ENTRADA.
- `ESPCN_x2.pb` y `ESPCN_x4.pb`: pesos originales de
  [TF-ESPCN, fannymonori](https://github.com/fannymonori/TF-ESPCN/tree/master/export),
  distribuidos bajo Apache 2.0; licencia upstream incluida en
  `ESPCN-LICENSE.txt`. Se conservan sin modificación.

Los SHA-256 esperados están en `src/local_superres.py`. Los pesos se cargan
desde este directorio sin red, sin descargas automáticas ni servicios de IA.
