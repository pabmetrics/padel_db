# Fase 4 — copy_factory (doc 01 §3.4, doc 02 §6)

Construido el 21/09/2026. Genera el texto de cada candidato a partir de la
fila gold con la API de Claude, y lo deja junto al gráfico en
`queue/<fecha>/candidates.json` (doc 03 §6) para revisión humana — este
repo no publica nada por sí solo (CLAUDE.md).

## Piezas

- `content/copy_factory/copy_factory.py`: el prompt (doc 02 §6, regla dura
  de "solo cifras de `values`, sin adjetivos, sin especulación, siempre
  fuente") y `generar_texto(serie, values, fuente_txt)`, que llama a la API
  y devuelve `{"x": ..., "instagram": ...}`.
- `content/copy_factory/cola.py`: `anadir_candidato()` escribe (o actualiza,
  por `registro`) una entrada en `queue/<fecha>/candidates.json`, con el
  esquema exacto de doc 03 §6.
- `content/copy_factory/candidatos.py`: orquesta las dos piezas anteriores
  — llama a `chart_factory` para generar el gráfico, pasa sus metadatos a
  `copy_factory`, y escribe el resultado en la cola.

## Modelo y coste

`claude-haiku-4-5-20251001` — el "modelo económico" que pide doc 01 §4
("el input es una fila de datos"), no el modelo de esta propia sesión de
Claude Code.

## Comprobaciones duras, no solo un prompt bien escrito

Doc 03 §4 (instrucciones del proyecto Cowork) es explícito: "si un texto
contiene un número que no está en los datos, lo marcas y no lo apruebas".
Confiar eso solo al prompt es frágil — el modelo puede redondear, sumar
dos cifras de `values`, o simplemente equivocarse. `generar_texto()`
verifica el texto generado después de recibirlo:

- Cada número que aparece en el texto de X debe estar en `values`, en
  alguna de sus formas razonables (con separador de miles, sin él). Si no,
  `ValueError` — el candidato no se genera, no se marca y se descarta en
  silencio.
- El texto de X no puede superar el límite real de X (280 caracteres, doc
  02 §8), aunque el objetivo del prompt sea 240 (doc 02 §6) — un texto que
  se pase de 240 pero quepa en 280 es aceptable; uno que no quepa en 280,
  no.
- Nombres de jugadores: `data/manual/alias_jugadores.csv` (hoy solo tiene
  la cabecera, sin filas) sustituye cualquier alias conocido por la grafía
  canónica **antes** de mandar los datos al modelo, no después — así el
  modelo nunca ve una grafía que no sea la oficial.

Un bug real que encontraron los tests nuevos (`tests/test_copy_factory.py`,
las partes que no dependen de la API): `_formatear_numero_es()` forzaba
siempre 2 decimales (`27.8` salía como `"27,80"` en vez de `"27,8"`), lo
que habría hecho que la comprobación de cifras rechazara un texto
correcto que citara `27,8` tal cual. Corregido antes de que dependiera de
una llamada real a la API para descubrirlo.

## Probado en vivo (21/09/2026) — dos bugs reales encontrados a la primera

El usuario añadió `ANTHROPIC_API_KEY` a `.env` y se hizo la primera
llamada real. Dos fallos que el prompt por sí solo no evitaba, cazados por
las comprobaciones posteriores a la respuesta en vez de dejarlos pasar a
la cola:

- **El modelo envolvió el JSON en una valla de código** (` ```json ... ``` `)
  pese a que el prompt pide "solo un JSON, sin texto fuera" — `json.loads()`
  fallaba con la valla incluida. Corregido con `_quitar_valla_markdown()`,
  que la quita antes de parsear en vez de confiar en que el modelo nunca
  la añada.
- **El texto de Instagram inventó una cifra que no estaba en los datos**
  ("salta desde el 114 al 99") — el `posicion` real de origen no se pasa
  (solo el `delta_puestos` y la `posicion` final), así que el modelo
  "reconstruyó" de dónde venía sin que ese dato estuviera en `values`. La
  comprobación de cifras solo se aplicaba al texto de X, no al de
  Instagram — corregido para comprobar los dos. La causa de fondo (que el
  modelo tenga la tentación de inventar la posición de origen) también
  apunta a que `values` podría incluir `posicion_anterior` en el futuro
  si esa cifra resulta útil para el texto — de momento se prefiere no
  dársela a que la invente.
- **Falso positivo al arreglar lo anterior**: la fecha de `fuente_txt`
  ("2026-09-16") se marcaba como cifra inventada, porque la comprobación
  solo miraba `values`, no la propia fuente que el texto cita tal cual.
  Corregido: los números válidos son los de `values` **y** los que ya
  aparecen en `fuente_txt`.

Con las tres correcciones, una llamada real completa (gráfico + texto +
cola) para #RankingLunes produjo un candidato válido en
`queue/<fecha>/candidates.json`, con el esquema exacto de doc 03 §6.

## Las 10 series, integradas

`candidatos.py` ya genera candidatos para las 10 tablas gold actuales.
Cada `build()` de `chart_factory` devuelve un `dict` con `registro`,
`serie`, `tabla_gold`, `fecha_dato`, `values`, `fuente_txt`, `png_16x9` y
`png_4x5` en vez de solo una lista de rutas — mismo cambio aplicado a las
9 series que faltaban, siguiendo el patrón de `ranking_moves.py`. Como no
todas las series usan la misma convención de parámetro (`sexo` "M"/"F" en
unas, `categoria` "men"/"women" en otras, ninguno en las de ámbito único
como pistas/licencias/mercado/trends), `candidatos.py` separa
`GENERADORES_CON_PARAMETRO` de `GENERADORES_SIN_PARAMETRO` en vez de
forzar una única firma común.

## Endurecimiento tras la primera cola real de GitHub Actions (21/09/2026)

El primer `content_candidates` en Actions produjo dos textos que rompían las
reglas sin que ninguna comprobación saltara: "la jugadora argentina"
(nacionalidad que no estaba en `values`), "refleja su desempeño" y
"movimiento destacado" (especulación y valoración), una línea de fuente sin
el prefijo "Fuente:", y un nombre ("Juan Zamorà Perez") que nadie había
contrastado. Cambios:

- **Fuente y hashtags los añade el código**, no el modelo: el modelo solo
  escribe el cuerpo (`Fuente: {fuente_txt}` va siempre, y siempre igual).
- **`verificaciones.py`** rechaza (con `ValueError`) adjetivos valorativos,
  especulación, peticiones de interacción, gentilicios y "mundial"/"récord"
  cuando los datos no los traen, más de un emoji o uno que no esté al inicio,
  y nombres con la grafía alterada ("Galán" cuando el dato dice "Galan").
  Las listas de palabras son cortas a propósito: mejor dejar pasar un
  adjetivo raro que bloquear texto correcto. Un fallo provoca **un reintento**
  diciéndole al modelo qué regla incumplió; si falla otra vez, se descarta.
- **La comprobación de cifras ya incluye los números de una cifra**: antes
  ignoraba los de un solo dígito, así que "sube 4 puestos" con `delta=3` pasaba.
- **`nombres.py`**: cada nombre (también dentro de las parejas "A / B") se
  contrasta con `silver/map_jugador_fuente`. Si F1 y F2 escriben distinto al
  mismo jugador y `alias_jugadores.csv` no dice cuál es la buena, el candidato
  queda `publicable: false`, sin borrador y con un aviso. Hoy son 11 jugadores
  (p. ej. "Juan Zamorà Perez" en F1 frente a "Juan Zamora Perez" en F2;
  "Constanca"/"Constança" Gorito; "Strolytė"/"Strolyte"). Se resuelve una vez
  añadiendo la grafía descartada al CSV: `alias,nombre_canonico`. Un jugador
  que solo aparece en una fuente lleva aviso pero no se bloquea.
- **Campo `avisos`** (lista) en `candidates.json`, además del esquema de doc 03
  §6: motivos por los que un candidato no es publicable o hay algo que mirar.
  Es un añadido; el resto del esquema no cambia.
- **Umbral de #RankingLunes** (`UMBRAL_SUBIDA_PUBLICABLE = 10` en
  `ranking_moves.py`): si la mayor subida de la semana es menor, el candidato
  sale `publicable: false`. Es un criterio editorial, no técnico: hay que
  ajustarlo con la práctica.

