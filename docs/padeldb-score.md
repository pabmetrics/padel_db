# PadelDB Score y Momentum

11/12/2026. Sustituyen a «Forma reciente» (% de victorias en 8 semanas), que
premiaba a quien juega más torneos, no distinguía contra quién se gana y
castigaba a los buenos que se saltan rondas.

Código: `transform/build_gold_padeldb_score.py` (gold) y
`content/chart_factory/momentum.py` (gráfico). Tests: `tests/test_padeldb_score.py`.

## Qué mide

- **PadelDB Score (nivel):** rating tipo Elo por jugador. Todos empiezan en
  1500; cada partido suma o resta según lo esperado frente al rival (fuerza
  de la pareja = media de sus dos jugadores). El resultado es mitad victoria
  o derrota, mitad margen: % de puntos ganados si hay estadística de Premier
  Padel y, si no, % de juegos. Pesa más un torneo grande (P1/Major 1,0; P2
  0,9; FIP Platinum 0,7; Gold 0,5; Silver 0,35) y los jugadores con menos de
  20 partidos se mueven más deprisa (factor provisional, como en la FIDE).
- **Momentum (tendencia):** puntos de Score ganados o perdidos en los
  últimos 10 partidos: rendimiento por encima o por debajo de lo esperado
  contra esos rivales, con el mismo número de partidos para todos. Por
  jugador (`gold/padeldb_score`) y por pareja con sus últimos partidos juntos
  (`gold/padeldb_score_parejas`, lo que usa el gráfico). Va con su contexto:
  victorias, % de juegos y % de puntos de esos partidos.

Lectura importante: una pareja que gana todo lo que se espera que gane
(Tapia/Coello) tiene un Momentum pequeño aunque gane 10 de 10. El Momentum
no es «quién gana más», sino «quién rinde por encima de su nivel».

## Predicción: Score + F2F (`gold/padeldb_prediccion`)

Tercera pata (Pablo, 11/12/2026). El Score ya recoge cada resultado, pero no
el «efecto cruce»: parejas a las que un rival concreto se les da mejor o peor
de lo que dicen sus niveles (estilos). La predicción toma la probabilidad del
Score y la corrige con el residuo de los cruces anteriores (resultado menos lo
que esperaba el Score), jugador contra jugador para que valga aunque cambien
de pareja, con más peso a lo reciente (vida media de 60 días) y encogido
cuando hay pocos cruces.

Parámetros ajustados con la primera mitad de 2026 y probados en la segunda sin
verla: Brier 0,1906 frente a 0,1963 del Score solo; en los cruces repetidos,
73,2% de acierto frente a 71,6% (Brier 0,1818 frente a 0,1923). En la
validación de toda la temporada: 71,6% frente a 70,9%.

La tabla trae la primera ronda del próximo cuadro (si lo hay) y «si se
cruzaran hoy» entre las 8 mejores parejas actuales de cada circuito, con la
probabilidad final, la del Score solo y el ajuste del F2F.

### Calibración y parejas nuevas

- El Elo salía prudente de más (decía 60% y pasaba bastante más). Se multiplica
  la confianza por 1,6 en escala logit: en la 2.ª mitad de 2026 el Brier bajó
  de 0,1906 a 0,1796 con el mismo acierto.
- Parejas nuevas (Pablo): en sus 5 primeros partidos juntas rinden 3-4 puntos
  de probabilidad por debajo de lo esperado, y las asentadas algo por encima.
  Pero penalizarlo no mejoró la predicción fuera de muestra, así que de momento
  solo se marca (`pareja_nueva`, menos de 6 partidos juntos). Revisado con el
  histórico 2025 (11/12/2026): rinden ~1,5 puntos por debajo (dentro del ruido)
  y la penalización mejora el Brier fuera de muestra en 0,0002. Sigue solo marcado.
- El Score es individual: la pareja vale la media de sus dos jugadores y una
  pareja nueva arranca con esa media. Dentro de una pareja estable los dos
  suben y bajan lo mismo; las diferencias entre ellos salen de sus otras parejas.

### Torneo en curso

padelapi tarda varios días en traer los partidos; Premier Padel los da al día
siguiente (`ingest_match_stats`, 6:30 cada día). El build añade los partidos de
Premier Padel **posteriores al último día de padelapi** (mismos cuatro jugadores
±1 día para no duplicar) y descarta las retiradas a medias (el ganador tiene que
cerrar dos sets). El Score se recalcula a diario en `ingest_match_stats` y el
lunes en `build_silver_gold`. Los partidos anteriores que padelapi no trae
(sobre todo qualys) quedan fuera hasta validarlos.

## Validación (`gold/padeldb_score_validacion`)

Antes de cada partido se predice el ganador con el Score de ese momento (sin
mirar el futuro) y se compara con la semilla oficial en los mismos partidos.
Temporada 2026 validada (11/12/2026):

