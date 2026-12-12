"""Génération des données réalistes et synthétiques du réseau de transport de Casablanca.

Les lignes et stations s'appuient sur le réseau réel Casa Tramway (T1, T2, T3, T4)
et Casa Busway (BW1, BW2). Les trajets et perturbations sont générés de manière
synthétique et explicitement identifiés via le champ `source_donnee`.
"""

from __future__ import annotations

import json
import math
import random
from datetime import datetime, timedelta, timezone
from typing import Any

from src.config import PROCESSED_DATA_DIR, RAW_DATA_DIR, ensure_directories

RANDOM_SEED = 42


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calcule la distance en kilomètres entre deux points GPS."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 3)


def _interpolate_coords(
    anchors: list[tuple[float, float]], count: int
) -> list[tuple[float, float]]:
    """Interpole `count` coordonnées GPS le long d'une polyligne d'ancrage."""
    if count <= 1:
        return [anchors[0]]
    segments = len(anchors) - 1
    coords: list[tuple[float, float]] = []
    for i in range(count):
        t_global = i / (count - 1) * segments
        seg_idx = min(int(t_global), segments - 1)
        t_local = t_global - seg_idx
        lat1, lon1 = anchors[seg_idx]
        lat2, lon2 = anchors[seg_idx + 1]
        lat = round(lat1 + (lat2 - lat1) * t_local, 6)
        lon = round(lon1 + (lon2 - lon1) * t_local, 6)
        coords.append((lat, lon))
    return coords