## Qué falta

- **`png_16x9`/`png_4x5` como ruta de repo, no URL pública**: doc 03 §6
  describe `https://padeldb.es/cola/...`, que solo existe cuando haya web
  definitiva desplegada (Fase 4, migración a Astro). Hasta entonces, la
  cola se lee directamente del repo de GitHub.
- **Texto de Instagram sin usar todavía**: se genera (`borrador_ig`) pero
  la preview web y el propio repo no lo muestran en ningún sitio — es un
  campo a la espera de que exista el rito de revisión (doc 03 §5.1) que sí
  lo necesite.

## Sin repetir protagonista ni dato (14/11/2026)

Cada serie elegía la fila extrema de una métrica que cambia despacio, así que
salía lo mismo semana tras semana. Revisando la cola del 20/10 al 13/11: de
59 candidatos de las series con filtro, 51 repetían a uno anterior (el cara a
cara del 4/11 y el del 11/11 eran idénticos; la misma sorpresa de Milano P1
salió cinco días seguidos).

- `content/copy_factory/historial.py`: un candidato no entra en la cola si,
  en los 28 días anteriores, otro de la misma serie y circuito comparte
  algún protagonista (jugador, aunque venga en pareja, o país) o tiene los
  mismos `values`. Se descarta antes de llamar a la API y el número de
  registro se devuelve al contador (`marca.devolver_registro`), para no
  dejar huecos.
