"""Moteur de recherche d'itinéraires hybride MongoDB + Neo4j pour Casablanca."""

from __future__ import annotations

from typing import Any

from src.mongo_connection import get_mongo_client
from src.neo4j_connection import get_neo4j_driver


def get_all_stations_from_mongo() -> list[dict[str, Any]]:
    """Récupère toutes les stations triées par nom depuis MongoDB."""
    client = get_mongo_client()
    try:
        db = client["mobilite_casablanca"]
        return list(
            db.stations.find({}, {"_id": 0}).sort("nom", 1)
        )
    finally:
        client.close()


def get_lines_and_perturbations_from_mongo() -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Récupère les métadonnées des lignes et les perturbations actives depuis MongoDB."""
    client = get_mongo_client()
    try:
        db = client["mobilite_casablanca"]
        lignes = {
            doc["ligne_id"]: doc
            for doc in db.lignes.find({}, {"_id": 0})
        }
        active_perts = list(
            db.perturbations.find({"statut": "active"}, {"_id": 0})
        )
        return lignes, active_perts
    finally:
        client.close()


def _build_route_summary(
    raw_nodes: list[dict[str, Any]],
    raw_rels: list[dict[str, Any]],
    stations_by_id: dict[str, dict[str, Any]],
    lignes_by_id: dict[str, dict[str, Any]],
    active_perts: list[dict[str, Any]],
) -> dict[str, Any]:
    """Transforme un chemin brut Neo4j en itinéraire structuré enrichi par MongoDB."""
    ordered_stations = [
        stations_by_id.get(n["station_id"], n) for n in raw_nodes
    ]

    segments: list[dict[str, Any]] = []
    total_dist = 0.0
    total_time = 0.0
    time_calculable = True

    for idx, rel in enumerate(raw_rels):
        from_st = ordered_stations[idx]
        to_st = ordered_stations[idx + 1]
        rel_type = rel["type"]
        dist = rel.get("dist")
        temps = rel.get("temps")

        if dist is not None:
            total_dist += float(dist)

        if rel_type == "NEXT_TO":
            lid = rel.get("ligne_id")
            if temps is not None:
                total_time += float(temps)
            else:
                time_calculable = False

            if segments and segments[-1]["type"] == "transit" and segments[-1]["ligne_id"] == lid:
                segments[-1]["arrivee"] = to_st["nom"]
                segments[-1]["arrivee_id"] = to_st["station_id"]
                segments[-1]["arrets"] += 1
                segments[-1]["stations"].append(to_st["nom"])
                segments[-1]["distance_km"] = round(
                    segments[-1]["distance_km"] + float(dist or 0.0), 2
                )
                if segments[-1]["temps_min"] is not None and temps is not None:
                    segments[-1]["temps_min"] = round(
                        segments[-1]["temps_min"] + float(temps), 1
                    )
                else:
                    segments[-1]["temps_min"] = None
            else:
                l_info = lignes_by_id.get(lid, {})
                segments.append(
                    {
                        "type": "transit",
                        "ligne_id": lid,
                        "ligne_nom": l_info.get("nom", lid),
                        "mode": l_info.get("mode", ""),
                        "couleur": l_info.get("couleur", "#333333"),
                        "depart": from_st["nom"],
                        "depart_id": from_st["station_id"],
                        "arrivee": to_st["nom"],
                        "arrivee_id": to_st["station_id"],
                        "arrets": 1,
                        "stations": [from_st["nom"], to_st["nom"]],
                        "distance_km": round(float(dist or 0.0), 2),
                        "temps_min": round(float(temps), 1) if temps is not None else None,
                    }
                )
        else:
            # Correspondance piétonne CONNECTED_TO (vitesse piétonne ~4.5 km/h)
            walk_min = round((float(dist) / 4.5) * 60.0, 1) if dist is not None else None
            if walk_min is not None:
                total_time += walk_min
            else:
                time_calculable = False
            segments.append(
                {
                    "type": "marche",
                    "ligne_id": "Marche",
                    "ligne_nom": "Correspondance piétonne",
                    "mode": "Marche",
                    "couleur": "#64748B",
                    "depart": from_st["nom"],
                    "depart_id": from_st["station_id"],
                    "arrivee": to_st["nom"],
                    "arrivee_id": to_st["station_id"],
                    "arrets": 0,
                    "stations": [from_st["nom"], to_st["nom"]],
                    "distance_km": round(float(dist or 0.0), 2),
                    "temps_min": walk_min,
                }
            )

    transit_segments = [s for s in segments if s["type"] == "transit"]
    lignes_utilisees: list[str] = []
    for s in transit_segments:
        if s["ligne_id"] not in lignes_utilisees:
            lignes_utilisees.append(s["ligne_id"])

    # Calcul des correspondances et pénalité réaliste de correspondance (~3 min par changement)
    correspondances: list[dict[str, Any]] = []
    for i in range(len(segments) - 1):
        curr_seg = segments[i]
        next_seg = segments[i + 1]
        if curr_seg["type"] == "transit" and next_seg["type"] == "transit":
            correspondances.append(
                {
                    "station": curr_seg["arrivee"],
                    "de_ligne": curr_seg["ligne_id"],
                    "vers_ligne": next_seg["ligne_id"],
                    "type": "Correspondance en station",
                }
            )
            if time_calculable:
                total_time += 3.0
        elif curr_seg["type"] == "marche" and next_seg["type"] == "transit" and i > 0:
            prev_seg = segments[i - 1]
            correspondances.append(
                {
                    "station": f"{prev_seg['arrivee']} → {next_seg['depart']}",
                    "de_ligne": prev_seg["ligne_id"],
                    "vers_ligne": next_seg["ligne_id"],
                    "type": f"Marche ({curr_seg['distance_km']} km)",
                }
            )

    nombre_changements = max(0, len(transit_segments) - 1)

    # Perturbations actives touchant les lignes ou stations de l'itinéraire
    route_st_ids = {s["station_id"] for s in ordered_stations}
    route_line_ids = set(lignes_utilisees)
    relevant_perts = [
        p
        for p in active_perts
        if (set(p.get("lignes_affectees", [])) & route_line_ids)
        or (set(p.get("stations_affectees", [])) & route_st_ids)
    ]

    return {
        "depart": ordered_stations[0],
        "arrivee": ordered_stations[-1],
        "stations": ordered_stations,
        "stations_intermediaires": [s["nom"] for s in ordered_stations[1:-1]],
        "segments": segments,
        "lignes_utilisees": lignes_utilisees,
        "correspondances": correspondances,
        "nombre_changements": nombre_changements,
        "nombre_arrets": len(ordered_stations) - 1,
        "distance_totale_km": round(total_dist, 2),
        "duree_estimee_min": round(total_time, 1) if time_calculable else None,
        "perturbations_actives": relevant_perts,
    }


def _extract_path_payload(path_obj: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Extrait les nœuds et relations d'un objet Path Neo4j."""
    nodes = [
        {"station_id": n["station_id"], "nom": n["nom"]}
        for n in path_obj.nodes
    ]
    rels = [
        {
            "type": r.type,
            "ligne_id": r.get("ligne_id"),
            "dist": r.get("distance_km"),
            "temps": r.get("temps_min"),
        }
        for r in path_obj.relationships
    ]
    return nodes, rels