def build_lines_and_stations() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Construit les 6 lignes principales et les stations du réseau de Casablanca."""
    # Définition des corridors réels avec points GPS d'ancrage à Casablanca
    line_specs: list[dict[str, Any]] = [
        {
            "ligne_id": "T1",
            "nom": "Tramway T1 — Sidi Moumen ↔ Lissasfa",
            "mode": "Tramway",
            "operateur": "Casa Tramway (RATP Dev Casablanca)",
            "couleur": "#E30613",
            "longueur_km": 26.5,
            "frequence_pointe_min": 5,
            "frequence_creuse_min": 8,
            "capacite_rame": 600,
            "date_mise_en_service": "2012-12-12",
            "anchors": [
                (33.5752, -7.5150),  # Sidi Moumen
                (33.5880, -7.5650),  # Hay Mohammadi
                (33.5900, -7.5905),  # Gare Casa Voyageurs
                (33.5928, -7.6188),  # Place Nations Unies
                (33.5745, -7.6242),  # Abdelmoumen
                (33.5535, -7.6410),  # Facultés
                (33.5245, -7.6560),  # Lissasfa
            ],
            "stations": [
                ("Sidi Moumen", "Sidi Moumen"),
                ("Ennassim", "Sidi Moumen"),
                ("Moulay Rachid", "Sidi Moumen"),
                ("Forces Auxiliaires", "Sidi Moumen"),
                ("Attacharouk", "Sidi Moumen"),
                ("Okba Ibnou Nafiaa", "Sidi Moumen"),
                ("Hay Raja", "Hay Mohammadi"),
                ("Hôpital Al Mansour", "Hay Mohammadi"),
                ("Hay Mohammadi", "Hay Mohammadi"),
                ("Achouhada", "Hay Mohammadi"),
                ("Ali Yaata", "Roches Noires"),
                ("Grande Ceinture", "Roches Noires"),
                ("Bahmad", "Roches Noires"),
                ("Gare Casa Voyageurs", "Belvédère"),
                ("Place Al Yassir", "Belvédère"),
                ("La Résistance", "Centre-Ville"),
                ("Mohammed Diouri", "Centre-Ville"),
                ("Marché Central", "Centre-Ville"),
                ("Place Nations Unies", "Centre-Ville"),
                ("Place Mohammed V", "Centre-Ville"),
                ("Hassan II", "Gauthier"),
                ("Les Hôpitaux", "Quartier des Hôpitaux"),
                ("Faculté de Médecine", "Quartier des Hôpitaux"),
                ("Abdelmoumen", "Maârif"),
                ("Bachkou", "Oasis"),
                ("Mekka", "Oasis"),
                ("Gare de l'Oasis", "Oasis"),
                ("Panoramique", "Californie"),
                ("Technopark", "Sidi Maârouf"),
                ("Zénith", "Sidi Maârouf"),
                ("Cité de l'Air", "Sidi Maârouf"),
                ("Facultés", "Sidi Maârouf"),
                ("Université Hassan II", "Lissasfa"),
                ("Lissasfa", "Lissasfa"),
            ],
        },
        {
            "ligne_id": "T2",
            "nom": "Tramway T2 — Ain Diab Plage ↔ Sidi Bernoussi",
            "mode": "Tramway",
            "operateur": "Casa Tramway (RATP Dev Casablanca)",
            "couleur": "#0085C7",
            "longueur_km": 22.5,
            "frequence_pointe_min": 6,
            "frequence_creuse_min": 9,
            "capacite_rame": 600,
            "date_mise_en_service": "2019-01-23",
            "anchors": [
                (33.5975, -7.6745),  # Ain Diab Plage
                (33.5835, -7.6580),  # Anfa
                (33.5745, -7.6242),  # Abdelmoumen
                (33.5715, -7.5960),  # Derb Sultan
                (33.5840, -7.5680),  # Hay Mohammadi
                (33.6130, -7.5030),  # Sidi Bernoussi
            ],
            "stations": [
                ("Ain Diab Plage", "Ain Diab"),
                ("Syndicat", "Ain Diab"),
                ("Lido", "Ain Diab"),
                ("Littoral", "Ain Diab"),
                ("Hay Hassani", "Hay Hassani"),
                ("Sidi Abderrahmane", "Hay Hassani"),
                ("Place Financière", "Anfa"),
                ("Anfa Park", "Anfa"),
                ("Cité de la Culture", "Anfa"),
                ("Bd Ghandi", "Maârif"),
                ("Riviera", "Maârif"),
                ("Beauséjour", "Maârif"),
                ("Anoual", "Maârif"),
                ("Abdelmoumen", "Maârif"),
                ("El Fida", "Mers Sultan"),
                ("Derb Sultan", "Derb Sultan"),
                ("Place Sraghna", "Derb Sultan"),
                ("Hôpital Mohammed V", "Hay Mohammadi"),
                ("Carrières Centrales", "Hay Mohammadi"),
                ("Préfecture Ain Sebaa", "Ain Sebaa"),
                ("Ain Sebaa", "Ain Sebaa"),
                ("Aéropole", "Sidi Bernoussi"),
                ("Sidi Bernoussi", "Sidi Bernoussi"),
            ],
        },
        {
            "ligne_id": "T3",
            "nom": "Tramway T3 — Gare Casa Port ↔ Hay El Wahda",
            "mode": "Tramway",
            "operateur": "Casa Tramway (RATP Dev Casablanca)",
            "couleur": "#F39200",
            "longueur_km": 14.0,
            "frequence_pointe_min": 7,
            "frequence_creuse_min": 10,
            "capacite_rame": 600,
            "date_mise_en_service": "2024-09-23",
            "anchors": [
                (33.5998, -7.6128),  # Gare Casa Port
                (33.5928, -7.6188),  # Place Nations Unies
                (33.5715, -7.5960),  # Derb Sultan
                (33.5585, -7.5710),  # Sbata
                (33.5430, -7.5420),  # Hay El Wahda
            ],
            "stations": [
                ("Gare Casa Port", "Centre-Ville"),
                ("Place Nations Unies", "Centre-Ville"),
                ("Place de la Victoire", "Mers Sultan"),
                ("Bd Mohammed VI", "Mers Sultan"),
                ("Derb Sultan", "Derb Sultan"),
                ("Oulad Ziane", "Derb Sultan"),
                ("Garage Allal", "Ben M'Sick"),
                ("Idrissia", "Ben M'Sick"),
                ("Ben M'Sick", "Ben M'Sick"),
                ("Sbata", "Sbata"),
                ("Boulevard Al Qods", "Sbata"),
                ("Hay Salama", "Moulay Rachid"),
                ("Hay El Wahda", "Moulay Rachid"),
            ],
        },
        {
            "ligne_id": "T4",
            "nom": "Tramway T4 — Parc Ligue Arabe ↔ Mohammed Erradi",
            "mode": "Tramway",
            "operateur": "Casa Tramway (RATP Dev Casablanca)",
            "couleur": "#7AB800",
            "longueur_km": 12.5,
            "frequence_pointe_min": 7,
            "frequence_creuse_min": 10,
            "capacite_rame": 600,
            "date_mise_en_service": "2024-09-23",
            "anchors": [
                (33.5865, -7.6255),  # Parc Ligue Arabe
                (33.5900, -7.5905),  # Gare Casa Voyageurs
                (33.5760, -7.5650),  # Ibn Tachfine
                (33.5620, -7.5450),  # Hay Moulay Rachid
                (33.5510, -7.5280),  # Mohammed Erradi
            ],
            "stations": [
                ("Parc de la Ligue Arabe", "Centre-Ville"),
                ("Mers Sultan", "Mers Sultan"),
                ("Place de la Victoire", "Mers Sultan"),
                ("Gare Casa Voyageurs", "Belvédère"),
                ("Ibn Tachfine", "Roches Noires"),
                ("Ouled Ziane Est", "Ben M'Sick"),
                ("Al Falah", "Moulay Rachid"),
                ("Hay Moulay Rachid", "Moulay Rachid"),
                ("Campus Moulay Rachid", "Moulay Rachid"),
                ("Mohammed Erradi", "Moulay Rachid"),
            ],
        },
        {
            "ligne_id": "BW1",
            "nom": "Busway BW1 — Omar Al Khiam ↔ Salmia",
            "mode": "Busway",
            "operateur": "Casa Busway",
            "couleur": "#8B2F8B",
            "longueur_km": 12.5,
            "frequence_pointe_min": 6,
            "frequence_creuse_min": 10,
            "capacite_rame": 160,
            "date_mise_en_service": "2024-03-01",
            "anchors": [
                (33.5610, -7.6380),  # Omar Al Khiam
                (33.5490, -7.6190),  # Californie
                (33.5390, -7.5950),  # Sidi Othmane
                (33.5280, -7.5680),  # Salmia
            ],
            "stations": [
                ("Omar Al Khiam", "Beauséjour"),
                ("Cité de l'Air", "Sidi Maârouf"),
                ("Laymoune", "Hay Hassani"),
                ("Al Qods", "Ain Chock"),
                ("Californie", "Californie"),
                ("Taddart", "Ain Chock"),
                ("Ain Chock", "Ain Chock"),
                ("Sidi Othmane", "Sidi Othmane"),
                ("Al Azhar", "Sidi Othmane"),
                ("Salmia 1", "Salmia"),
                ("Salmia 2", "Salmia"),
            ],
        },
        {
            "ligne_id": "BW2",
            "nom": "Busway BW2 — Errahma ↔ Oulad Azzouz / Sidi Maârouf",
            "mode": "Busway",
            "operateur": "Casa Busway",
            "couleur": "#00A19A",
            "longueur_km": 12.0,
            "frequence_pointe_min": 6,
            "frequence_creuse_min": 10,
            "capacite_rame": 160,
            "date_mise_en_service": "2024-03-01",
            "anchors": [
                (33.5410, -7.6980),  # Errahma
                (33.5540, -7.6690),  # Hay Hassani
                (33.5610, -7.6380),  # Omar Al Khiam
                (33.5290, -7.6480),  # Sidi Maârouf
            ],
            "stations": [
                ("Errahma Centre", "Errahma"),
                ("Errahma Sud", "Errahma"),
                ("Dar Bouazza Carrefour", "Errahma"),
                ("Oulfa", "Hay Hassani"),
                ("Hay Hassani", "Hay Hassani"),
                ("El Hajeb", "Hay Hassani"),
                ("Omar Al Khiam", "Beauséjour"),
                ("Sidi Maârouf", "Sidi Maârouf"),
                ("Lissasfa", "Lissasfa"),
            ],
        },
    ]

    # Construction des stations uniques (fusion des pôles de correspondance)
    stations_map: dict[str, dict[str, Any]] = {}
    lignes_docs: list[dict[str, Any]] = []

    def slugify(name: str) -> str:
        clean = (
            name.lower()
            .replace("é", "e")
            .replace("è", "e")
            .replace("ê", "e")
            .replace("à", "a")
            .replace("â", "a")
            .replace("î", "i")
            .replace("ô", "o")
            .replace("û", "u")
            .replace("'", "_")
            .replace(" ", "_")
            .replace("-", "_")
        )
        return "".join(ch for ch in clean if ch.isalnum() or ch == "_")

    for spec in line_specs:
        station_list = spec["stations"]
        coords = _interpolate_coords(spec["anchors"], len(station_list))
        ordered_station_ids: list[str] = []

        for idx, ((st_name, quartier), (lat, lon)) in enumerate(
            zip(station_list, coords)
        ):
            st_id = f"ST_{slugify(st_name).upper()}"
            ordered_station_ids.append(st_id)

            if st_id not in stations_map:
                stations_map[st_id] = {
                    "station_id": st_id,
                    "nom": st_name,
                    "quartier": quartier,
                    "ville": "Casablanca",
                    "localisation": {
                        "type": "Point",
                        "coordinates": [lon, lat],
                    },
                    "latitude": lat,
                    "longitude": lon,
                    "lignes": [spec["ligne_id"]],
                    "modes": [spec["mode"]],
                    "correspondance": False,
                    "accessibilite_pmr": True,
                    "equipements": ["abribus", "distributeur_billets", "affichage_temps_reel"],
                    "frequentation_estimee_jour": 0,
                    "source_donnee": "reelle_casatramway_casabusway_coords_approx",
                }
            else:
                existing = stations_map[st_id]
                if spec["ligne_id"] not in existing["lignes"]:
                    existing["lignes"].append(spec["ligne_id"])
                if spec["mode"] not in existing["modes"]:
                    existing["modes"].append(spec["mode"])
                existing["correspondance"] = len(existing["lignes"]) > 1

        lignes_docs.append(
            {
                "ligne_id": spec["ligne_id"],
                "nom": spec["nom"],
                "mode": spec["mode"],
                "operateur": spec["operateur"],
                "couleur": spec["couleur"],
                "longueur_km": spec["longueur_km"],
                "nombre_stations": len(ordered_station_ids),
                "stations_ordre": ordered_station_ids,
                "frequence_pointe_min": spec["frequence_pointe_min"],
                "frequence_creuse_min": spec["frequence_creuse_min"],
                "capacite_vehicule": spec["capacite_rame"],
                "date_mise_en_service": spec["date_mise_en_service"],
                "source_donnee": "reelle_casatramway_casabusway",
            }
        )

    # Estimer la fréquentation journalière de façon cohérente (correspondances + centre-ville)
    rng = random.Random(RANDOM_SEED)
    for st in stations_map.values():
        base = 4200 if "Tramway" in st["modes"] else 2600
        if st["correspondance"]:
            base += 5500 * (len(st["lignes"]) - 1)
        if st["quartier"] in {"Centre-Ville", "Belvédère", "Maârif", "Derb Sultan"}:
            base += 2800
        st["frequentation_estimee_jour"] = base + rng.randint(-600, 1200)

    return lignes_docs, list(stations_map.values())


def build_trajets(
    lignes: list[dict[str, Any]],
    stations_by_id: dict[str, dict[str, Any]],
    target_count: int = 900,
) -> list[dict[str, Any]]:
    """Génère des trajets synthétiques réalistes sur l'ensemble des lignes."""
    rng = random.Random(RANDOM_SEED)
    trajets: list[dict[str, Any]] = []
    base_date = datetime(2026, 12, 1, 6, 0, tzinfo=timezone.utc)

    for i in range(target_count):
        ligne = lignes[i % len(lignes)]
        st_ids = ligne["stations_ordre"]
        idx_a, idx_b = sorted(rng.sample(range(len(st_ids)), 2))
        if rng.random() < 0.5:
            dep_id, arr_id = st_ids[idx_a], st_ids[idx_b]
            segment = st_ids[idx_a : idx_b + 1]
        else:
            dep_id, arr_id = st_ids[idx_b], st_ids[idx_a]
            segment = list(reversed(st_ids[idx_a : idx_b + 1]))

        # Distance cumulée réelle entre les stations du segment
        dist_km = 0.0
        for s1, s2 in zip(segment[:-1], segment[1:]):
            p1, p2 = stations_by_id[s1], stations_by_id[s2]
            dist_km += haversine_km(
                p1["latitude"], p1["longitude"], p2["latitude"], p2["longitude"]
            )
        dist_km = round(max(dist_km, 0.6), 2)

        speed_kmh = 19.5 if ligne["mode"] == "Tramway" else 21.0
        duree_min = max(3, int(round((dist_km / speed_kmh) * 60 + len(segment) * 0.6)))

        day_offset = rng.randint(0, 10)
        hour = rng.choices(
            [7, 8, 9, 12, 13, 17, 18, 19, 21],
            weights=[12, 18, 12, 10, 10, 15, 18, 12, 5],
        )[0]
        minute = rng.randint(0, 59)
        dt_depart = base_date + timedelta(days=day_offset, hours=hour - 6, minutes=minute)

        statut = rng.choices(
            ["termine", "en_cours", "retarde"],
            weights=[82, 10, 8],
        )[0]
        retard_min = rng.randint(3, 14) if statut == "retarde" else 0

        trajets.append(
            {
                "trajet_id": f"TRJ_{i + 1:04d}",
                "ligne_id": ligne["ligne_id"],
                "mode": ligne["mode"],
                "station_depart_id": dep_id,
                "station_arrivee_id": arr_id,
                "nombre_arrets": len(segment),
                "distance_km": dist_km,
                "duree_minutes": duree_min + retard_min,
                "retard_minutes": retard_min,
                "passagers_estimes": rng.randint(35, ligne["capacite_vehicule"]),
                "date_depart": dt_depart.isoformat(),
                "periode": "pointe" if hour in {7, 8, 9, 17, 18, 19} else "creuse",
                "statut": statut,
                "source_donnee": "synthetique",
            }
        )

    return trajets


