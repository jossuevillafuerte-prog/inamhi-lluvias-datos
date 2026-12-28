# Lluvias del INAMHI por cantón (Ecuador)

Este repositorio lee dos documentos públicos y pasa el nivel de lluvia de cada cantón a `datos/INAMHI_lluvias.xlsx`:

- la [advertencia meteorológica vigente](https://www.inamhi.gob.ec/pronostico/advertencia.pdf) del INAMHI;
- el [pronóstico de 12 horas](https://alertasecuador.gob.ec/infografias/pronostico/pronostico.pdf) del INAMHI que publica la SNGR.

`datos/estado.json` indica la última revisión, la vigencia de cada documento y si alguno no se pudo leer con seguridad (`avisos`).

La lectura es automática, a partir de imágenes. No es un producto oficial del INAMHI ni de la SNGR y no sirve para tomar decisiones de emergencia: ante cualquier diferencia, vale el documento original.

Límites cantonales: pabl-o-ce/Ecuador-geoJSON (MIT).
