"""Requêtes analytiques et pipelines d'agrégation MongoDB pour Casablanca."""

from __future__ import annotations

import json
from typing import Any

from src.config import REPORTS_DIR, ensure_directories
from src.mongo_connection import get_mongo_client


def run_all_mongo_queries() -> dict[str, dict[str, Any]]:
    """Exécute 10 requêtes MongoDB (dont 6 pipelines d'agrégation) et retourne les résultats."""
    client = get_mongo_client()
    try:
        db = client["mobilite_casablanca"]

        results: dict[str, dict[str, Any]] = {}

        # Q1 (Agrégation) : Nombre de stations par mode de transport
        q1 = list(
            db.stations.aggregate(
                [
                    {"$unwind": "$modes"},
                    {
                        "$group": {
                            "_id": "$modes",
                            "nombre_stations": {"$sum": 1},
                            "frequentation_totale_jour": {"$sum": "$frequentation_estimee_jour"},
                        }
                    },
                    {"$sort": {"nombre_stations": -1}},
                ]
            )
        )
        results["q1_stations_par_mode"] = {
            "titre": "Nombre de stations et fréquentation par mode de transport",
            "type": "aggregation",
            "data": q1,
        }

        # Q2 (Agrégation) : Nombre de lignes et longueur totale par mode
        q2 = list(
            db.lignes.aggregate(
                [
                    {
                        "$group": {
                            "_id": "$mode",
                            "nombre_lignes": {"$sum": 1},
                            "longueur_totale_km": {"$sum": "$longueur_km"},
                            "capacite_moyenne": {"$avg": "$capacite_vehicule"},
                        }
                    },
                    {"$sort": {"nombre_lignes": -1}},
                ]
            )
        )
        results["q2_lignes_par_mode"] = {
            "titre": "Nombre de lignes et longueur cumulée par mode",
            "type": "aggregation",
            "data": q2,
        }

        # Q3 (Agrégation) : Répartition des perturbations par gravité et statut
        q3 = list(
            db.perturbations.aggregate(
                [
                    {
                        "$group": {
                            "_id": {"gravite": "$gravite", "statut": "$statut"},
                            "nombre": {"$sum": 1},
                            "duree_moyenne_min": {"$avg": "$duree_estimee_min"},
                        }
                    },
                    {"$sort": {"nombre": -1}},
                ]
            )
        )
        results["q3_repartition_perturbations"] = {
            "titre": "Répartition des perturbations par gravité et statut",
            "type": "aggregation",
            "data": q3,
        }

        # Q4 (Find + Sort) : Top 10 des stations les plus fréquentées
        q4 = list(
            db.stations.find(
                {},
                {
                    "_id": 0,
                    "station_id": 1,
                    "nom": 1,
                    "quartier": 1,
                    "lignes": 1,
                    "modes": 1,
                    "frequentation_estimee_jour": 1,
                },
            )
            .sort("frequentation_estimee_jour", -1)
            .limit(10)
        )
        results["q4_top_stations_frequentation"] = {
            "titre": "Top 10 des stations les plus fréquentées (estimation/jour)",
            "type": "find",
            "data": q4,
        }

        # Q5 (Agrégation) : Analyse des trajets par ligne (durée, distance, passagers)
        q5 = list(
            db.trajets.aggregate(
                [
                    {
                        "$group": {
                            "_id": "$ligne_id",
                            "nombre_trajets": {"$sum": 1},
                            "duree_moyenne_min": {"$avg": "$duree_minutes"},
                            "distance_moyenne_km": {"$avg": "$distance_km"},
                            "passagers_moyens": {"$avg": "$passagers_estimes"},
                            "retard_moyen_min": {"$avg": "$retard_minutes"},
                        }
                    },
                    {"$sort": {"nombre_trajets": -1}},
                ]
            )
        )
        results["q5_analyse_trajets_par_ligne"] = {
            "titre": "Statistiques des trajets par ligne",
            "type": "aggregation",
            "data": q5,
        }

        # Q6 (Géospatial $near) : Stations situées à moins de 2 km de Place Nations Unies
        q6 = list(
            db.stations.find(
                {
                    "localisation": {
                        "$near": {
                            "$geometry": {"type": "Point", "coordinates": [-7.6188, 33.5928]},
                            "$maxDistance": 2000,
                        }
                    }
                },
                {"_id": 0, "station_id": 1, "nom": 1, "quartier": 1, "lignes": 1},
            ).limit(15)
        )
        results["q6_stations_proches_centre"] = {
            "titre": "Stations dans un rayon de 2 km autour de Place Nations Unies",
            "type": "geospatial",
            "data": q6,
        }

        # Q7 (Agrégation) : Durée moyenne et volume des trajets selon la période (pointe vs creuse)
        q7 = list(
            db.trajets.aggregate(
                [
                    {
                        "$group": {
                            "_id": {"periode": "$periode", "mode": "$mode"},
                            "nombre_trajets": {"$sum": 1},
                            "duree_moyenne_min": {"$avg": "$duree_minutes"},
                            "passagers_moyens": {"$avg": "$passagers_estimes"},
                        }
                    },
                    {"$sort": {"_id.periode": 1}},
                ]
            )
        )
        results["q7_trajets_pointe_vs_creuse"] = {
            "titre": "Comparaison des trajets en heure de pointe vs heure creuse",
            "type": "aggregation",
            "data": q7,
        }

        # Q8 (Agrégation) : Agrégation des perturbations par ligne
        q8 = list(
            db.perturbations.aggregate(
                [
                    {"$unwind": "$lignes_affectees"},
                    {
                        "$group": {
                            "_id": "$lignes_affectees",
                            "nombre_perturbations": {"$sum": 1},
                            "duree_totale_min": {"$sum": "$duree_estimee_min"},
                            "impact_moyen_pct": {"$avg": "$impact_capacite_pct"},
                        }
                    },
                    {"$sort": {"nombre_perturbations": -1}},
                ]
            )
        )
        results["q8_perturbations_par_ligne"] = {
            "titre": "Impact cumulé des perturbations par ligne",
            "type": "aggregation",
            "data": q8,
        }

        # Q9 (Find) : Liste des pôles de correspondance (stations multi-lignes)
        q9 = list(
            db.stations.find(
                {"correspondance": True},
                {"_id": 0, "station_id": 1, "nom": 1, "quartier": 1, "lignes": 1, "modes": 1},
            )
        )
        results["q9_poles_correspondance"] = {
            "titre": "Pôles de correspondance multi-lignes à Casablanca",
            "type": "find",
            "data": q9,
        }

        # Q10 (Agrégation) : Couverture des quartiers par nombre de stations
        q10 = list(
            db.stations.aggregate(
                [
                    {
                        "$group": {
                            "_id": "$quartier",
                            "nombre_stations": {"$sum": 1},
                            "lignes_presentes": {"$addToSet": "$lignes"},
                        }
                    },
                    {"$sort": {"nombre_stations": -1}},
                    {"$limit": 12},
                ]
            )
        )
        results["q10_couverture_quartiers"] = {
            "titre": "Top 12 des quartiers les mieux desservis",
            "type": "aggregation",
            "data": q10,
        }

        # Q11 (Agrégation $lookup) : Perturbations enrichies avec les détails des lignes affectées
        q11 = list(
            db.perturbations.aggregate(
                [
                    {"$match": {"statut": "active"}},
                    {"$unwind": "$lignes_affectees"},
                    {
                        "$lookup": {
                            "from": "lignes",
                            "localField": "lignes_affectees",
                            "foreignField": "ligne_id",
                            "as": "details_ligne",
                        }
                    },
                    {"$unwind": "$details_ligne"},
                    {
                        "$project": {
                            "_id": 0,
                            "perturbation_id": 1,
                            "titre": 1,
                            "gravite": 1,
                            "ligne_id": "$lignes_affectees",
                            "mode": "$details_ligne.mode",
                            "capacite_vehicule": "$details_ligne.capacite_vehicule",
                        }
                    },
                ]
            )
        )
        results["q11_perturbations_avec_details_lignes"] = {
            "titre": "Perturbations actives jointes aux lignes ($lookup)",
            "type": "aggregation",
            "data": q11,
        }

        # Q12 (Agrégation $facet) : Tableau multi-facettes sur les trajets
        q12 = list(
            db.trajets.aggregate(
                [
                    {
                        "$facet": {
                            "par_mode": [
                                {
                                    "$group": {
                                        "_id": "$mode",
                                        "total": {"$sum": 1},
                                        "duree_moy": {"$avg": "$duree_minutes"},
                                    }
                                }
                            ],
                            "par_statut": [
                                {"$group": {"_id": "$statut", "total": {"$sum": 1}}}
                            ],
                            "par_periode": [
                                {
                                    "$group": {
                                        "_id": "$periode",
                                        "total": {"$sum": 1},
                                        "passagers_moy": {"$avg": "$passagers_estimes"},
                                    }
                                }
                            ],
                        }
                    }
                ]
            )
        )
        results["q12_synthese_multifacettes_trajets"] = {
            "titre": "Synthèse multi-facettes des trajets ($facet)",
            "type": "aggregation",
            "data": q12,
        }

        return results
    finally:
        client.close()


if __name__ == "__main__":
    ensure_directories()
    res = run_all_mongo_queries()
    out_path = REPORTS_DIR / "mongo_queries_results.json"
    out_path.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(res)} requêtes MongoDB exécutées et sauvegardées dans {out_path}")
    for key, val in res.items():
        print(f"  - {key} ({val['type']}): {len(val['data'])} résultats")
