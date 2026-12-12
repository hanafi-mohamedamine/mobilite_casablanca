// Requêtes MongoDB (mongosh) - Projet Mobilité Urbaine à Casablanca
use("mobilite_casablanca");

// 1. Nombre de stations et fréquentation par mode de transport
db.stations.aggregate([
  { $unwind: "$modes" },
  { $group: { _id: "$modes", nombre_stations: { $sum: 1 }, frequentation_totale_jour: { $sum: "$frequentation_estimee_jour" } } },
  { $sort: { nombre_stations: -1 } }
]);

// 2. Nombre de lignes et longueur totale par mode
db.lignes.aggregate([
  { $group: { _id: "$mode", nombre_lignes: { $sum: 1 }, longueur_totale_km: { $sum: "$longueur_km" }, capacite_moyenne: { $avg: "$capacite_vehicule" } } },
  { $sort: { nombre_lignes: -1 } }
]);

// 3. Répartition des perturbations par gravité et statut
db.perturbations.aggregate([
  { $group: { _id: { gravite: "$gravite", statut: "$statut" }, nombre: { $sum: 1 }, duree_moyenne_min: { $avg: "$duree_estimee_min" } } },
  { $sort: { nombre: -1 } }
]);

// 4. Top 10 des stations les plus fréquentées
db.stations.find({}, { _id: 0, station_id: 1, nom: 1, quartier: 1, lignes: 1, frequentation_estimee_jour: 1 })
  .sort({ frequentation_estimee_jour: -1 })
  .limit(10);

// 5. Analyse des trajets par ligne
db.trajets.aggregate([
  { $group: { _id: "$ligne_id", nombre_trajets: { $sum: 1 }, duree_moyenne_min: { $avg: "$duree_minutes" }, distance_moyenne_km: { $avg: "$distance_km" }, passagers_moyens: { $avg: "$passagers_estimes" } } },
  { $sort: { nombre_trajets: -1 } }
]);

// 6. Stations dans un rayon de 2 km autour de Place Nations Unies
db.stations.find({
  localisation: {
    $near: {
      $geometry: { type: "Point", coordinates: [-7.6188, 33.5928] },
      $maxDistance: 2000
    }
  }
}, { _id: 0, station_id: 1, nom: 1, quartier: 1, lignes: 1 }).limit(15);

// 7. Comparaison pointe vs creuse
db.trajets.aggregate([
  { $group: { _id: { periode: "$periode", mode: "$mode" }, nombre_trajets: { $sum: 1 }, duree_moyenne_min: { $avg: "$duree_minutes" }, passagers_moyens: { $avg: "$passagers_estimes" } } },
  { $sort: { "_id.periode": 1 } }
]);

// 8. Perturbations agrégées par ligne
db.perturbations.aggregate([
  { $unwind: "$lignes_affectees" },
  { $group: { _id: "$lignes_affectees", nombre_perturbations: { $sum: 1 }, duree_totale_min: { $sum: "$duree_estimee_min" }, impact_moyen_pct: { $avg: "$impact_capacite_pct" } } },
  { $sort: { nombre_perturbations: -1 } }
]);

// 9. Pôles de correspondance multi-lignes
db.stations.find({ correspondance: true }, { _id: 0, station_id: 1, nom: 1, quartier: 1, lignes: 1, modes: 1 });

// 10. Top 12 des quartiers les mieux desservis
db.stations.aggregate([
  { $group: { _id: "$quartier", nombre_stations: { $sum: 1 } } },
  { $sort: { nombre_stations: -1 } },
  { $limit: 12 }
]);

// 11. Perturbations actives jointes aux détails des lignes ($lookup)
db.perturbations.aggregate([
  { $match: { statut: "active" } },
  { $unwind: "$lignes_affectees" },
  { $lookup: { from: "lignes", localField: "lignes_affectees", foreignField: "ligne_id", as: "details_ligne" } },
  { $unwind: "$details_ligne" },
  { $project: { _id: 0, perturbation_id: 1, titre: 1, gravite: 1, ligne_id: "$lignes_affectees", mode: "$details_ligne.mode", capacite_vehicule: "$details_ligne.capacite_vehicule" } }
]);

// 12. Synthèse multi-facettes des trajets ($facet)
db.trajets.aggregate([
  {
    $facet: {
      par_mode: [{ $group: { _id: "$mode", total: { $sum: 1 }, duree_moy: { $avg: "$duree_minutes" } } }],
      par_statut: [{ $group: { _id: "$statut", total: { $sum: 1 } } }],
      par_periode: [{ $group: { _id: "$periode", total: { $sum: 1 }, passagers_moy: { $avg: "$passagers_estimes" } } }]
    }
  }
]);
