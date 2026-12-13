# Fichas, insignias, simulador y «Gánale al modelo»

Capa de comunidad de la web (12/2026). Todo sale del PadelDB Score (ver `padeldb-score.md`).

## Fichas e insignias — `transform/build_gold_padeldb_fichas.py`
- `gold/padeldb_fichas`: una fila por jugador del Score con nacionalidad, lado, estadísticas de la
  temporada e `insignias` (podio 1-3 por circuito; los empates comparten puesto).
- Las estadísticas de pista (saque, resto, duración, remontadas, terceros sets, rachas) son **de la
  pareja**: la fuente no da nada por jugador. Cada jugador suma las de su pareja en cada partido.
  Atribuir de verdad a un jugador exige winners y errores no forzados (no hay fuente aún).
- Mínimos: 20 partidos con estadísticas (6 terceros sets para «Corazón de hielo").
- Se rehace a diario (`ingest_match_stats`) y los lunes (`build_silver_gold`). Web: `/jugadores/<slug>/`, `/insignias/`.
- Sin fotos (derechos de autor y de imagen): avatar propio con iniciales y bandera.

## Simulador — `/simulador/`
Cuatro jugadores cualesquiera, Score de pareja = media, probabilidad con la logística del Score
(escala 400). Sin cara a cara. Fuera los de `data/manual/no_disponibles.csv`.

## «Gánale al modelo» — `transform/build_porra.py`, `site/worker/porra.js`, `/porra/`
- Workflow `porra.yml` (cada 2 h, 05-21 UTC): busca el torneo en juego (o el que empieza en 3 días)
  en la API de Premier Padel y escribe `site/public/porra/<slug>.json` y `actual.json`.
- La probabilidad del modelo se calcula la primera vez que se ve el partido, antes de empezar, y no
  se toca más. Un partido visto ya jugado no cuenta. `cierre` = hora oficial de inicio (UTC).
- Sin cuentas: el navegador genera un uid aleatorio y la persona pone un alias público. Votos en KV
  (`ADHOC_KV`, prefijo `porra:v:<torneo>:<uid>`), también en los metadatos para que la
  clasificación salga de `list()`. Solo se aceptan votos de partidos abiertos.
- Límite del plan gratuito de KV: 1.000 escrituras al día (cada «Guardar» es una). Si crece,
  pasar a D1 o al plan de pago, y añadir Turnstile contra abusos.
- Juego sin dinero ni premios: nada de cuotas ni lenguaje de apuestas.
