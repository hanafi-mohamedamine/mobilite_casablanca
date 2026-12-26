"""Service CRUD des stations (synchronisé entre MongoDB et Neo4j)."""

from __future__ import annotations

from typing import Any

from src.mongo_connection import get_mongo_client
from src.neo4j_connection import get_neo4j_driver


def _slugify(name: str) -> str:
    clean = (
        name.lower()
        .replace("é", "e")
        .replace("è", "e")
        .replace("ê", "e")
        .replace("à", "a")
        .replace("â", "a")
        .replace("î", "i")
        .replace("ô", "o")
        .replace("û", "u")
        .replace("'", "_")
        .replace(" ", "_")
        .replace("-", "_")
    )
    return "".join(ch for ch in clean if ch.isalnum() or ch == "_")


def _modes_from_lignes(db: Any, lignes: list[str]) -> list[str]:
    docs = list(db.lignes.find({"ligne_id": {"$in": lignes}}, {"_id": 0, "mode": 1}))
    modes = sorted({d["mode"] for d in docs if d.get("mode")})
    return modes or ["Tramway"]


def add_station(
    nom: str,
    quartier: str,
    latitude: float,
    longitude: float,
    lignes: list[str],
    accessibilite_pmr: bool = True,
    frequentation_estimee_jour: int = 3500,
) -> dict[str, Any]:
    """Ajoute une nouvelle station dans MongoDB et la crée dans Neo4j."""
    if not nom.strip():
        raise ValueError("Le nom de la station est obligatoire.")
    if not quartier.strip():
        raise ValueError("Le quartier est obligatoire.")
    if not lignes:
        raise ValueError("Veuillez sélectionner au moins une ligne.")

    mongo_client = get_mongo_client()
    neo4j_driver = get_neo4j_driver()
    try:
        db = mongo_client["mobilite_casablanca"]
        base_id = f"ST_{_slugify(nom).upper()}"
        station_id = base_id
        suffix = 2
        while db.stations.find_one({"station_id": station_id}):
            station_id = f"{base_id}_{suffix}"
            suffix += 1

        modes = _modes_from_lignes(db, lignes)
        doc: dict[str, Any] = {
            "station_id": station_id,
            "nom": nom.strip(),
            "quartier": quartier.strip(),
            "ville": "Casablanca",
            "localisation": {
                "type": "Point",
                "coordinates": [float(longitude), float(latitude)],
            },
            "latitude": float(latitude),
            "longitude": float(longitude),
            "lignes": lignes,
            "modes": modes,
            "correspondance": len(lignes) > 1,
            "accessibilite_pmr": bool(accessibilite_pmr),
            "equipements": ["abribus", "distributeur_billets", "affichage_temps_reel"],
            "frequentation_estimee_jour": int(frequentation_estimee_jour),
            "source_donnee": "utilisateur",
        }
        db.stations.insert_one(doc.copy())

        with neo4j_driver.session() as session:
            session.run(
                """
                MERGE (st:Station {station_id: $s.station_id})
                SET st.nom = $s.nom,
                    st.quartier = $s.quartier,
                    st.ville = $s.ville,
                    st.latitude = $s.latitude,
                    st.longitude = $s.longitude,
                    st.correspondance = $s.correspondance,
                    st.accessibilite_pmr = $s.accessibilite_pmr,
                    st.frequentation_estimee_jour = $s.frequentation_estimee_jour,
                    st.source_donnee = $s.source_donnee
                WITH st
                UNWIND $s.lignes AS lid
                MATCH (l:Ligne {ligne_id: lid})
                MERGE (st)-[:BELONGS_TO]->(l)
                WITH st
                UNWIND $s.modes AS m_nom
                MATCH (m:ModeTransport {nom: m_nom})
                MERGE (st)-[:SERVED_BY]->(m)
                """,
                s=doc,
            )

        return doc
    finally:
        mongo_client.close()
        neo4j_driver.close()


def update_station(
    station_id: str,
    nom: str,
    quartier: str,
    latitude: float,
    longitude: float,
    lignes: list[str],
    accessibilite_pmr: bool,
    frequentation_estimee_jour: int,
) -> bool:
    """Met à jour une station existante dans MongoDB et Neo4j."""
    if not nom.strip():
        raise ValueError("Le nom de la station est obligatoire.")
    if not quartier.strip():
        raise ValueError("Le quartier est obligatoire.")
    if not lignes:
        raise ValueError("Veuillez sélectionner au moins une ligne.")

    mongo_client = get_mongo_client()
    neo4j_driver = get_neo4j_driver()
    try:
        db = mongo_client["mobilite_casablanca"]
        modes = _modes_from_lignes(db, lignes)
        updates = {
            "nom": nom.strip(),
            "quartier": quartier.strip(),
            "localisation": {
                "type": "Point",
                "coordinates": [float(longitude), float(latitude)],
            },
            "latitude": float(latitude),
            "longitude": float(longitude),
            "lignes": lignes,
            "modes": modes,
            "correspondance": len(lignes) > 1,
            "accessibilite_pmr": bool(accessibilite_pmr),
            "frequentation_estimee_jour": int(frequentation_estimee_jour),
        }
        res = db.stations.update_one(
            {"station_id": station_id},
            {"$set": updates},
        )
        with neo4j_driver.session() as session:
            session.run(
                """
                MATCH (st:Station {station_id: $sid})
                SET st.nom = $u.nom,
                    st.quartier = $u.quartier,
                    st.latitude = $u.latitude,
                    st.longitude = $u.longitude,
                    st.correspondance = $u.correspondance,
                    st.accessibilite_pmr = $u.accessibilite_pmr,
                    st.frequentation_estimee_jour = $u.frequentation_estimee_jour
                WITH st
                OPTIONAL MATCH (st)-[r_b:BELONGS_TO]->()
                DELETE r_b
                WITH st
                OPTIONAL MATCH (st)-[r_s:SERVED_BY]->()
                DELETE r_s
                WITH st
                UNWIND $u.lignes AS lid
                MATCH (l:Ligne {ligne_id: lid})
                MERGE (st)-[:BELONGS_TO]->(l)
                WITH st
                UNWIND $u.modes AS m_nom
                MATCH (m:ModeTransport {nom: m_nom})
                MERGE (st)-[:SERVED_BY]->(m)
                """,
                sid=station_id,
                u=updates,
            )
        return res.matched_count > 0
    finally:
        mongo_client.close()
        neo4j_driver.close()


def delete_station(station_id: str) -> bool:
    """Supprime une station de MongoDB et de Neo4j."""
    mongo_client = get_mongo_client()
    neo4j_driver = get_neo4j_driver()
    try:
        db = mongo_client["mobilite_casablanca"]
        res = db.stations.delete_one({"station_id": station_id})
        db.lignes.update_many(
            {},
            {"$pull": {"stations_ordre": station_id}},
        )
        with neo4j_driver.session() as session:
            session.run(
                """
                MATCH (st:Station {station_id: $sid})
                DETACH DELETE st
                """,
                sid=station_id,
            )
        return res.deleted_count > 0
    finally:
        mongo_client.close()
        neo4j_driver.close()
