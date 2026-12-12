"""Importation des données dans MongoDB avec création des index pertinents."""

from __future__ import annotations

import json
from typing import Any

from pymongo import ASCENDING, DESCENDING, GEOSPHERE

from src.config import PROCESSED_DATA_DIR
from src.generate_data import generate_all_datasets
from src.mongo_connection import get_mongo_client


def create_mongodb_indexes(db: Any) -> None:
    """Crée les index uniques, analytiques et géospatiaux sur les 4 collections."""
    db.stations.create_index([("station_id", ASCENDING)], unique=True)
    db.stations.create_index([("quartier", ASCENDING)])
    db.stations.create_index([("modes", ASCENDING)])
    db.stations.create_index([("localisation", GEOSPHERE)])

    db.lignes.create_index([("ligne_id", ASCENDING)], unique=True)
    db.lignes.create_index([("mode", ASCENDING)])

    db.trajets.create_index([("trajet_id", ASCENDING)], unique=True)
    db.trajets.create_index([("ligne_id", ASCENDING)])
    db.trajets.create_index([("station_depart_id", ASCENDING)])
    db.trajets.create_index([("statut", ASCENDING), ("periode", ASCENDING)])
    db.trajets.create_index([("date_depart", DESCENDING)])

    db.perturbations.create_index([("perturbation_id", ASCENDING)], unique=True)
    db.perturbations.create_index([("statut", ASCENDING), ("gravite", ASCENDING)])
    db.perturbations.create_index([("lignes_affectees", ASCENDING)])


def import_to_mongodb(regenerate: bool = False) -> dict[str, int]:
    """Charge les données dans MongoDB (idempotent via upsert sur les identifiants)."""
    if regenerate or not (PROCESSED_DATA_DIR / "stations.json").exists():
        datasets = generate_all_datasets()
    else:
        datasets = {}
        for name in ("lignes", "stations", "trajets", "perturbations"):
            path = PROCESSED_DATA_DIR / f"{name}.json"
            datasets[name] = json.loads(path.read_text(encoding="utf-8"))

    client = get_mongo_client()
    try:
        db = client["mobilite_casablanca"]
        create_mongodb_indexes(db)

        id_fields = {
            "lignes": "ligne_id",
            "stations": "station_id",
            "trajets": "trajet_id",
            "perturbations": "perturbation_id",
        }

        counts: dict[str, int] = {}
        for col_name, id_field in id_fields.items():
            col = db[col_name]
            for doc in datasets[col_name]:
                col.replace_one({id_field: doc[id_field]}, doc, upsert=True)
            counts[col_name] = col.count_documents({})
        return counts
    finally:
        client.close()


if __name__ == "__main__":
    result = import_to_mongodb(regenerate=True)
    total = sum(result.values())
    print("Importation MongoDB terminée :")
    for col_name, count in result.items():
        print(f"  - {col_name}: {count} documents")
    print(f"Total MongoDB : {total} documents")
