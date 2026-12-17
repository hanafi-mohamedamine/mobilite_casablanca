"""Synchronisation idempotente des données MongoDB vers Neo4j."""

from __future__ import annotations

from typing import Any

from src.generate_data import haversine_km
from src.mongo_connection import get_mongo_client
from src.neo4j_connection import get_graph_counts, get_neo4j_driver


def create_neo4j_constraints_and_indexes(session: Any) -> None:
    """Crée les contraintes d'unicité et les index dans Neo4j."""
    statements = [
        "CREATE CONSTRAINT station_id_unique IF NOT EXISTS FOR (s:Station) REQUIRE s.station_id IS UNIQUE",
        "CREATE CONSTRAINT ligne_id_unique IF NOT EXISTS FOR (l:Ligne) REQUIRE l.ligne_id IS UNIQUE",
        "CREATE CONSTRAINT mode_nom_unique IF NOT EXISTS FOR (m:ModeTransport) REQUIRE m.nom IS UNIQUE",
        "CREATE CONSTRAINT trajet_id_unique IF NOT EXISTS FOR (t:Trajet) REQUIRE t.trajet_id IS UNIQUE",
        "CREATE CONSTRAINT perturbation_id_unique IF NOT EXISTS FOR (p:Perturbation) REQUIRE p.perturbation_id IS UNIQUE",
        "CREATE INDEX station_nom_idx IF NOT EXISTS FOR (s:Station) ON (s.nom)",
        "CREATE INDEX station_quartier_idx IF NOT EXISTS FOR (s:Station) ON (s.quartier)",
        "CREATE INDEX perturbation_statut_idx IF NOT EXISTS FOR (p:Perturbation) ON (p.statut)",
        "CREATE INDEX trajet_ligne_idx IF NOT EXISTS FOR (t:Trajet) ON (t.ligne_id)",
    ]
    for stmt in statements:
        session.run(stmt)


