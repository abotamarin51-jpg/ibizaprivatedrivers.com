# Preparación aislada — 12 de diciembre de 2026

NO PUBLICAR NI INTEGRAR ESTE BORRADOR. Los ficheros están bajo .github: no activan código en la web.

Base exacta: accb7ce9415d4a1c85b2f62892262bf302689cc5 (PR63 y PR64 publicados).

prepare.py materializa dos candidatos en directorios temporales, nunca en main ni en los PR protegidos:
- commercial: nueve cambios del PR57 sobre main, conservando explícitamente la fecha 2026-12-11 de Multi-Day. El PR57 original no cambia.
- privacy: sustituye los arranques de GA4 reconocidos por un cargador temprano con consentimiento; utiliza el blob exacto de analytics.js del PR60 y elimina la emisión manual anterior que podría duplicar page_view. El PR60 original no cambia.

Bootstrap: ninguna carga del tag de Google antes de aceptación; send_page_view:false; un único page_view manual por documento; ubicación basada en canonical sin query/fragment; referente reducido al origen. Mantiene anuncios y Google Signals desactivados.

LIMITACIONES Y PUERTAS DE PUBLICACIÓN:
1. Este prototipo NO certifica los parámetros que construye la librería real de Google, Enhanced Measurement, búsqueda interna, historial ni enlaces salientes.
2. No se han leído ni cambiado los ajustes administrativos de GA4.
3. Se mantiene la URL del navegador sin modificar. El prototipo no incluye una política final de atribución para UTM/gclid: hay que verificar que no se filtran datos y que se conserva atribución legítima antes de publicar.
4. La retirada actual de consentimiento sigue el mecanismo existente de actualización y recarga; comprobar su tráfico real antes de cualquier aprobación.
5. El candidato materializado debe trasladarse a un diff de archivos públicos, revisarse de nuevo y recibir autorización expresa. Este PR de preparación no es una entrega lista para merge.
6. Revisión lingüística nativa y revisión de FAQ completas del PR57 continúan como requisitos independientes.

Todas las pruebas de navegador bloquean tráfico externo o sustituyen Google por un stub inerte. No se envían visitas de prueba, mensajes ni notificaciones IndexNow. No se suben artefactos de Pages ni se realizan despliegues.

Documentación primaria de referencia:
https://developers.google.com/analytics/devguides/collection/ga4/views
https://developers.google.com/analytics/devguides/collection/ga4/reference/config
https://support.google.com/analytics/answer/13544947
https://support.google.com/analytics/answer/9216061
