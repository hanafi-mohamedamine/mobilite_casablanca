"""Gestionnaire de connexion Neo4j avec le pilote officiel."""

from __future__ import annotations

from neo4j import Driver, GraphDatabase

from src.config import NEO4J_PASSWORD, NEO4J_URI, NEO4J_USER


def get_neo4j_driver() -> Driver:
    """Retourne un pilote Neo4j connecté et vérifié."""
    if not NEO4J_PASSWORD:
        raise ValueError(
            "La variable NEO4J_PASSWORD est absente du fichier .env."
        )
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    driver.verify_connectivity()
    return driver


def get_graph_counts() -> dict[str, dict[str, int]]:
    """Retourne le nombre réel de nœuds par label et de relations par type."""
    driver = get_neo4j_driver()
    try:
        with driver.session() as session:
            node_rows = session.run(
                "MATCH (n) UNWIND labels(n) AS label "
                "RETURN label, count(n) AS total ORDER BY total DESC"
            ).data()
            rel_rows = session.run(
                "MATCH ()-[r]->() "
                "RETURN type(r) AS rel_type, count(r) AS total ORDER BY total DESC"
            ).data()
            total_nodes = session.run("MATCH (n) RETURN count(n) AS c").single()["c"]
            total_rels = session.run("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"]
        return {
            "total_nodes": total_nodes,
            "total_relationships": total_rels,
            "nodes_by_label": {r["label"]: r["total"] for r in node_rows},
            "relationships_by_type": {r["rel_type"]: r["total"] for r in rel_rows},
        }
    finally:
        driver.close()