def build_perturbations(
    lignes: list[dict[str, Any]],
    stations: list[dict[str, Any]],
    count: int = 45,
) -> list[dict[str, Any]]:
    """Génère des scénarios synthétiques de perturbations pour l'analyse de résilience."""
    rng = random.Random(RANDOM_SEED + 1)
    types = [
        ("Incident technique rame", "haute"),
        ("Travaux de voirie", "moyenne"),
        ("Affluence exceptionnelle", "moyenne"),
        ("Coupure d'alimentation électrique", "critique"),
        ("Condition météorologique dégradée", "faible"),
        ("Incident voyageur", "moyenne"),
        ("Accident tiers sur plateforme", "haute"),
    ]
    base_date = datetime(2026, 12, 1, 7, 0, tzinfo=timezone.utc)
    perturbations: list[dict[str, Any]] = []

    for i in range(count):
        ligne = lignes[i % len(lignes)]
        st_pool = [s for s in stations if ligne["ligne_id"] in s["lignes"]]
        nb_affected = rng.randint(1, min(4, len(st_pool)))
        affected_stations = rng.sample(st_pool, nb_affected)
        p_type, gravite = rng.choice(types)
        dt_debut = base_date + timedelta(
            days=rng.randint(0, 11), hours=rng.randint(0, 14)
        )
        duree_min = rng.randint(15, 180)
        statut = "active" if i < 8 else "resolue"

        perturbations.append(
            {
                "perturbation_id": f"PRT_{i + 1:03d}",
                "titre": f"{p_type} — {ligne['ligne_id']}",
                "type": p_type,
                "gravite": gravite,
                "statut": statut,
                "lignes_affectees": [ligne["ligne_id"]],
                "stations_affectees": [s["station_id"] for s in affected_stations],
                "date_debut": dt_debut.isoformat(),
                "duree_estimee_min": duree_min,
                "impact_capacite_pct": rng.choice([25, 40, 60, 80, 100]),
                "source_donnee": "synthetique",
            }
        )

    return perturbations


def generate_all_datasets() -> dict[str, list[dict[str, Any]]]:
    """Génère et sauvegarde les jeux de données dans data/raw et data/processed."""
    ensure_directories()
    lignes, stations = build_lines_and_stations()
    stations_by_id = {s["station_id"]: s for s in stations}
    trajets = build_trajets(lignes, stations_by_id, target_count=900)
    perturbations = build_perturbations(lignes, stations, count=45)

    datasets = {
        "lignes": lignes,
        "stations": stations,
        "trajets": trajets,
        "perturbations": perturbations,
    }

    for name, records in datasets.items():
        raw_path = RAW_DATA_DIR / f"{name}.json"
        proc_path = PROCESSED_DATA_DIR / f"{name}.json"
        payload = json.dumps(records, ensure_ascii=False, indent=2)
        raw_path.write_text(payload, encoding="utf-8")
        proc_path.write_text(payload, encoding="utf-8")

    return datasets


if __name__ == "__main__":
    data = generate_all_datasets()
    total = sum(len(v) for v in data.values())
    print("Jeux de données générés :")
    for k, v in data.items():
        print(f"  - {k}: {len(v)} documents")
    print(f"Total : {total} documents")