- Entre series distintas, la misma pareja tampoco encabeza dos días
  seguidos (`DIAS_OTRA_SERIE = 2`). Con 7 días la semana se quedaba casi
  vacía: Tapia/Coello y Triay/Brea encabezan casi todas las métricas y los
  títulos son superlativos, así que no se puede "elegir a otra".
- Si un candidato repite, se prueba el siguiente ángulo de su hueco
  (`candidatos.ANGULOS`; el orden rota cada semana ISO). Los ángulos
  nuevos están en `docs/campos-chart-factory.md`.
- Sin filtro: #RankingLunes, Campeones de la semana, Cierre de torneo y
  Previa en datos (repetir líder es el dato), los gráficos a medida y las
  series pedidas a mano con `--serie`.
- "El torneo en datos" (`sorpresas.py`) solo mira el torneo con partidos en
  los últimos 4 días, no toda la temporada. `gold.torneo_sorpresas` suma a
  F2 las sorpresas del cuadro principal de Premier Padel desde
  `fact_partido_stats`, que se actualiza a diario (`ingest_match_stats`
  reconstruye ahora este gold); sin eso, el torneo en curso no se veía
  hasta el lunes. Un partido que esté en las dos fuentes cuenta una vez.
- El calendario (`dim_torneo`) solo se había bajado el 16/09/2026: ahora
  `ingest_ranking` lo baja cada lunes.

Simulación del 17 al 27/11 con la cola real: de 0 a 3 candidatos por día
de martes a viernes, ninguno repetido (antes, 2-4 al día, casi todos
repetidos). Si un candidato no llega a la cola porque el texto falla las
comprobaciones, su número de registro también se devuelve.

## De Claude a Gemini (14/11/2026)

