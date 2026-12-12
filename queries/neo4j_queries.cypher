// ============================================================================
// Requêtes Cypher - Projet Mobilité Urbaine et Résilience à Casablanca
// ============================================================================

// Q1 : Afficher les stations desservies par la ligne T1
MATCH (s:Station)-[:BELONGS_TO]->(l:Ligne {ligne_id: 'T1'})
RETURN s.station_id AS station_id, s.nom AS station, s.quartier AS quartier, s.frequentation_estimee_jour AS frequentation
ORDER BY s.frequentation_estimee_jour DESC;

// Q2 : Trouver les stations directement connectées à Abdelmoumen (NEXT_TO ou CONNECTED_TO)
MATCH (s:Station {station_id: 'ST_ABDELMOUMEN'})-[r:NEXT_TO|CONNECTED_TO]->(voisin:Station)
RETURN voisin.station_id AS station_id, voisin.nom AS voisin, type(r) AS relation, r.distance_km AS distance_km
ORDER BY distance_km ASC;

// Q3 : Identifier les 15 stations les plus centrales par degré de connectivité
MATCH (s:Station)-[r:NEXT_TO|CONNECTED_TO]->(:Station)
WITH s, count(r) AS degre_sortant
MATCH (s)-[:BELONGS_TO]->(l:Ligne)
RETURN s.station_id AS station_id, s.nom AS station, s.quartier AS quartier,
       collect(DISTINCT l.ligne_id) AS lignes, degre_sortant
ORDER BY degre_sortant DESC
LIMIT 15;

// Q4 : Trouver le plus court chemin entre Gare Casa Port et Lissasfa
MATCH (start:Station {station_id: 'ST_GARE_CASA_PORT'}),
      (end:Station {station_id: 'ST_LISSASFA'}),
      p = shortestPath((start)-[:NEXT_TO|CONNECTED_TO*..40]-(end))
RETURN [n IN nodes(p) | n.nom] AS stations_chemin,
       length(p) AS nombre_sauts;

// Q5 : Identifier les stations et lignes affectées par les perturbations actives
MATCH (p:Perturbation {statut: 'active'})-[:AFFECTS]->(cible)
RETURN p.perturbation_id AS perturbation_id, p.titre AS titre, p.gravite AS gravite,
       labels(cible) AS type_cible, coalesce(cible.nom, cible.ligne_id) AS cible_nom;

// Q6 : Analyser les connexions intermodales (stations ou liaisons reliant Tramway et Busway)
MATCH (s1:Station)-[:SERVED_BY]->(:ModeTransport {nom: 'Tramway'}),
      (s2:Station)-[:SERVED_BY]->(:ModeTransport {nom: 'Busway'})
WHERE s1 = s2 OR (s1)-[:CONNECTED_TO]->(s2)
RETURN DISTINCT s1.nom AS station_tramway, s2.nom AS station_busway,
       CASE WHEN s1 = s2 THEN 'Pole_Commun' ELSE 'Proximite_Pietonne' END AS type_connexion
LIMIT 25;

// Q7 : Mesurer la connectivité globale du réseau de stations
MATCH (s:Station)
OPTIONAL MATCH (s)-[r:NEXT_TO|CONNECTED_TO]->(:Station)
WITH s, count(r) AS deg
RETURN count(s) AS total_stations,
       round(avg(deg), 2) AS degre_moyen,
       max(deg) AS degre_max,
       min(deg) AS degre_min;

// Q8 : Identifier les stations périphériques ou faiblement connectées (degré <= 2)
MATCH (s:Station)
OPTIONAL MATCH (s)-[r:NEXT_TO|CONNECTED_TO]->(:Station)
WITH s, count(r) AS deg
WHERE deg <= 2
RETURN s.station_id AS station_id, s.nom AS station, s.quartier AS quartier, deg
ORDER BY deg ASC, s.nom ASC;

// Q9 : Étudier les alternatives de trajet entre Abdelmoumen et Gare Casa Voyageurs
MATCH (a:Station {station_id: 'ST_ABDELMOUMEN'}),
      (b:Station {station_id: 'ST_GARE_CASA_VOYAGEURS'}),
      p = allShortestPaths((a)-[:NEXT_TO*1..15]->(b))
RETURN [n IN nodes(p) | n.nom] AS itineraire, length(p) AS sauts
ORDER BY sauts ASC
LIMIT 5;

// Q10 : Analyser les zones vulnérables (stations de correspondance touchées par des perturbations)
MATCH (p:Perturbation)-[:AFFECTS]->(s:Station {correspondance: true})
RETURN s.station_id AS station_id, s.nom AS station, s.quartier AS quartier,
       count(p) AS nb_perturbations, collect(DISTINCT p.gravite) AS gravites
ORDER BY nb_perturbations DESC;
