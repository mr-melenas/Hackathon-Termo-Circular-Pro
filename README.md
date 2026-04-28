# AquaWatt

Calculadora y landing page para estimar la energía recuperable del calor residual de aguas grises (Wastewater Heat Recovery, WWHR), con escalado a vivienda, comunidad de vecinos y ciudad. Datos reales para España.

## Qué incluye

- **Backend Flask + SQLite** con endpoints REST y persistencia de comunidades.
- **Landing page** con calculadora interactiva, leaderboard y registro de comunidades.
- **`data/coefficients.json`** centraliza todas las constantes (precios, factores, eficiencias) para poder afinarlas sin tocar código.

## Arrancar

### Linux / macOS
```bash
chmod +x start.sh
./start.sh
```

### Windows
```bat
start.bat
```

Se abrirá en `http://localhost:5000`.

## Estructura

```
Hackathon/
├── backend/
│   ├── app.py             # Flask + SQLite + lógica de cálculo
│   └── requirements.txt
├── data/
│   └── coefficients.json  # constantes físicas, precio, CO2, eficiencias
├── frontend/
│   └── index.html         # SPA single-file (CSS+JS embebido)
├── start.sh / start.bat
└── README.md
```

## Modelo de cálculo

Energía térmica del agua caliente sanitaria:
```
Q = m · c · ΔT
```
- `m` = consumo ACS en kg (densidad agua ≈ 1 kg/L)
- `c` = calor específico = 4,186 kJ/kg·K
- `ΔT` = T_uso (38 °C) − T_red (12 °C) = 26 K

La energía **recuperada** es `Q · η`, donde η = eficiencia del intercambiador WWHR (30 % – 65 %).

Conversiones:
- **Económica**: kWh × precio (PVPC eléctrico 0,1308 €/kWh o gas 0,095 €/kWh)
- **CO₂**: kWh × factor de emisión (mix eléctrico ES 0,166 kg/kWh)

## Datos y fuentes

| Constante | Valor | Fuente |
|---|---|---|
| Consumo ACS | 28 L/persona·día a 40 °C | IDAE — Guía técnica ACS |
| Eficiencia WWHR | 30–65 % (def. 50 %) | REHVA Journal · Recoup WWHRS · MDPI Energies 2025 |
| PVPC eléctrico | 0,1308 €/kWh | Red Eléctrica de España (ESIOS), abr 2026 |
| Factor CO₂ mix | 0,166 kg/kWh | CNMC / REE — promedio anual mix eléctrico ES |
| Tamaño hogar | 2,5 personas | INE — Encuesta continua hogares |
| Vida útil sistema | 25 años | Recoup WWHRS technical sheet |
| Coste instalación | 850 €/vivienda | Estimación media instaladores ES |

## API

| Método | Endpoint | Descripción |
|---|---|---|
| `GET`  | `/api/coefficients` | Devuelve todas las constantes en JSON |
| `POST` | `/api/calculate`    | Calcula impacto. Body: `{scope, persons|dwellings|population, efficiency, energy_source}` |
| `GET`  | `/api/communities`  | Lista comunidades registradas |
| `POST` | `/api/communities`  | Registra una comunidad. Body: `{name, city, dwellings, persons_per_dwelling, efficiency}` |
| `GET`  | `/api/leaderboard`  | Top 10 comunidades + totales agregados |
| `GET`  | `/api/health`       | Healthcheck |

### Ejemplo

```bash
curl -X POST http://localhost:5000/api/calculate \
  -H "Content-Type: application/json" \
  -d '{"scope":"community","dwellings":50,"persons_per_dwelling":2.5,"efficiency":0.5}'
```

Respuesta:
```json
{
  "kwh_per_year": 19288.4,
  "eur_per_year": 2522.92,
  "co2_kg_per_year": 3201.9,
  "equivalents": {
    "trees_planted": 145.5,
    "car_km_avoided": 27135,
    "homes_year_powered": 7.7
  },
  "payback_years": 16.8,
  "lifetime_savings_eur": 63073.0
}
```

## Personalización

Para ajustar precio o eficiencia: editar `data/coefficients.json` y reiniciar el backend.
La tabla `communities` se siembra con 5 comunidades de ejemplo en el primer arranque.