def sync_all() -> dict[str, Any]:
    """Lit les 4 collections MongoDB et synchronise le graphe Neo4j via MERGE."""
    mongo_client = get_mongo_client()
    neo4j_driver = get_neo4j_driver()

    try:
        db = mongo_client["mobilite_casablanca"]
        lignes = list(db.lignes.find({}, {"_id": 0}))
        stations = list(db.stations.find({}, {"_id": 0}))
        trajets = list(db.trajets.find({}, {"_id": 0}))
        perturbations = list(db.perturbations.find({}, {"_id": 0}))

        stations_by_id = {s["station_id"]: s for s in stations}

        with neo4j_driver.session() as session:
            create_neo4j_constraints_and_indexes(session)

            # 1. Modes de transport
            modes = sorted({l["mode"] for l in lignes})
            session.run(
                """
                UNWIND $modes AS mode_nom
                MERGE (m:ModeTransport {nom: mode_nom})
                SET m.ville = 'Casablanca'
                """,
                modes=modes,
            )

            # 2. Lignes + relation SERVED_BY ModeTransport
            session.run(
                """
                UNWIND $lignes AS l
                MERGE (line:Ligne {ligne_id: l.ligne_id})
                SET line.nom = l.nom,
                    line.mode = l.mode,
                    line.operateur = l.operateur,
                    line.couleur = l.couleur,
                    line.longueur_km = l.longueur_km,
                    line.nombre_stations = l.nombre_stations,
                    line.frequence_pointe_min = l.frequence_pointe_min,
                    line.frequence_creuse_min = l.frequence_creuse_min,
                    line.capacite_vehicule = l.capacite_vehicule,
                    line.source_donnee = l.source_donnee
                WITH line, l
                MATCH (m:ModeTransport {nom: l.mode})
                MERGE (line)-[:SERVED_BY]->(m)
                """,
                lignes=lignes,
            )

            # 3. Stations + BELONGS_TO Ligne + SERVED_BY ModeTransport
            session.run(
                """
                UNWIND $stations AS s
                MERGE (st:Station {station_id: s.station_id})
                SET st.nom = s.nom,
                    st.quartier = s.quartier,
                    st.ville = s.ville,
                    st.latitude = s.latitude,
                    st.longitude = s.longitude,
                    st.correspondance = s.correspondance,
                    st.accessibilite_pmr = s.accessibilite_pmr,
                    st.frequentation_estimee_jour = s.frequentation_estimee_jour,
                    st.source_donnee = s.source_donnee
                WITH st, s
                UNWIND s.lignes AS lid
                MATCH (l:Ligne {ligne_id: lid})
                MERGE (st)-[:BELONGS_TO]->(l)
                WITH st, s
                UNWIND s.modes AS m_nom
                MATCH (m:ModeTransport {nom: m_nom})
                MERGE (st)-[:SERVED_BY]->(m)
                """,
                stations=stations,
            )

            # 4. Relations NEXT_TO le long de chaque ligne (bidirectionnel)
            next_edges: list[dict[str, Any]] = []
            for l in lignes:
                ordered = l.get("stations_ordre", [])
                for s1, s2 in zip(ordered[:-1], ordered[1:]):
                    p1, p2 = stations_by_id[s1], stations_by_id[s2]
                    dist = haversine_km(
                        p1["latitude"], p1["longitude"], p2["latitude"], p2["longitude"]
                    )
                    temps = max(1, round((dist / 20.0) * 60 + 0.5, 1))
                    next_edges.append(
                        {"from_id": s1, "to_id": s2, "ligne_id": l["ligne_id"], "distance_km": dist, "temps_min": temps}
                    )
                    next_edges.append(
                        {"from_id": s2, "to_id": s1, "ligne_id": l["ligne_id"], "distance_km": dist, "temps_min": temps}
                    )

            session.run(
                """
                UNWIND $edges AS e
                MATCH (a:Station {station_id: e.from_id})
                MATCH (b:Station {station_id: e.to_id})
                MERGE (a)-[r:NEXT_TO {ligne_id: e.ligne_id}]->(b)
                SET r.distance_km = e.distance_km,
                    r.temps_min = e.temps_min
                """,
                edges=next_edges,
            )

            # 5. Relations CONNECTED_TO (correspondances intermodales / proximité <= 1.2 km)
            connected_edges: list[dict[str, Any]] = []
            for i, s1 in enumerate(stations):
                for s2 in stations[i + 1 :]:
                    dist = haversine_km(
                        s1["latitude"], s1["longitude"], s2["latitude"], s2["longitude"]
                    )
                    if dist <= 1.2:
                        shared_lines = set(s1["lignes"]) & set(s2["lignes"])
                        conn_type = "correspondance_proximite" if not shared_lines else "proximite_ligne"
                        connected_edges.append(
                            {"from_id": s1["station_id"], "to_id": s2["station_id"], "distance_km": dist, "type": conn_type}
                        )
                        connected_edges.append(
                            {"from_id": s2["station_id"], "to_id": s1["station_id"], "distance_km": dist, "type": conn_type}
                        )

            session.run(
                """
                UNWIND $edges AS e
                MATCH (a:Station {station_id: e.from_id})
                MATCH (b:Station {station_id: e.to_id})
                MERGE (a)-[r:CONNECTED_TO]->(b)
                SET r.distance_km = e.distance_km,
                    r.type = e.type
                """,
                edges=connected_edges,
            )

            # 5b. Correspondance officielle BW1 <-> T3 à Al Qods / Boulevard Al Qods
            session.run(
                """
                MATCH (a:Station {station_id: 'ST_AL_QODS'})
                MATCH (b:Station {station_id: 'ST_BOULEVARD_AL_QODS'})
                MATCH (t3:Ligne {ligne_id: 'T3'})
                MATCH (bw1:Ligne {ligne_id: 'BW1'})
                MATCH (mt:ModeTransport {nom: 'Tramway'})
                MATCH (mb:ModeTransport {nom: 'Busway'})
                SET a.correspondance = true, b.correspondance = true
                MERGE (a)-[:BELONGS_TO]->(t3)
                MERGE (a)-[:SERVED_BY]->(mt)
                MERGE (b)-[:BELONGS_TO]->(bw1)
                MERGE (b)-[:SERVED_BY]->(mb)
                MERGE (a)-[r1:CONNECTED_TO]->(b)
                SET r1.distance_km = 0.05, r1.type = 'correspondance_officielle'
                MERGE (b)-[r2:CONNECTED_TO]->(a)
                SET r2.distance_km = 0.05, r2.type = 'correspondance_officielle'
                """
            )

            # 6. Trajets + USES_LINE + STARTS_AT + ENDS_AT
            session.run(
                """
                UNWIND $trajets AS t
                MERGE (tr:Trajet {trajet_id: t.trajet_id})
                SET tr.ligne_id = t.ligne_id,
                    tr.mode = t.mode,
                    tr.distance_km = t.distance_km,
                    tr.duree_minutes = t.duree_minutes,
                    tr.retard_minutes = t.retard_minutes,
                    tr.passagers_estimes = t.passagers_estimes,
                    tr.periode = t.periode,
                    tr.statut = t.statut,
                    tr.date_depart = t.date_depart,
                    tr.source_donnee = t.source_donnee
                WITH tr, t
                MATCH (l:Ligne {ligne_id: t.ligne_id})
                MERGE (tr)-[:USES_LINE]->(l)
                WITH tr, t
                MATCH (s_dep:Station {station_id: t.station_depart_id})
                MERGE (tr)-[:STARTS_AT]->(s_dep)
                WITH tr, t
                MATCH (s_arr:Station {station_id: t.station_arrivee_id})
                MERGE (tr)-[:ENDS_AT]->(s_arr)
                """,
                trajets=trajets,
            )

            # 7. Perturbations + AFFECTS Station & Ligne
            session.run(
                """
                UNWIND $perturbations AS p
                MERGE (pt:Perturbation {perturbation_id: p.perturbation_id})
                SET pt.titre = p.titre,
                    pt.type = p.type,
                    pt.gravite = p.gravite,
                    pt.statut = p.statut,
                    pt.date_debut = p.date_debut,
                    pt.duree_estimee_min = p.duree_estimee_min,
                    pt.impact_capacite_pct = p.impact_capacite_pct,
                    pt.source_donnee = p.source_donnee
                WITH pt, p
                UNWIND p.lignes_affectees AS lid
                MATCH (l:Ligne {ligne_id: lid})
                MERGE (pt)-[:AFFECTS]->(l)
                WITH pt, p
                UNWIND p.stations_affectees AS sid
                MATCH (s:Station {station_id: sid})
                MERGE (pt)-[:AFFECTS]->(s)
                """,
                perturbations=perturbations,
            )

        counts = get_graph_counts()
        return {
            "synced_from_mongo": {
                "modes": len(modes),
                "lignes": len(lignes),
                "stations": len(stations),
                "trajets": len(trajets),
                "perturbations": len(perturbations),
            },
            "neo4j_counts": counts,
        }
    finally:
        mongo_client.close()
        neo4j_driver.close()


if __name__ == "__main__":
    summary = sync_all()
    print("Synchronisation MongoDB -> Neo4j terminée :")
    print("Éléments lus depuis MongoDB :", summary["synced_from_mongo"])
    print("Total nœuds Neo4j :", summary["neo4j_counts"]["total_nodes"])
    print("Nœuds par label :", summary["neo4j_counts"]["nodes_by_label"])
    print("Total relations Neo4j :", summary["neo4j_counts"]["total_relationships"])
    print("Relations par type :", summary["neo4j_counts"]["relationships_by_type"])
