# Mobilité Urbaine et Résilience du Transport à Casablanca

Projet universitaire d'architecture de données et d'analyse de graphes combinant **MongoDB 7**, **Neo4j 5 Community**, **Python 3.13**, **NetworkX** et **Streamlit**.

---

## 1. Contexte du projet
La métropole de Casablanca s'est dotée d'un réseau de transport en commun en site propre structuré autour de **4 lignes de Tramway (T1, T2, T3, T4)** et **2 lignes de Busway (BW1, BW2)**. Avec l'extension récente du réseau, l'enjeu majeur devient la compréhension de l'intermodalité, l'identification des pôles stratégiques et l'évaluation de la résilience face aux perturbations (incidents techniques, travaux, coupures électriques, affluence).

## 2. Problématique
Comment modéliser conjointement les données descriptives, géographiques et événementielles d'un réseau multimodal tout en analysant efficacement sa topologie, ses chemins alternatifs et sa vulnérabilité aux pannes ?

## 3. Objectifs
- Construire une base documentaire **MongoDB** (`mobilite_casablanca`) contenant les stations, lignes, trajets et perturbations.
- Modéliser et interroger la topologie du réseau dans une base orientée graphe **Neo4j**.
- Mettre en place une **synchronisation idempotente** Python de MongoDB vers Neo4j (`MERGE`).
- Exécuter des requêtes analytiques (agrégations MongoDB, requêtes géospatiales, requêtes Cypher).
- Appliquer des algorithmes de graphes (centralité de degré, centralité d'intermédiarité, composantes connexes et simulation de pannes).
- Fournir une application web interactive en français avec **Streamlit** et **Plotly**.

## 4. Architecture générale

```text
  [Données Réelles & Synthétiques]
                 │
                 ▼
     ┌───────────────────────┐
     │   MongoDB 7 (Source)  │  4 collections : stations, lignes, trajets, perturbations
     └───────────┬───────────┘
                 │  PyMongo + MERGE (idempotent)
                 ▼
     ┌───────────────────────┐
     │   Neo4j 5 Community   │  5 labels, 8 types de relations, contraintes & index
     └───────────┬───────────┘
                 │  Extraction graphe + Cypher
                 ▼
     ┌───────────────────────┐
     │ Python + NetworkX +   │  Centralité, résilience, benchmarks EXPLAIN/PROFILE
     │   Streamlit + Plotly  │  Tableau de bord, carte, simulateur de perturbations
     └───────────────────────┘
```

## 5. Choix technologiques (Relationnel vs Documentaire vs Graphe)
| Besoin du projet | Relationnel (SQL) | Documentaire (MongoDB) | Graphe (Neo4j) | Choix retenu |
| :--- | :--- | :--- | :--- | :--- |
| Fiches stations, coordonnées GeoJSON, équipements | Jointures multiples, support géo moins souple | Document unique avec `localisation` (`2dsphere`), tableaux `lignes`/`modes` imbriqués | Possible mais moins adapté au filtrage documentaire riche | **MongoDB** |
| Historique des trajets & perturbations | Tables normalisées rigides | Ingestion rapide, agrégations `$group`, `$unwind`, `$lookup`, `$facet` | Inutilement lourd pour du reporting tabulaire | **MongoDB** |
| Calcul d'itinéraires multi-sauts & correspondances | Jointures récursives coûteuses (`WITH RECURSIVE`) | Non natif pour la traversée de graphes | Parcours natifs sans indexation de jointure (`shortestPath`) | **Neo4j** |
| Centralité & simulation de panne | Très complexe en SQL pur | Non adapté | Structure topologique directe + analyse NetworkX | **Neo4j** |

- **Imbrication vs Référence (MongoDB)** : Les coordonnées GPS (`localisation`), équipements et listes de lignes/modes sont **imbriqués** dans `stations` pour une lecture en une seule requête. Les `trajets` et `perturbations` utilisent des **références** (`ligne_id`, `station_depart_id`, `lignes_affectees`) afin d'éviter la duplication de données volumineuses.
- **Validation `$jsonSchema`** : Appliquée en mode `strict` sur les 4 collections via `src/apply_json_schemas.py`.

## 6. Modèle documentaire (MongoDB)
Base : `mobilite_casablanca`
1. `stations` (91 documents) : `station_id`, `nom`, `quartier`, `localisation` (GeoJSON Point), `lignes`, `modes`, `correspondance`, `frequentation_estimee_jour`, `source_donnee`.
2. `lignes` (6 documents) : `ligne_id` (`T1`–`T4`, `BW1`–`BW2`), `nom`, `mode`, `longueur_km`, `stations_ordre`, `frequence_pointe_min`, `capacite_vehicule`, `source_donnee`.
3. `trajets` (900 documents) : `trajet_id`, `ligne_id`, `station_depart_id`, `station_arrivee_id`, `distance_km`, `duree_minutes`, `retard_minutes`, `passagers_estimes`, `periode`, `statut`, `source_donnee: "synthetique"`.
4. `perturbations` (45 documents) : `perturbation_id`, `titre`, `type`, `gravite`, `statut`, `lignes_affectees`, `stations_affectees`, `duree_estimee_min`, `impact_capacite_pct`, `source_donnee: "synthetique"`.

## 7. Modèle graphe (Neo4j)
- **Nœuds (1 044 au total)** : `Station` (91), `Ligne` (6), `ModeTransport` (2), `Trajet` (900), `Perturbation` (45).
- **Relations (3 633 au total)** : `NEXT_TO` (188), `CONNECTED_TO` (388), `BELONGS_TO` (100), `SERVED_BY` (100), `AFFECTS` (157), `USES_LINE` (900), `STARTS_AT` (900), `ENDS_AT` (900).

## 8. Synchronisation MongoDB → Neo4j
Le script `src/sync_mongo_neo4j.py` lit les 4 collections MongoDB via PyMongo, crée les contraintes d'unicité et les index Neo4j, puis utilise des requêtes `UNWIND ... MERGE` pour garantir l'absence de doublons lors de réexécutions successives.

## 9. Requêtes et Algorithmes
- **10 requêtes MongoDB** (`src/mongo_queries.py`, `queries/mongodb_queries.js`) : 7 pipelines d'agrégation, 1 requête géospatiale `$near`, 2 requêtes `find` triées.
- **10 requêtes Cypher** (`src/cypher_queries.py`, `queries/neo4j_queries.cypher`) : parcours de lignes, voisinage, centralité, `shortestPath`, intermodalité, connectivité globale, alternatives et vulnérabilité.
- **2 algorithmes de graphe avec NetworkX** (`src/graph_analysis.py`, Neo4j GDS n'étant pas installé dans l'image Community par défaut) :
  1. **Centralité de degré et d'intermédiarité** : identifie les nœuds pivots (`Bachkou`, `Derb Sultan`, `Abdelmoumen`, `Gare de l'Oasis`, `Place Sraghna`).
  2. **Composantes connexes et simulation de panne** : mesure l'impact de la fermeture de stations centrales sur la fragmentation du réseau et la longueur moyenne des chemins.

## 10. Limites et perspectives
- **Limites** : Les trajets, fréquentations et perturbations sont synthétiques faute de flux GTFS-RT public ouvert ; les coordonnées GPS sont interpolées le long des corridors réels.
- **Perspectives** : Intégration d'un flux GTFS officiel de Casa Transports, ajout des lignes de bus classiques Alsa, calcul d'isochrones multimodaux et prédiction des retards par apprentissage automatique.

## 11. Installation et lancement

```bash
# Activer l'environnement virtuel
source .venv/bin/activate

# 1. Générer et importer les données dans MongoDB
python -m src.import_data

# 2. Synchroniser MongoDB vers Neo4j
python -m src.sync_mongo_neo4j

# 3. Exécuter les requêtes, l'analyse de graphe et les benchmarks
python -m src.mongo_queries
python -m src.cypher_queries
python -m src.graph_analysis
python -m src.performance

# 4. Lancer les tests automatisés
pytest -v

# 5. Démarrer l'application Streamlit
streamlit run dashboard/app.py
```