def find_routes(start_station_id: str, end_station_id: str) -> dict[str, Any]:
    """Recherche le meilleur itinéraire et des alternatives via Neo4j + MongoDB."""
    stations_list = get_all_stations_from_mongo()
    stations_by_id = {s["station_id"]: s for s in stations_list}
    lignes_by_id, active_perts = get_lines_and_perturbations_from_mongo()

    if start_station_id not in stations_by_id or end_station_id not in stations_by_id:
        return {
            "found": False,
            "message": "Station de départ ou d'arrivée introuvable dans MongoDB.",
            "routes": [],
        }

    if start_station_id == end_station_id:
        return {
            "found": False,
            "message": "La station de départ et la station d'arrivée sont identiques.",
            "routes": [],
        }

    candidates: list[tuple[list[dict[str, Any]], list[dict[str, Any]]]] = []
    seen_signatures: set[tuple[str, ...]] = set()

    def add_candidate(nodes: list[dict[str, Any]], rels: list[dict[str, Any]]) -> None:
        sig = tuple(n["station_id"] for n in nodes)
        if sig not in seen_signatures:
            seen_signatures.add(sig)
            candidates.append((nodes, rels))

    driver = get_neo4j_driver()
    try:
        with driver.session() as session:
            # 1. Trajet direct (0 changement) sur une même ligne
            direct_rows = session.run(
                """
                MATCH (a:Station {station_id: $start_id})-[:BELONGS_TO]->(l:Ligne)<-[:BELONGS_TO]-(b:Station {station_id: $end_id})
                MATCH p = shortestPath((a)-[:NEXT_TO*..45]->(b))
                WHERE all(r IN relationships(p) WHERE r.ligne_id = l.ligne_id)
                RETURN p
                LIMIT 3
                """,
                start_id=start_station_id,
                end_id=end_station_id,
            )
            for rec in direct_rows:
                add_candidate(*_extract_path_payload(rec["p"]))

            # 2. Trajet avec 1 correspondance en station (pur NEXT_TO)
            one_change_rows = session.run(
                """
                MATCH (a:Station {station_id: $start_id})-[:BELONGS_TO]->(l1:Ligne)<-[:BELONGS_TO]-(hub:Station)-[:BELONGS_TO]->(l2:Ligne)<-[:BELONGS_TO]-(b:Station {station_id: $end_id})
                WHERE l1 <> l2
                MATCH p1 = shortestPath((a)-[:NEXT_TO*..40]->(hub))
                WHERE all(r IN relationships(p1) WHERE r.ligne_id = l1.ligne_id)
                MATCH p2 = shortestPath((hub)-[:NEXT_TO*..40]->(b))
                WHERE all(r IN relationships(p2) WHERE r.ligne_id = l2.ligne_id)
                RETURN p1, p2
                LIMIT 5
                """,
                start_id=start_station_id,
                end_id=end_station_id,
            )
            for rec in one_change_rows:
                n1, r1 = _extract_path_payload(rec["p1"])
                n2, r2 = _extract_path_payload(rec["p2"])
                add_candidate(n1 + n2[1:], r1 + r2)

            # 3. Trajet avec 1 correspondance officielle entre deux stations proches
            walk_rows = session.run(
                """
                MATCH (a:Station {station_id: $start_id})-[:BELONGS_TO]->(l1:Ligne)<-[:BELONGS_TO]-(c1:Station)-[w:CONNECTED_TO]->(c2:Station)-[:BELONGS_TO]->(l2:Ligne)<-[:BELONGS_TO]-(b:Station {station_id: $end_id})
                WHERE w.type = 'correspondance_officielle' AND l1 <> l2
                MATCH p1 = shortestPath((a)-[:NEXT_TO*0..30]->(c1))
                WHERE all(r IN relationships(p1) WHERE r.ligne_id = l1.ligne_id)
                MATCH p2 = shortestPath((c2)-[:NEXT_TO*0..30]->(b))
                WHERE all(r IN relationships(p2) WHERE r.ligne_id = l2.ligne_id)
                RETURN p1, w, p2
                LIMIT 4
                """,
                start_id=start_station_id,
                end_id=end_station_id,
            )
            for rec in walk_rows:
                n1, r1 = _extract_path_payload(rec["p1"])
                n2, r2 = _extract_path_payload(rec["p2"])
                w_rel = {
                    "type": rec["w"].type,
                    "ligne_id": None,
                    "dist": rec["w"].get("distance_km"),
                    "temps": None,
                }
                add_candidate(n1 + n2, r1 + [w_rel] + r2)

            # 4. Fallback multi-correspondances si aucun trajet 0 ou 1 changement trouvé
            if not candidates:
                fb_rows = session.run(
                    """
                    MATCH (a:Station {station_id: $start_id}),
                          (b:Station {station_id: $end_id}),
                          p = shortestPath((a)-[:NEXT_TO*..45]->(b))
                    RETURN p
                    """,
                    start_id=start_station_id,
                    end_id=end_station_id,
                )
                for rec in fb_rows:
                    add_candidate(*_extract_path_payload(rec["p"]))

            if not candidates:
                fb_walk = session.run(
                    """
                    MATCH (a:Station {station_id: $start_id}),
                          (b:Station {station_id: $end_id}),
                          p = shortestPath((a)-[:NEXT_TO|CONNECTED_TO*..45]->(b))
                    RETURN p
                    """,
                    start_id=start_station_id,
                    end_id=end_station_id,
                )
                for rec in fb_walk:
                    add_candidate(*_extract_path_payload(rec["p"]))
    finally:
        driver.close()

    if not candidates:
        return {
            "found": False,
            "message": "Aucun itinéraire disponible dans le réseau Neo4j entre ces deux stations.",
            "routes": [],
        }

    built_routes = [
        _build_route_summary(nodes, rels, stations_by_id, lignes_by_id, active_perts)
        for nodes, rels in candidates
    ]

    # Trier par : (nombre de changements, durée estimée si calculable, distance)
    built_routes.sort(
        key=lambda r: (
            r["nombre_changements"],
            r["duree_estimee_min"] if r["duree_estimee_min"] is not None else 9999.0,
            r["distance_totale_km"],
        )
    )

    return {
        "found": True,
        "message": f"{len(built_routes)} itinéraire(s) trouvé(s) via Neo4j.",
        "routes": built_routes[:3],
    }
