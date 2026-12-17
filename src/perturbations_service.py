"""Service de gestion des perturbations (enregistrement MongoDB + synchronisation Neo4j)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from src.mongo_connection import get_mongo_client
from src.neo4j_connection import get_neo4j_driver


def add_perturbation(
    titre: str,
    type_incident: str,
    gravite: str,
    lignes_affectees: list[str],
    stations_affectees: list[str],
    duree_estimee_min: int,
    impact_capacite_pct: int,
) -> dict[str, Any]:
    """Ajoute une perturbation active dans MongoDB et la synchronise dans Neo4j."""
    if not lignes_affectees:
        raise ValueError("Veuillez sélectionner au moins une ligne affectée.")
    if not stations_affectees:
        raise ValueError("Veuillez sélectionner au moins une station affectée.")

    mongo_client = get_mongo_client()
    neo4j_driver = get_neo4j_driver()
    try:
        db = mongo_client["mobilite_casablanca"]
        existing_count = db.perturbations.count_documents({})
        next_num = existing_count + 1
        pert_id = f"PRT_{next_num:03d}"
        while db.perturbations.find_one({"perturbation_id": pert_id}):
            next_num += 1
            pert_id = f"PRT_{next_num:03d}"

        doc = {
            "perturbation_id": pert_id,
            "titre": titre.strip() or f"{type_incident} — {', '.join(lignes_affectees)}",
            "type": type_incident,
            "gravite": gravite,
            "statut": "active",
            "lignes_affectees": lignes_affectees,
            "stations_affectees": stations_affectees,
            "date_debut": datetime.now(timezone.utc).isoformat(),
            "duree_estimee_min": int(duree_estimee_min),
            "impact_capacite_pct": int(impact_capacite_pct),
            "source_donnee": "utilisateur",
        }
        db.perturbations.insert_one(doc.copy())

        with neo4j_driver.session() as session:
            session.run(
                """
                MERGE (pt:Perturbation {perturbation_id: $p.perturbation_id})
                SET pt.titre = $p.titre,
                    pt.type = $p.type,
                    pt.gravite = $p.gravite,
                    pt.statut = $p.statut,
                    pt.date_debut = $p.date_debut,
                    pt.duree_estimee_min = $p.duree_estimee_min,
                    pt.impact_capacite_pct = $p.impact_capacite_pct,
                    pt.source_donnee = $p.source_donnee
                WITH pt
                UNWIND $p.lignes_affectees AS lid
                MATCH (l:Ligne {ligne_id: lid})
                MERGE (pt)-[:AFFECTS]->(l)
                WITH pt
                UNWIND $p.stations_affectees AS sid
                MATCH (s:Station {station_id: sid})
                MERGE (pt)-[:AFFECTS]->(s)
                """,
                p=doc,
            )

        doc.pop("_id", None)
        return doc
    finally:
        mongo_client.close()
        neo4j_driver.close()


def resolve_perturbation(perturbation_id: str) -> bool:
    """Marque une perturbation comme résolue dans MongoDB et Neo4j."""
    mongo_client = get_mongo_client()
    neo4j_driver = get_neo4j_driver()
    try:
        db = mongo_client["mobilite_casablanca"]
        res = db.perturbations.update_one(
            {"perturbation_id": perturbation_id},
            {"$set": {"statut": "resolue"}},
        )
        with neo4j_driver.session() as session:
            session.run(
                """
                MATCH (pt:Perturbation {perturbation_id: $pid})
                SET pt.statut = 'resolue'
                """,
                pid=perturbation_id,
            )
        return res.modified_count > 0
    finally:
        mongo_client.close()
        neo4j_driver.close()


def delete_perturbation(perturbation_id: str) -> bool:
    """Supprime une perturbation de MongoDB et de Neo4j."""
    mongo_client = get_mongo_client()
    neo4j_driver = get_neo4j_driver()
    try:
        db = mongo_client["mobilite_casablanca"]
        res = db.perturbations.delete_one({"perturbation_id": perturbation_id})
        with neo4j_driver.session() as session:
            session.run(
                """
                MATCH (pt:Perturbation {perturbation_id: $pid})
                DETACH DELETE pt
                """,
                pid=perturbation_id,
            )
        return res.deleted_count > 0
    finally:
        mongo_client.close()
        neo4j_driver.close()


def update_perturbation(
    perturbation_id: str,
    titre: str,
    type_incident: str,
    gravite: str,
    statut: str,
    lignes_affectees: list[str],
    stations_affectees: list[str],
    duree_estimee_min: int,
    impact_capacite_pct: int,
) -> bool:
    """Met à jour une perturbation existante dans MongoDB et Neo4j."""
    if not lignes_affectees:
        raise ValueError("Veuillez sélectionner au moins une ligne affectée.")
    if not stations_affectees:
        raise ValueError("Veuillez sélectionner au moins une station affectée.")

    mongo_client = get_mongo_client()
    neo4j_driver = get_neo4j_driver()
    try:
        db = mongo_client["mobilite_casablanca"]
        updates = {
            "titre": titre.strip() or f"{type_incident} — {', '.join(lignes_affectees)}",
            "type": type_incident,
            "gravite": gravite,
            "statut": statut,
            "lignes_affectees": lignes_affectees,
            "stations_affectees": stations_affectees,
            "duree_estimee_min": int(duree_estimee_min),
            "impact_capacite_pct": int(impact_capacite_pct),
        }
        res = db.perturbations.update_one(
            {"perturbation_id": perturbation_id},
            {"$set": updates},
        )
        with neo4j_driver.session() as session:
            session.run(
                """
                MATCH (pt:Perturbation {perturbation_id: $pid})
                SET pt.titre = $u.titre,
                    pt.type = $u.type,
                    pt.gravite = $u.gravite,
                    pt.statut = $u.statut,
                    pt.duree_estimee_min = $u.duree_estimee_min,
                    pt.impact_capacite_pct = $u.impact_capacite_pct
                WITH pt
                OPTIONAL MATCH (pt)-[old_r:AFFECTS]->()
                DELETE old_r
                WITH pt
                UNWIND $u.lignes_affectees AS lid
                MATCH (l:Ligne {ligne_id: lid})
                MERGE (pt)-[:AFFECTS]->(l)
                WITH pt
                UNWIND $u.stations_affectees AS sid
                MATCH (s:Station {station_id: sid})
                MERGE (pt)-[:AFFECTS]->(s)
                """,
                pid=perturbation_id,
                u=updates,
            )
        return res.matched_count > 0
    finally:
        mongo_client.close()
        neo4j_driver.close()