| | Score solo 2026 (K=48) | Score con 2025 (K=64) | Semilla |
|---|---|---|---|
| Toda la temporada, partidos con semilla | 65,1% | 71,0% | 72,7% |
| Últimas 8 semanas, partidos con semilla | 70,4% | 73,0% | 67,5% |
| Toda la temporada, todos los partidos | 70,9% | 74,8% | — |
| Predicción (Score + F2F), todos | 71,6% | 75,3% (Brier 0,169) | — |

Sin historia el Score arrancaba de cero en febrero. Con 2025 de Premier Padel
recorta casi toda la distancia: sigue ~2 puntos por debajo de la semilla en la
temporada (gana en abril y noviembre, pierde por 3-8 de mayo a octubre) y gana
en las últimas 8 semanas. Con más historia K=64 resultó mejor que 48 (probado
32-128; por encima de 64 la mejora es ruido).

**Contra el ranking del momento (14/12/2026).** La semilla solo existe cuando
las dos parejas son cabezas de serie. Las stats de Premier Padel traen el
`doubles_rank` de cada jugador en ese partido (cambia de un torneo a otro), así
que `fact_partido_stats` guarda `ranking_pareja` (media de los dos) y
`con_ranking_del_momento` lo cruza con los partidos de padelapi (mismas parejas,
±1 día). Favorita = la pareja con mejor ranking medio; con empate, no cuenta.
Gold: `partidos_con_ranking`, `acierto_score_con_ranking_pct`, `acierto_ranking_pct`.

| 14/12/2026 | Partidos | Predicción (Score + F2F) | Score solo | Ranking del momento |
|---|---|---|---|---|
| Temporada 2026 | 977 | 77,7% | 77,5% | 77,9% |
| Últimas 8 semanas | 189 | 75,7% | 72,0% | 75,7% |

(`prediccion_con_f2f.con_ranking` y `con_ranking_ultimas_8_semanas` en gold.)
Con más partidos que la semilla, la predicción empata con el ranking y el Score
solo va algo por detrás: no hay base para decir que aciertan más que el ranking. Lo que aporta el Score es la probabilidad
(cuánto de favorita), los partidos sin ranking (FIP, qualys) y el Momentum.

**Regla editorial:** no se dice que el Score «predice mejor que el ranking»
salvo que lo diga la validación de esa semana.

## Histórico

`ingest_padelapi_historico` (workflow manual, entradas `desde`/`hasta`) baja
temporadas pasadas. Va aparte para no mezclar temporadas en h2h, sorpresas,
dim_pareja… El Score lo recorre antes de la temporada.

- **padelapi** → `bronze/padelapi/matches_historico` → `silver/fact_partido_historico`.
  En el plan gratuito los partidos antiguos llegan con ganador y marcador
  ocultos (`hidden_free_plan`): no sirven para el Score y se descartan solos.
- **Premier Padel (API pública)** → `ingest.premierpadel.match_stats --anio N`
  → `bronze/premierpadel/match_stats_historico/anio=N/` →
  `build_fact_partido_stats.py --historico` → `silver/fact_partido_stats_historico`.
  Es lo que da resultado y puntos de temporadas pasadas (2025: 24 torneos,
  2.221 partidos, ~1 h a 1 petición/s). Solo circuito Premier Padel: sin FIP.

## Probado y descartado: condiciones de pista (11/12/2026)

Idea de Pablo: que la predicción tenga en cuenta si un jugador rinde mejor en
exterior o en cubierta y en altitud. Sedes de Premier Padel 2025-2026
clasificadas a mano (cubierta / exterior, con techo abierto como exterior;
altitud ≥ 500 m: Pretoria, Santiago, Valladolid, Madrid, Riad). Resultado:

- Ajustado en la 1.ª mitad de 2026 y probado en la 2.ª: Brier 0,1661 → 0,1662 (nada).
- Las diferencias por jugador no se repiten de un año a otro: correlación
  2025 vs 2026 de r = 0,01 (cubierta/exterior, 78 jugadores) y 0,01 (altitud).
- Tampoco hay más sorpresas en exterior o en altura: el favorito gana lo esperado.

Con estos datos, «este jugador es de pista rápida» no se distingue del ruido.
Prototipo y tabla de sedes: `datos-locales/score/prototipo_condiciones.py`, `sedes.py`
(fuera del repo).

Temperatura (también 11/12/2026): hora de inicio de Premier Padel + histórico
horario de Open-Meteo en las 18 ediciones al aire libre (1.143 partidos, de 3 a
41 ºC). Ni más sorpresas con calor, ni jugadores «de calor» que lo repitan de un
año a otro (r = -0,12, 47 jugadores), ni mejora de la predicción (Brier igual).
Limitación: la hora es la de la sesión, no la real de cada partido.
Prototipo: `datos-locales/score/prototipo_temperatura.py`.