Para mantener el proyecto a coste cero, el texto lo escribe Gemini (capa
gratuita de Google AI Studio) en vez de la API de Claude (de pago por uso).
`content/copy_factory/gemini.py`: API REST con `httpx`, modelos
`gemini-flash-latest` y de respaldo `gemini-flash-lite-latest`, reintentos
si está saturado o al límite, parada en seco si falla la clave. Secreto
`GEMINI_API_KEY` en GitHub Actions; `ANTHROPIC_API_KEY` deja de usarse y
`anthropic` sale de `requirements.txt`.

- Nada cambia en las reglas: mismo prompt y mismas comprobaciones duras
  (cifras, léxico, nombres, límite de X). Si Gemini no responde, el
  candidato no va a la cola y su número de registro se devuelve.
- Primera prueba real (remontadas de Tapia/Coello): JSON válido, cifras
  correctas, pero 4 hashtags. Ahora se recortan a los 3 primeros en vez de
  gastar un reintento.
- La capa gratuita permite a Google usar lo que recibe: solo se le mandan
  datos públicos del circuito.

## Candidatos al Telegram de Pablo (15/11/2026)

`publish/telegram.py`, al final de `content_candidates` y de `adhoc_chart`:
por cada candidato nuevo de la cola del día, el gráfico 16:9 (con número,
serie, avisos y la noticia si la hay) y, aparte, solo el borrador de X para
copiarlo. No publica nada: publicar sigue siendo de una persona.

- Bot propio de PadelDB, distinto del del agente del mini PC. Secretos de
  Actions: `PADELDB_TELEGRAM_TOKEN` y `PADELDB_TELEGRAM_CHAT_ID`. Sin ellos,
  el paso no hace nada.
- Lo enviado se apunta en `queue/<fecha>/telegram.json`: no se repite.
- Por qué Telegram y no los borradores de X: X no permite crear borradores
  desde fuera (ni con API), y Typefully, que sí tiene API de borradores, se
  queda en unos 10 posts al mes en el plan gratuito.

## Variedad de la cola (10/12/2026)

Pablo veía los candidatos repetitivos en gráficos y temas y publicaba menos. En noviembre y diciembre salieron 112 candidatos, el 56 % de solo tres series, y cada serie siempre con el mismo gráfico. Cambios:

- **Filtro de interés** (`copy_factory/interes.py`): un candidato con jugadores solo entra si alguno está en el top 30 del último `gold/ranking_semana`. No se aplica a «La noticia en datos» ni a los gráficos a medida. Si no pasa, se prueba el siguiente ángulo del hueco.
- **Formatos** (`chart_factory/formatos.py`): con los mismos `values` hay dos formatos más, además del gráfico. Uno es **cifra** (cifra grande, de quién es y qué significa). El otro es **pregunta** (tarjeta con la pregunta y otra con la respuesta; el borrador es fijo, sin LLM, para no destapar la respuesta). Para cada serie, la cifra es la misma métrica por la que su gráfico elige al líder; si no, la pregunta «¿quién tiene más…?» sería falsa.
- **Límites** (`copy_factory/variedad.py`):
  - como mucho 3 candidatos al día;
  - cada serie una vez cada 7 días («El torneo en datos» y «La noticia en datos», una al día);
  - nadie protagoniza dos candidatos el mismo día;
  - formatos distintos en el mismo día, con un orden que rota;
  - el circuito que va primero se alterna cada semana.
- La noticia del día se genera antes que las series del calendario.
- El candidato lleva `formato`. En la pregunta se añaden `png_respuesta_16x9` y `png_respuesta_4x5`; en cifra y pregunta, `png_grafico_16x9` (el gráfico de la serie, por si se prefiere). Telegram envía también la respuesta y `export_web` copia todas las claves `png_*`.
- Una semana simulada (11-17/12 con los datos del 09/12) sale con 7 candidatos en vez de unos 20, todos de jugadores del top o sin jugadores.
