# Fantasy PadelDB

Juego gratis, sin apuestas ni dinero real. Página: `/fantasy/`.

## Reglas

- Saldo inicial 40 M, uno solo para los dos circuitos. Puede bajar hasta −10 M.
- Mercado del día: 8 jugadores por circuito (2 caros, 3 medios, 3 baratos), solo jugadores activos y disponibles. Se ficha solo del mercado del día.
- Plantilla de hasta 6 por circuito; la propiedad no es exclusiva (varios equipos pueden tener al mismo jugador).
- Vender cuando quieras, al precio del día y sin comisión.
- Alineación por torneo: 4 titulares por circuito y un capitán (×1,5).
- Solo puntúas en un torneo si al cierre (hora oficial del primer partido) tu saldo es ≥ 0.
- Puntos por partido ganado: 1/32 = 1, 1/16 = 2, octavos = 4, cuartos = 6, semis = 9, final = 13. Perder el primer partido = 0; los byes no cuentan.
- Multiplicador por categoría: Major y Finals ×1,5; P1 ×1,25; P2 ×1.
- Extras: sorpresa (ganar con probabilidad del modelo p < 0,5) = 10 × (0,5 − p); remontada (ganar tras perder el primer set) = 3.
- El equipo «Modelo PadelDB» elige el mejor equipo de 40 M por puntos esperados (Monte Carlo del cuadro), sin las restricciones del mercado. Sale en la clasificación como referencia.

## Precios

Proporcionales a los puntos esperados según el PadelDB Score:
1700 → 2 M, 1800 → 4, 1900 → 6,5, 2000 → 12,5, 2100 → 20 (interpolado, mín. 2 y máx. 22). Así todos los tramos dan ≈ 2,1 pts/M y no hay una franja «chollo» fija.

## Piezas

- `transform/build_fantasy.py` → `site/public/fantasy/{precios,mercado,jornadas}.json`. Lee `site/public/porra/*.json` (torneos desde 2027). Lo ejecuta `.github/workflows/porra.yml`.
- `site/worker/fantasy.js` → API `/api/fantasy/*` (registro, entrar, yo, comprar, vender, alinear, clasificacion). Auth con cabecera `x-codigo` (código XXXX-XXXX-XXXX; en D1 solo se guarda su hash).
- D1 `FANTASY_DB` (esquema en `site/migrations/0001_fantasy.sql`). Sin el binding, la API responde 503 y la página muestra el aviso de «abre antes del primer torneo».
- Tests: `site/tests/fantasy.test.mjs`.

## Activarlo

1. `npx wrangler d1 create padeldb-fantasy` y añadir a `site/wrangler.jsonc`:
   `"d1_databases": [{ "binding": "FANTASY_DB", "database_name": "padeldb-fantasy", "database_id": "<id>", "migrations_dir": "migrations" }]`
2. `npx wrangler d1 migrations apply FANTASY_DB --remote`
3. Push a main (despliega Workers Builds).
