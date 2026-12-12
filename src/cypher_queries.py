"""Exécution des 10 requêtes Cypher sur Neo4j."""

from __future__ import annotations

import json
from typing import Any

from src.config import REPORTS_DIR, ensure_directories
from src.neo4j_connection import get_neo4j_driver

CYPHER_QUERIES: dict[str, dict[str, str]] = {
    "q1_stations_ligne_t1": {
        "titre": "Q1 — Stations desservies par la ligne T1",
        "cypher": """
        MATCH (s:Station)-[:BELONGS_TO]->(l:Ligne {ligne_id: 'T1'})
        RETURN s.station_id AS station_id, s.nom AS station, s.quartier AS quartier,
               s.frequentation_estimee_jour AS frequentation
        ORDER BY s.frequentation_estimee_jour DESC
        """,
    },
    "q2_voisins_abdelmoumen": {
        "titre": "Q2 — Stations directement connectées à Abdelmoumen",
        "cypher": """
        MATCH (s:Station {station_id: 'ST_ABDELMOUMEN'})-[r:NEXT_TO|CONNECTED_TO]->(voisin:Station)
        RETURN voisin.station_id AS station_id, voisin.nom AS voisin,
               type(r) AS relation, r.distance_km AS distance_km
        ORDER BY distance_km ASC
        """,
    },
    "q3_top_centralite_degre": {
        "titre": "Q3 — Top 15 des stations les plus centrales (degré)",
        "cypher": """
        MATCH (s:Station)-[r:NEXT_TO|CONNECTED_TO]->(:Station)
        WITH s, count(r) AS degre_sortant
        MATCH (s)-[:BELONGS_TO]->(l:Ligne)
        RETURN s.station_id AS station_id, s.nom AS station, s.quartier AS quartier,
               collect(DISTINCT l.ligne_id) AS lignes, degre_sortant
        ORDER BY degre_sortant DESC
        LIMIT 15
        """,
    },
    "q4_plus_court_chemin": {
        "titre": "Q4 — Plus court chemin Gare Casa Port -> Lissasfa",
        "cypher": """
        MATCH (start:Station {station_id: 'ST_GARE_CASA_PORT'}),
              (end:Station {station_id: 'ST_LISSASFA'}),
              p = shortestPath((start)-[:NEXT_TO|CONNECTED_TO*..40]-(end))
        RETURN [n IN nodes(p) | n.nom] AS stations_chemin,
               length(p) AS nombre_sauts
        """,
    },
    "q5_perturbations_actives": {
        "titre": "Q5 — Stations et lignes affectées par les perturbations actives",
        "cypher": """
        MATCH (p:Perturbation {statut: 'active'})-[:AFFECTS]->(cible)
        RETURN p.perturbation_id AS perturbation_id, p.titre AS titre, p.gravite AS gravite,
               labels(cible) AS type_cible, coalesce(cible.nom, cible.ligne_id) AS cible_nom
        """,
    },
    "q6_connexions_intermodales": {
        "titre": "Q6 — Connexions intermodales Tramway ↔ Busway",
        "cypher": """
        MATCH (s1:Station)-[:SERVED_BY]->(:ModeTransport {nom: 'Tramway'}),
              (s2:Station)-[:SERVED_BY]->(:ModeTransport {nom: 'Busway'})
        WHERE s1 = s2 OR (s1)-[:CONNECTED_TO]->(s2)
        RETURN DISTINCT s1.nom AS station_tramway, s2.nom AS station_busway,
               CASE WHEN s1 = s2 THEN 'Pole_Commun' ELSE 'Proximite_Pietonne' END AS type_connexion
        LIMIT 25
        """,
    },
    "q7_connectivite_globale": {
        "titre": "Q7 — Métriques globales de connectivité du réseau",
        "cypher": """
        MATCH (s:Station)
        OPTIONAL MATCH (s)-[r:NEXT_TO|CONNECTED_TO]->(:Station)
        WITH s, count(r) AS deg
        RETURN count(s) AS total_stations,
               round(avg(deg), 2) AS degre_moyen,
               max(deg) AS degre_max,
               min(deg) AS degre_min
        """,
    },
    "q8_stations_peripheriques": {
        "titre": "Q8 — Stations périphériques ou faiblement connectées (degré <= 2)",
        "cypher": """
        MATCH (s:Station)
        OPTIONAL MATCH (s)-[r:NEXT_TO|CONNECTED_TO]->(:Station)
        WITH s, count(r) AS deg
        WHERE deg <= 2
        RETURN s.station_id AS station_id, s.nom AS station, s.quartier AS quartier, deg
        ORDER BY deg ASC, s.nom ASC
        """,
    },
    "q9_alternatives_trajet": {
        "titre": "Q9 — Itinéraires alternatifs Abdelmoumen -> Gare Casa Voyageurs",
        "cypher": """
        MATCH (a:Station {station_id: 'ST_ABDELMOUMEN'}),
              (b:Station {station_id: 'ST_GARE_CASA_VOYAGEURS'}),
              p = allShortestPaths((a)-[:NEXT_TO*1..15]->(b))
        RETURN [n IN nodes(p) | n.nom] AS itineraire, length(p) AS sauts
        ORDER BY sauts ASC
        LIMIT 5
        """,
    },
    "q10_zones_vulnerables": {
        "titre": "Q10 — Pôles de correspondance vulnérables aux perturbations",
        "cypher": """
        MATCH (p:Perturbation)-[:AFFECTS]->(s:Station {correspondance: true})
        RETURN s.station_id AS station_id, s.nom AS station, s.quartier AS quartier,
               count(p) AS nb_perturbations, collect(DISTINCT p.gravite) AS gravites
        ORDER BY nb_perturbations DESC
        """,
    },
}


def run_all_cypher_queries() -> dict[str, dict[str, Any]]:
    """Exécute les 10 requêtes Cypher sur Neo4j et retourne leurs résultats."""
    driver = get_neo4j_driver()
    try:
        results: dict[str, dict[str, Any]] = {}
        with driver.session() as session:
            for key, spec in CYPHER_QUERIES.items():
                rows = session.run(spec["cypher"]).data()
                results[key] = {
                    "titre": spec["titre"],
                    "cypher": spec["cypher"].strip(),
                    "data": rows,
                }
        return results
    finally:
        driver.close()


if __name__ == "__main__":
    ensure_directories()
    res = run_all_cypher_queries()
    out_path = REPORTS_DIR / "cypher_queries_results.json"
    out_path.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(res)} requêtes Cypher exécutées et sauvegardées dans {out_path}")
    for key, val in res.items():
        print(f"  - {key}: {len(val['data'])} lignes retournées")
