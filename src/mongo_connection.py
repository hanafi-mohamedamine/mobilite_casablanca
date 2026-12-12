"""Gestionnaire de connexion MongoDB avec PyMongo."""

from __future__ import annotations

from pymongo import MongoClient
from pymongo.database import Database

from src.config import MONGO_DB, MONGO_URI


def get_mongo_client() -> MongoClient:
    """Retourne un client PyMongo connecté et vérifié."""
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    client.admin.command("ping")
    return client


def get_database(client: MongoClient | None = None) -> Database:
    """Retourne la base de données MongoDB mobilite_casablanca."""
    active_client = client or get_mongo_client()
    return active_client[MONGO_DB]


def get_collection_counts() -> dict[str, int]:
    """Retourne le nombre réel de documents pour chacune des 4 collections."""
    client = get_mongo_client()
    try:
        db = client[MONGO_DB]
        collections = ["stations", "lignes", "trajets", "perturbations"]
        return {name: db[name].count_documents({}) for name in collections}
    finally:
        client.close()
