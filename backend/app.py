"""
AquaWatt - Backend Flask + SQLite
Calculadora de recuperación de calor de aguas grises (WWHR)

Datos basados en:
  - IDAE (consumo ACS España)
  - REHVA / Recoup WWHRS (eficiencia 30-65%)
  - REE / CNMC (PVPC y mix eléctrico)
  - INE (tamaño hogar medio)
"""

import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

# ----------------------------------------------------------------------------
# Configuración
# ----------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
FRONTEND_DIR = BASE_DIR / "frontend"
DB_PATH = Path(os.environ.get("AQUAWATT_DB", str(BASE_DIR / "backend" / "aquawatt.db")))
COEFFS_PATH = DATA_DIR / "coefficients.json"

app = Flask(__name__, static_folder=str(FRONTEND_DIR), static_url_path="")
CORS(app)


def load_coefficients():
    with open(COEFFS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


COEFFS = load_coefficients()


# ----------------------------------------------------------------------------
# Base de datos
# ----------------------------------------------------------------------------
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS communities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            city TEXT,
            dwellings INTEGER NOT NULL,
            persons_per_dwelling REAL NOT NULL DEFAULT 2.5,
            efficiency REAL NOT NULL DEFAULT 0.50,
            kwh_per_year REAL NOT NULL,
            eur_per_year REAL NOT NULL,
            co2_kg_per_year REAL NOT NULL,
            created_at TEXT NOT NULL,
            contact_email TEXT
        );

        CREATE TABLE IF NOT EXISTS simulations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scope TEXT NOT NULL,           -- 'household' | 'community' | 'city'
            input_json TEXT NOT NULL,
            result_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )
    conn.commit()

    # Sembrar comunidades de ejemplo si está vacío
    cur.execute("SELECT COUNT(*) AS c FROM communities")
    if cur.fetchone()["c"] == 0:
        seed = [
            ("Residencial El Carmen",  "Valencia",  64, 2.6, 0.55),
            ("Cooperativa La Borda",   "Barcelona", 28, 2.8, 0.60),
            ("Vecinos Lavapiés 17",    "Madrid",    42, 2.3, 0.50),
            ("Ecobarrio Trinitat",     "Valencia",  120, 2.4, 0.55),
            ("Comunidad Goya 88",      "Zaragoza",  36, 2.5, 0.45),
        ]
        for name, city, dw, ppd, eff in seed:
            r = compute(dwellings=dw, persons_per_dwelling=ppd, efficiency=eff)
            cur.execute(
                """INSERT INTO communities
                   (name, city, dwellings, persons_per_dwelling, efficiency,
                    kwh_per_year, eur_per_year, co2_kg_per_year, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (name, city, dw, ppd, eff,
                 r["kwh_per_year"], r["eur_per_year"], r["co2_kg_per_year"],
                 datetime.utcnow().isoformat()),
            )
        conn.commit()
    conn.close()


# ----------------------------------------------------------------------------
# Núcleo de cálculo
# ----------------------------------------------------------------------------
def compute(dwellings: float = 1.0,
            persons_per_dwelling: float = None,
            efficiency: float = None,
            energy_source: str = "electric"):
    """
    Calcula energía recuperada anual y sus equivalentes.

    Fórmula (energía térmica del agua caliente):
        Q = m · c · ΔT
        m  = consumo ACS (kg)         (densidad agua ≈ 1 kg/L)
        c  = calor específico         = 4.186 kJ/kg·K
        ΔT = T_uso − T_red             (K)
        kWh = Q (kJ) / 3600

    La energía RECUPERADA es Q · η, donde η es la eficiencia del WWHR.
    """
    p = COEFFS["physics"]
    c = COEFFS["consumption"]
    w = COEFFS["wwhr"]
    e = COEFFS["economics"]
    env = COEFFS["environment"]
    s = COEFFS["scaling"]

    if persons_per_dwelling is None:
        persons_per_dwelling = s["household_avg_persons"]
    if efficiency is None:
        efficiency = w["efficiency_default"]

    persons = dwellings * persons_per_dwelling

    # Energía térmica diaria por persona (kWh/día)
    liters_day = c["acs_liters_per_person_per_day"]
    kj_per_person_day = liters_day * p["water_density_kg_per_l"] \
                        * p["water_specific_heat_kj_per_kg_k"] * p["delta_t_k"]
    kwh_per_person_day = kj_per_person_day / 3600.0

    # Energía recuperada
    kwh_recovered_year = kwh_per_person_day * 365 * persons * efficiency

    # Económico
    price = e["pvpc_eur_per_kwh"] if energy_source == "electric" \
            else e["gas_eur_per_kwh"]
    eur_year = kwh_recovered_year * price

    # CO2
    co2_factor = env["co2_kg_per_kwh_electric"] if energy_source == "electric" \
                 else env["co2_kg_per_kwh_gas"]
    co2_kg_year = kwh_recovered_year * co2_factor

    # Equivalencias visuales
    trees = co2_kg_year / env["trees_co2_absorption_kg_per_year"]
    car_km = co2_kg_year / env["car_km_co2_kg_per_km"]
    homes_year_powered = kwh_recovered_year / 2500.0  # consumo eléctrico medio España
    payback_years = (
        w["install_cost_eur_per_dwelling"] * dwellings / eur_year
        if eur_year > 0 else None
    )

    return {
        "inputs": {
            "dwellings": dwellings,
            "persons_per_dwelling": persons_per_dwelling,
            "persons_total": persons,
            "efficiency": efficiency,
            "energy_source": energy_source,
        },
        "kwh_per_year": round(kwh_recovered_year, 1),
        "kwh_per_day": round(kwh_recovered_year / 365, 2),
        "eur_per_year": round(eur_year, 2),
        "eur_per_month": round(eur_year / 12, 2),
        "co2_kg_per_year": round(co2_kg_year, 1),
        "co2_tons_per_year": round(co2_kg_year / 1000, 3),
        "equivalents": {
            "trees_planted": round(trees, 1),
            "car_km_avoided": round(car_km, 0),
            "homes_year_powered": round(homes_year_powered, 1),
        },
        "payback_years": round(payback_years, 1) if payback_years else None,
        "lifetime_savings_eur": round(eur_year * w["system_lifetime_years"], 2),
    }


# ----------------------------------------------------------------------------
# Endpoints
# ----------------------------------------------------------------------------
@app.route("/")
def index():
    return send_from_directory(str(FRONTEND_DIR), "index.html")


@app.route("/api/coefficients")
def api_coefficients():
    return jsonify(COEFFS)


@app.route("/api/calculate", methods=["POST"])
def api_calculate():
    data = request.get_json(force=True) or {}
    scope = data.get("scope", "household")

    if scope == "household":
        dwellings = 1
        ppd = float(data.get("persons", COEFFS["scaling"]["household_avg_persons"]))
    elif scope == "community":
        dwellings = int(data.get("dwellings", COEFFS["scaling"]["community_avg_dwellings"]))
        ppd = float(data.get("persons_per_dwelling", COEFFS["scaling"]["household_avg_persons"]))
    elif scope == "city":
        population = int(data.get("population", COEFFS["scaling"]["city_medium_population"]))
        ppd = float(data.get("persons_per_dwelling", COEFFS["scaling"]["household_avg_persons"]))
        dwellings = population / ppd
    else:
        return jsonify({"error": "scope inválido"}), 400

    efficiency = float(data.get("efficiency", COEFFS["wwhr"]["efficiency_default"]))
    energy_source = data.get("energy_source", "electric")

    result = compute(dwellings=dwellings,
                     persons_per_dwelling=ppd,
                     efficiency=efficiency,
                     energy_source=energy_source)
    result["scope"] = scope

    # Persistir simulación
    conn = get_db()
    conn.execute(
        """INSERT INTO simulations (scope, input_json, result_json, created_at)
           VALUES (?, ?, ?, ?)""",
        (scope, json.dumps(data), json.dumps(result),
         datetime.utcnow().isoformat()),
    )
    conn.commit()
    conn.close()

    return jsonify(result)


@app.route("/api/communities", methods=["GET"])
def api_list_communities():
    conn = get_db()
    rows = conn.execute(
        """SELECT id, name, city, dwellings, persons_per_dwelling, efficiency,
                  kwh_per_year, eur_per_year, co2_kg_per_year, created_at
           FROM communities
           ORDER BY kwh_per_year DESC"""
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/communities", methods=["POST"])
def api_create_community():
    data = request.get_json(force=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Falta el nombre de la comunidad"}), 400

    dwellings = int(data.get("dwellings", 1))
    ppd = float(data.get("persons_per_dwelling",
                         COEFFS["scaling"]["household_avg_persons"]))
    efficiency = float(data.get("efficiency", COEFFS["wwhr"]["efficiency_default"]))
    city = (data.get("city") or "").strip() or None
    contact = (data.get("contact_email") or "").strip() or None

    r = compute(dwellings=dwellings,
                persons_per_dwelling=ppd,
                efficiency=efficiency)

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO communities
           (name, city, dwellings, persons_per_dwelling, efficiency,
            kwh_per_year, eur_per_year, co2_kg_per_year, created_at, contact_email)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (name, city, dwellings, ppd, efficiency,
         r["kwh_per_year"], r["eur_per_year"], r["co2_kg_per_year"],
         datetime.utcnow().isoformat(), contact),
    )
    new_id = cur.lastrowid
    conn.commit()
    conn.close()

    return jsonify({"id": new_id, **r}), 201


@app.route("/api/leaderboard")
def api_leaderboard():
    conn = get_db()
    rows = conn.execute(
        """SELECT name, city, dwellings, kwh_per_year, eur_per_year, co2_kg_per_year
           FROM communities
           ORDER BY kwh_per_year DESC
           LIMIT 10"""
    ).fetchall()

    totals = conn.execute(
        """SELECT COUNT(*) AS n,
                  COALESCE(SUM(dwellings), 0) AS dwellings,
                  COALESCE(SUM(kwh_per_year), 0) AS kwh,
                  COALESCE(SUM(eur_per_year), 0) AS eur,
                  COALESCE(SUM(co2_kg_per_year), 0) AS co2
           FROM communities"""
    ).fetchone()
    conn.close()

    return jsonify({
        "top": [dict(r) for r in rows],
        "totals": dict(totals),
    })


@app.route("/api/health")
def api_health():
    return jsonify({"status": "ok", "version": COEFFS["version"]})


# ----------------------------------------------------------------------------
# Entry point
# ----------------------------------------------------------------------------
# Initialize DB at import time so it also runs under gunicorn (production).
init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
