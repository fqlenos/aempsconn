# CIMA response fixtures

These files are public responses of the AEMPS CIMA REST API (`https://cima.aemps.es/cima/rest`
and the `dochtml` document server), captured on 2026-11-27 with plain GET and POST requests and
then trimmed: paginated `resultados` lists were cut to two or three items, while the totals were
left as reported by CIMA. They contain public medicine data only and no personal data. Tests may
derive variants (other page numbers, totals or missing optional fields) as long as the item
structures stay as captured. Responses with HTTP 204 have an empty body and therefore no file.
