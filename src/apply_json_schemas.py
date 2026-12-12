"""Application des schémas de validation $jsonSchema sur les 4 collections MongoDB."""

from __future__ import annotations

from typing import Any

from src.mongo_connection import get_mongo_client

JSON_SCHEMAS: dict[str, dict[str, Any]] = {
    "stations": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "station_id",
                "nom",
                "quartier",
                "localisation",
                "lignes",
                "modes",
                "source_donnee",
            ],
            "properties": {
                "station_id": {"bsonType": "string"},
                "nom": {"bsonType": "string"},
                "quartier": {"bsonType": "string"},
                "localisation": {
                    "bsonType": "object",
                    "required": ["type", "coordinates"],
                    "properties": {
                        "type": {"enum": ["Point"]},
                        "coordinates": {"bsonType": "array", "minItems": 2, "maxItems": 2},
                    },
                },
                "lignes": {"bsonType": "array", "minItems": 1},
                "modes": {"bsonType": "array", "minItems": 1},
                "correspondance": {"bsonType": "bool"},
                "frequentation_estimee_jour": {"bsonType": "int", "minimum": 0},
                "source_donnee": {"bsonType": "string"},
            },
        }
    },
    "lignes": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "ligne_id",
                "nom",
                "mode",
                "longueur_km",
                "stations_ordre",
                "source_donnee",
            ],
            "properties": {
                "ligne_id": {"bsonType": "string"},
                "nom": {"bsonType": "string"},
                "mode": {"enum": ["Tramway", "Busway"]},
                "longueur_km": {"bsonType": ["double", "int"], "minimum": 0},
                "stations_ordre": {"bsonType": "array", "minItems": 2},
                "capacite_vehicule": {"bsonType": "int", "minimum": 1},
                "source_donnee": {"bsonType": "string"},
            },
        }
    },
    "trajets": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "trajet_id",
                "ligne_id",
                "mode",
                "station_depart_id",
                "station_arrivee_id",
                "distance_km",
                "duree_minutes",
                "statut",
                "source_donnee",
            ],
            "properties": {
                "trajet_id": {"bsonType": "string"},
                "ligne_id": {"bsonType": "string"},
                "mode": {"enum": ["Tramway", "Busway"]},
                "station_depart_id": {"bsonType": "string"},
                "station_arrivee_id": {"bsonType": "string"},
                "distance_km": {"bsonType": ["double", "int"], "minimum": 0},
                "duree_minutes": {"bsonType": "int", "minimum": 1},
                "statut": {"enum": ["termine", "en_cours", "retarde"]},
                "periode": {"enum": ["pointe", "creuse"]},
                "source_donnee": {"bsonType": "string"},
            },
        }
    },
    "perturbations": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "perturbation_id",
                "titre",
                "type",
                "gravite",
                "statut",
                "lignes_affectees",
                "stations_affectees",
                "source_donnee",
            ],
            "properties": {
                "perturbation_id": {"bsonType": "string"},
                "titre": {"bsonType": "string"},
                "type": {"bsonType": "string"},
                "gravite": {"enum": ["faible", "moyenne", "haute", "critique"]},
                "statut": {"enum": ["active", "resolue"]},
                "lignes_affectees": {"bsonType": "array"},
                "stations_affectees": {"bsonType": "array"},
                "impact_capacite_pct": {"bsonType": "int", "minimum": 0, "maximum": 100},
                "source_donnee": {"bsonType": "string"},
            },
        }
    },
}


def apply_json_schemas() -> dict[str, bool]:
    """Applique les validateurs $jsonSchema sur les 4 collections existantes."""
    client = get_mongo_client()
    try:
        db = client["mobilite_casablanca"]
        status: dict[str, bool] = {}
        for col_name, validator in JSON_SCHEMAS.items():
            res = db.command(
                {
                    "collMod": col_name,
                    "validator": validator,
                    "validationLevel": "strict",
                    "validationAction": "error",
                }
            )
            status[col_name] = res.get("ok") == 1.0
        return status
    finally:
        client.close()


if __name__ == "__main__":
    applied = apply_json_schemas()
    print("Schémas $jsonSchema appliqués :", applied)
