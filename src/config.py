"""Configuration centralisée du projet Mobilité Urbaine à Casablanca."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
QUERIES_DIR = BASE_DIR / "queries"
REPORTS_DIR = BASE_DIR / "reports"

# Chargement sécurisé des variables d'environnement depuis .env
load_dotenv(BASE_DIR / ".env")

MONGO_URI: str = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB: str = os.getenv("MONGO_DB", "mobilite_casablanca")

NEO4J_URI: str = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER: str = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD: str | None = os.getenv("NEO4J_PASSWORD")


def ensure_directories() -> None:
    """Crée les répertoires de données et de rapports s'ils n'existent pas."""
    for directory in (RAW_DATA_DIR, PROCESSED_DATA_DIR, QUERIES_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)
