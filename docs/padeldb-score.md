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

## Validación (`gold/padeldb_score_validacion`)

Antes de cada partido se predice el ganador con el Score de ese momento (sin
mirar el futuro) y se compara con la semilla oficial en los mismos partidos.
Con solo 2026 (11/12/2026):

| | Score | Semilla |
|---|---|---|
| Toda la temporada, partidos con semilla | 65,1% | 72,8% |
| Últimas 8 semanas, partidos con semilla | 70,4% | 67,3% |
| Toda la temporada, todos los partidos | 70,9% | — |

El Score arranca de cero en febrero y la semilla recoge 12 meses de ranking:
pierde al principio y gana cuando ya tiene historia. Por eso el histórico.

**Regla editorial:** no se dice que el Score «predice mejor que el ranking»
salvo que lo diga la validación de esa semana.

## Histórico

`ingest_padelapi_historico` (workflow manual) baja temporadas pasadas a
`bronze/padelapi/matches_historico` y construye `silver/fact_partido_historico`.
Va aparte para no mezclar temporadas en h2h, sorpresas, dim_pareja… El Score
lo recorre antes de la temporada si existe. Una temporada ≈ 45 min (plan
gratuito, 10 peticiones/minuto); se puede relanzar sin repetir torneos.
