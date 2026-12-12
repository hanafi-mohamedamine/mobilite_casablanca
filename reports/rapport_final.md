# Rapport Final — Tests, Performances et Analyses

**Projet** : Mobilité Urbaine et Résilience du Transport à Casablanca  
**Date d'exécution** : 12 décembre 2026  

---

## 1. Volumétrie réelle vérifiée

### MongoDB 7 (`mobilite_casablanca`)
- `stations` : **91** documents (`source_donnee: "reelle_casatramway_casabusway_coords_approx"`)
- `lignes` : **6** documents (`T1`, `T2`, `T3`, `T4`, `BW1`, `BW2`)
- `trajets` : **900** documents (`source_donnee: "synthetique"`)
- `perturbations` : **45** documents (`source_donnee: "synthetique"`)
- **Total MongoDB** : **1 042 documents** (objectif ≥ 1 000 atteint).

### Neo4j 5 Community
- **Total nœuds** : **1 044** (objectif ≥ 500 atteint) :
  - `Trajet` : 900
  - `Station` : 91
  - `Perturbation` : 45
  - `Ligne` : 6
  - `ModeTransport` : 2
- **Total relations** : **3 633** (objectif ≥ 1 500 atteint) :
  - `USES_LINE` : 900 | `STARTS_AT` : 900 | `ENDS_AT` : 900
  - `CONNECTED_TO` : 388 | `NEXT_TO` : 188 | `AFFECTS` : 157
  - `SERVED_BY` : 100 | `BELONGS_TO` : 100
- **Idempotence** : Une double exécution de `python -m src.sync_mongo_neo4j` conserve exactement 1 044 nœuds et 3 633 relations sans aucun doublon.

---

## 2. Résultats des algorithmes de graphes (NetworkX)

*(Note : Neo4j Graph Data Science n'étant pas installé dans l'instance Neo4j Community, les algorithmes ont été exécutés avec NetworkX sur le graphe extrait de Neo4j.)*

### Top 5 des stations stratégiques (centralité d'intermédiarité)
| Rang | Station | Quartier | Lignes | Degré | Centralité d'intermédiarité |
| :--- | :--- | :--- | :--- | :---: | :---: |
| 1 | Bachkou | Oasis | T1 | 7 | 0,3121 |
| 2 | Derb Sultan | Derb Sultan | T3, T2 | 5 | 0,2971 |
| 3 | Abdelmoumen | Maârif | T2, T1 | 9 | 0,2944 |
| 4 | Gare de l'Oasis | Oasis | T1 | 7 | 0,2862 |
| 5 | Place Sraghna | Derb Sultan | T2 | 6 | 0,2799 |

### Analyse de connectivité et résilience
- **Situation normale (baseline)** : 1 composante connexe couvrant 100 % des 91 stations, 29 points d'articulation critiques identifiés (principalement sur les branches périphériques).
- **Simulation de panne simultanée sur les 3 hubs les plus centraux** : Le cœur du réseau reste en 1 composante connexe avec **96,7 % de couverture** grâce aux liaisons piétonnes de proximité (`CONNECTED_TO`).

---

## 3. Analyse de performance réelle (avant / après indexation)

### MongoDB (`db.trajets.find({ligne_id: 'T1', periode: 'pointe'})`)
| Mesure | Avant index (`ligne_id`) | Après index (`ligne_id`) |
| :--- | :--- | :--- |
| Plan d'exécution | `COLLSCAN` | `FETCH -> IXSCAN` |
| Documents examinés (`totalDocsExamined`) | 900 | 150 (**-83,3 %**) |
| Documents retournés (`nReturned`) | 112 | 112 |

### Neo4j (`PROFILE MATCH (s:Station {quartier: 'Maârif'}) RETURN s.nom`)
| Mesure | Avant index (`Station.quartier`) | Après index (`Station.quartier`) |
| :--- | :--- | :--- |
| `total_db_hits` | 188 | 11 (**-94,1 %**) |
| `result_available_after_ms` | 71 ms | 46 ms |

---

## 4. État des vérifications et tests

| Vérification | Statut | Détails |
| :--- | :---: | :--- |
| Connexion MongoDB 7 | Réussi | Ping OK, 1 042 documents |
| Connexion Neo4j 5 | Réussi | Connectivité OK, 1 044 nœuds / 3 633 relations |
| Synchronisation idempotente | Réussi | 2 exécutions consécutives identiques |
| 10 requêtes MongoDB | Réussi | `reports/mongo_queries_results.json` |
| 10 requêtes Cypher | Réussi | `reports/cypher_queries_results.json` |
| 2 algorithmes NetworkX | Réussi | `reports/graph_analysis_results.json` |
| Benchmarks `explain` / `PROFILE` | Réussi | `reports/performance_results.json` |
| Suite `pytest` | Réussi | **6 passed in 41.04s** (`tests/test_connections.py`, `tests/test_data.py`) |
| Application Streamlit | Réussi | Lancée sur `http://localhost:8501` (HTTP 200) |
