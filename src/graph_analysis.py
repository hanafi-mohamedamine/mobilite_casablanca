"""Analyse de graphe et algorithmes de résilience avec NetworkX sur les données Neo4j."""

from __future__ import annotations

import json
from typing import Any

import networkx as nx

from src.config import REPORTS_DIR, ensure_directories
from src.neo4j_connection import get_neo4j_driver


def load_station_graph_from_neo4j() -> nx.Graph:
    """Extrait le graphe des stations (NEXT_TO et CONNECTED_TO) depuis Neo4j."""
    driver = get_neo4j_driver()
    graph = nx.Graph()
    try:
        with driver.session() as session:
            stations = session.run(
                """
                MATCH (s:Station)
                OPTIONAL MATCH (s)-[:BELONGS_TO]->(l:Ligne)
                RETURN s.station_id AS id, s.nom AS nom, s.quartier AS quartier,
                       s.latitude AS lat, s.longitude AS lon,
                       s.correspondance AS correspondance,
                       s.frequentation_estimee_jour AS frequentation,
                       collect(DISTINCT l.ligne_id) AS lignes
                """
            ).data()
            for st in stations:
                graph.add_node(st["id"], **st)

            edges = session.run(
                """
                MATCH (a:Station)-[r:NEXT_TO|CONNECTED_TO]->(b:Station)
                WHERE a.station_id < b.station_id
                RETURN a.station_id AS source, b.station_id AS target,
                       type(r) AS rel_type,
                       min(coalesce(r.distance_km, 0.5)) AS distance_km
                """
            ).data()
            for edge in edges:
                graph.add_edge(
                    edge["source"],
                    edge["target"],
                    rel_type=edge["rel_type"],
                    weight=edge["distance_km"],
                )
        return graph
    finally:
        driver.close()


def compute_centrality_metrics(graph: nx.Graph) -> list[dict[str, Any]]:
    """Algorithme 1 : Centralité de degré et d'intermédiarité pour identifier les stations stratégiques."""
    deg_cent = nx.degree_centrality(graph)
    bet_cent = nx.betweenness_centrality(graph, weight="weight", normalized=True)

    rows: list[dict[str, Any]] = []
    for node_id, attrs in graph.nodes(data=True):
        rows.append(
            {
                "station_id": node_id,
                "nom": attrs.get("nom", node_id),
                "quartier": attrs.get("quartier", ""),
                "lignes": attrs.get("lignes", []),
                "degre": graph.degree(node_id),
                "centralite_degre": round(deg_cent[node_id], 4),
                "centralite_intermediarite": round(bet_cent[node_id], 4),
            }
        )
    rows.sort(key=lambda r: r["centralite_intermediarite"], reverse=True)
    return rows


def analyze_connectivity_and_resilience(
    graph: nx.Graph, removed_station_ids: list[str] | None = None
) -> dict[str, Any]:
    """Algorithme 2 : Composantes connexes, plus courts chemins et simulation de perturbation."""
    baseline_components = nx.number_connected_components(graph)
    largest_cc_base = len(max(nx.connected_components(graph), key=len))
    avg_path_base = (
        round(nx.average_shortest_path_length(graph.subgraph(max(nx.connected_components(graph), key=len))), 2)
        if largest_cc_base > 1
        else 0.0
    )
    articulation_pts = [
        {
            "station_id": nid,
            "nom": graph.nodes[nid].get("nom", nid),
            "quartier": graph.nodes[nid].get("quartier", ""),
        }
        for nid in nx.articulation_points(graph)
    ]

    # Simulation de panne sur les nœuds demandés (par défaut : top 3 stations les plus centrales)
    if removed_station_ids is None:
        centrality = compute_centrality_metrics(graph)
        removed_station_ids = [r["station_id"] for r in centrality[:3]]

    perturbed = graph.copy()
    valid_removed = [sid for sid in removed_station_ids if sid in perturbed]
    perturbed.remove_nodes_from(valid_removed)

    if perturbed.number_of_nodes() > 0:
        pert_components = nx.number_connected_components(perturbed)
        largest_cc_pert = len(max(nx.connected_components(perturbed), key=len))
        avg_path_pert = (
            round(
                nx.average_shortest_path_length(
                    perturbed.subgraph(max(nx.connected_components(perturbed), key=len))
                ),
                2,
            )
            if largest_cc_pert > 1
            else 0.0
        )
    else:
        pert_components, largest_cc_pert, avg_path_pert = 0, 0, 0.0

    return {
        "algorithme_utilise": "NetworkX (données extraites de Neo4j ; GDS non installé)",
        "baseline": {
            "nb_stations": graph.number_of_nodes(),
            "nb_liaisons": graph.number_of_edges(),
            "composantes_connexes": baseline_components,
            "taille_plus_grande_composante": largest_cc_base,
            "couverture_plus_grande_composante_pct": round(
                (largest_cc_base / max(graph.number_of_nodes(), 1)) * 100, 2
            ),
            "longueur_moyenne_chemin_sauts": avg_path_base,
            "points_articulation_critiques": articulation_pts,
        },
        "simulation_perturbation": {
            "stations_supprimees": [
                {"station_id": sid, "nom": graph.nodes[sid].get("nom", sid)}
                for sid in valid_removed
            ],
            "composantes_connexes": pert_components,
            "taille_plus_grande_composante": largest_cc_pert,
            "couverture_plus_grande_composante_pct": round(
                (largest_cc_pert / max(graph.number_of_nodes(), 1)) * 100, 2
            ),
            "longueur_moyenne_chemin_sauts": avg_path_pert,
        },
    }


def run_full_graph_analysis() -> dict[str, Any]:
    """Exécute les deux algorithmes de graphe et retourne le rapport complet."""
    graph = load_station_graph_from_neo4j()
    centrality = compute_centrality_metrics(graph)
    resilience = analyze_connectivity_and_resilience(graph)
    return {
        "top_15_stations_strategiques": centrality[:15],
        "toutes_stations_centralite": centrality,
        "resilience_et_connectivite": resilience,
    }


if __name__ == "__main__":
    ensure_directories()
    report = run_full_graph_analysis()
    out_path = REPORTS_DIR / "graph_analysis_results.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Analyse de graphe terminée et sauvegardée dans {out_path}")
    print("Top 5 stations stratégiques (centralité d'intermédiarité) :")
    for st in report["top_15_stations_strategiques"][:5]:
        print(
            f"  - {st['nom']} ({st['quartier']}) | lignes={st['lignes']} | "
            f"degré={st['degre']} | intermédiarité={st['centralite_intermediarite']}"
        )
    res = report["resilience_et_connectivite"]
    print("Connectivité baseline :", res["baseline"]["composantes_connexes"], "composante(s)")
    print(
        "Points d'articulation critiques :",
        len(res["baseline"]["points_articulation_critiques"]),
    )
    print(
        "Après simulation de panne sur top 3 hubs :",
        res["simulation_perturbation"]["composantes_connexes"],
        "composante(s), couverture =",
        res["simulation_perturbation"]["couverture_plus_grande_composante_pct"],
        "%",
    )
