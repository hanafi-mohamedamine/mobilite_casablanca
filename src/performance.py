"""Analyse de performance réelle MongoDB (explain) et Neo4j (EXPLAIN / PROFILE)."""

from __future__ import annotations

import json
import time
from typing import Any

from pymongo import ASCENDING

from src.config import REPORTS_DIR, ensure_directories
from src.mongo_connection import get_mongo_client
from src.neo4j_connection import get_neo4j_driver


def benchmark_mongodb_index() -> dict[str, Any]:
    """Compare une requête MongoDB sur `trajets` avant et après indexation sur `ligne_id`."""
    client = get_mongo_client()
    try:
        db = client["mobilite_casablanca"]
        col = db.trajets

        # Supprimer temporairement l'index sur ligne_id pour mesurer COLLSCAN
        existing_indexes = col.index_information()
        if "ligne_id_1" in existing_indexes:
            col.drop_index("ligne_id_1")

        t0 = time.perf_counter()
        explain_before = db.command(
            "explain",
            {"find": "trajets", "filter": {"ligne_id": "T1", "periode": "pointe"}},
            verbosity="executionStats",
        )
        t1 = time.perf_counter()

        # Recréer l'index sur ligne_id
        col.create_index([("ligne_id", ASCENDING)])

        t2 = time.perf_counter()
        explain_after = db.command(
            "explain",
            {"find": "trajets", "filter": {"ligne_id": "T1", "periode": "pointe"}},
            verbosity="executionStats",
        )
        t3 = time.perf_counter()

        stats_before = explain_before.get("executionStats", {})
        stats_after = explain_after.get("executionStats", {})

        def extract_stage(plan: dict[str, Any]) -> str:
            winning = plan.get("queryPlanner", {}).get("winningPlan", {})
            stage = winning.get("stage", "UNKNOWN")
            input_stage = winning.get("inputStage", {}).get("stage")
            return f"{stage} -> {input_stage}" if input_stage else stage

        return {
            "requete": "db.trajets.find({ligne_id: 'T1', periode: 'pointe'})",
            "avant_index": {
                "plan": extract_stage(explain_before),
                "executionTimeMillis": stats_before.get("executionTimeMillis"),
                "totalDocsExamined": stats_before.get("totalDocsExamined"),
                "nReturned": stats_before.get("nReturned"),
                "client_ms": round((t1 - t0) * 1000, 3),
            },
            "apres_index": {
                "plan": extract_stage(explain_after),
                "executionTimeMillis": stats_after.get("executionTimeMillis"),
                "totalDocsExamined": stats_after.get("totalDocsExamined"),
                "nReturned": stats_after.get("nReturned"),
                "client_ms": round((t3 - t2) * 1000, 3),
            },
            "index_actifs_trajets": list(col.index_information().keys()),
        }
    finally:
        client.close()


def benchmark_neo4j_explain_and_profile() -> dict[str, Any]:
    """Exécute EXPLAIN et PROFILE sur Neo4j avant et après indexation sur Station(quartier)."""
    driver = get_neo4j_driver()
    try:
        with driver.session() as session:
            # 1. Comparaison avant/après index sur Station(quartier)
            session.run("DROP INDEX station_quartier_idx IF EXISTS")

            res_before = session.run(
                "PROFILE MATCH (s:Station {quartier: 'Maârif'}) RETURN s.nom AS nom"
            )
            list(res_before)
            summary_before = res_before.consume()

            session.run(
                "CREATE INDEX station_quartier_idx IF NOT EXISTS FOR (s:Station) ON (s.quartier)"
            )
            # Attendre que l'index soit en ligne
            session.run("CALL db.awaitIndexes(5)")

            res_after = session.run(
                "PROFILE MATCH (s:Station {quartier: 'Maârif'}) RETURN s.nom AS nom"
            )
            list(res_after)
            summary_after = res_after.consume()

            # 2. EXPLAIN et PROFILE sur une requête de chemin / connectivité
            explain_res = session.run(
                """
                EXPLAIN
                MATCH (s:Station {station_id: 'ST_ABDELMOUMEN'})-[:NEXT_TO|CONNECTED_TO*1..2]->(v:Station)
                RETURN count(DISTINCT v) AS voisins_2_sauts
                """
            )
            explain_summary = explain_res.consume()

            profile_res = session.run(
                """
                PROFILE
                MATCH (s:Station {station_id: 'ST_ABDELMOUMEN'})-[:NEXT_TO|CONNECTED_TO*1..2]->(v:Station)
                RETURN count(DISTINCT v) AS voisins_2_sauts
                """
            )
            profile_rows = profile_res.data()
            profile_summary = profile_res.consume()

            def sum_db_hits(profile_plan: Any) -> int:
                if profile_plan is None:
                    return 0
                hits = profile_plan.get("dbHits", 0)
                for child in profile_plan.get("children", []):
                    hits += sum_db_hits(child)
                return hits

            return {
                "comparaison_index_quartier": {
                    "requete": "MATCH (s:Station {quartier: 'Maârif'}) RETURN s.nom",
                    "avant_index": {
                        "operator_racine": summary_before.profile.get("operatorType") if summary_before.profile else None,
                        "total_db_hits": sum_db_hits(summary_before.profile),
                        "result_available_after_ms": summary_before.result_available_after,
                    },
                    "apres_index": {
                        "operator_racine": summary_after.profile.get("operatorType") if summary_after.profile else None,
                        "total_db_hits": sum_db_hits(summary_after.profile),
                        "result_available_after_ms": summary_after.result_available_after,
                    },
                },
                "explain_voisins_2_sauts": {
                    "operator_racine": explain_summary.plan.get("operatorType") if explain_summary.plan else None,
                    "identifiers": explain_summary.plan.get("identifiers") if explain_summary.plan else [],
                },
                "profile_voisins_2_sauts": {
                    "resultat": profile_rows,
                    "total_db_hits": sum_db_hits(profile_summary.profile),
                    "result_available_after_ms": profile_summary.result_available_after,
                },
            }
    finally:
        driver.close()


def run_performance_report() -> dict[str, Any]:
    """Exécute les benchmarks MongoDB et Neo4j et sauvegarde le rapport."""
    ensure_directories()
    mongo_perf = benchmark_mongodb_index()
    neo4j_perf = benchmark_neo4j_explain_and_profile()
    report = {
        "mongodb": mongo_perf,
        "neo4j": neo4j_perf,
    }
    out_path = REPORTS_DIR / "performance_results.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    rep = run_performance_report()
    print("Rapport de performance généré :")
    print("MongoDB avant index :", rep["mongodb"]["avant_index"])
    print("MongoDB après index :", rep["mongodb"]["apres_index"])
    print("Neo4j avant index :", rep["neo4j"]["comparaison_index_quartier"]["avant_index"])
    print("Neo4j après index :", rep["neo4j"]["comparaison_index_quartier"]["apres_index"])
