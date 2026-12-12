"""Tests de cohérence des données, requêtes, algorithmes et synchronisation."""

from src.cypher_queries import run_all_cypher_queries
from src.graph_analysis import run_full_graph_analysis
from src.mongo_queries import run_all_mongo_queries
from src.sync_mongo_neo4j import sync_all


def test_sync_idempotency():
    first = sync_all()
    second = sync_all()
    assert first["neo4j_counts"]["total_nodes"] == second["neo4j_counts"]["total_nodes"]
    assert (
        first["neo4j_counts"]["total_relationships"]
        == second["neo4j_counts"]["total_relationships"]
    )


def test_mongo_queries_execute():
    results = run_all_mongo_queries()
    assert len(results) >= 8
    aggregations = [v for v in results.values() if v["type"] == "aggregation"]
    assert len(aggregations) >= 3
    for val in results.values():
        assert len(val["data"]) > 0


def test_cypher_queries_execute():
    results = run_all_cypher_queries()
    assert len(results) >= 10
    for val in results.values():
        assert len(val["data"]) > 0


def test_graph_algorithms():
    report = run_full_graph_analysis()
    assert len(report["top_15_stations_strategiques"]) == 15
    res = report["resilience_et_connectivite"]
    assert res["baseline"]["composantes_connexes"] >= 1
    assert res["simulation_perturbation"]["composantes_connexes"] >= 1
