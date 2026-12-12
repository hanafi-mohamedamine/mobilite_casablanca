"""Tests de connexion réelle à MongoDB 7 et Neo4j 5."""

from src.mongo_connection import get_collection_counts, get_mongo_client
from src.neo4j_connection import get_graph_counts, get_neo4j_driver


def test_mongodb_connection_and_collections():
    client = get_mongo_client()
    try:
        ping = client.admin.command("ping")
        assert ping.get("ok") == 1.0
        counts = get_collection_counts()
        assert set(counts.keys()) == {"stations", "lignes", "trajets", "perturbations"}
        assert sum(counts.values()) >= 1000
    finally:
        client.close()


def test_neo4j_connection_and_graph_volume():
    driver = get_neo4j_driver()
    try:
        driver.verify_connectivity()
        counts = get_graph_counts()
        assert counts["total_nodes"] >= 500
        assert counts["total_relationships"] >= 1500
        for label in ("Station", "Ligne", "ModeTransport", "Trajet", "Perturbation"):
            assert label in counts["nodes_by_label"]
        for rel in ("CONNECTED_TO", "BELONGS_TO", "SERVED_BY", "NEXT_TO", "AFFECTS"):
            assert rel in counts["relationships_by_type"]
    finally:
        driver.close()
