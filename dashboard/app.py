"""Application web de recherche d'itinéraires à Casablanca — MongoDB + Neo4j + Python."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.cypher_queries import run_all_cypher_queries
from src.graph_analysis import (
    analyze_connectivity_and_resilience,
    compute_centrality_metrics,
    load_station_graph_from_neo4j,
)
from src.mongo_connection import get_collection_counts, get_mongo_client
from src.mongo_queries import run_all_mongo_queries
from src.neo4j_connection import get_graph_counts
from src.perturbations_service import (
    add_perturbation,
    delete_perturbation,
    resolve_perturbation,
    update_perturbation,
)
from src.route_planner import find_routes
from src.stations_service import add_station, delete_station, update_station

st.set_page_config(
    page_title="Mobilité Casablanca — Recherche d'itinéraires",
    page_icon="🚊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Style CSS inspiré de l'identité visuelle Casa Tramway / Casa Busway
st.markdown(
    """
    <style>
    .hero-box {
        background: linear-gradient(135deg, #0F172A 0%, #1E293B 60%, #E30613 140%);
        color: #FFFFFF;
        padding: 1.5rem 1.8rem;
        border-radius: 14px;
        margin-bottom: 1.2rem;
    }
    .hero-title {
        font-size: 2rem;
        font-weight: 800;
        margin: 0 0 0.35rem 0;
    }
    .hero-sub {
        font-size: 1rem;
        color: #E2E8F0;
        margin: 0;
    }
    .line-badge {
        display: inline-block;
        padding: 0.2rem 0.65rem;
        border-radius: 999px;
        color: #FFFFFF;
        font-weight: 700;
        font-size: 0.85rem;
        margin-right: 0.35rem;
    }
    .step-card {
        border-left: 5px solid #0085C7;
        background-color: #F8FAFC;
        padding: 0.85rem 1rem;
        border-radius: 0 10px 10px 0;
        margin-bottom: 0.7rem;
        color: #0F172A;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(ttl=120)
def load_base_data() -> dict:
    """Charge les collections MongoDB et les compteurs Neo4j."""
    client = get_mongo_client()
    try:
        db = client["mobilite_casablanca"]
        stations = list(db.stations.find({}, {"_id": 0}).sort("nom", 1))
        lignes = list(db.lignes.find({}, {"_id": 0}).sort("ligne_id", 1))
        trajets = list(db.trajets.find({}, {"_id": 0}))
        perturbations = list(db.perturbations.find({}, {"_id": 0}))
    finally:
        client.close()

    return {
        "stations": stations,
        "lignes": lignes,
        "trajets": trajets,
        "perturbations": perturbations,
        "mongo_counts": get_collection_counts(),
        "neo4j_counts": get_graph_counts(),
    }


@st.cache_resource
def load_graph():
    """Charge le graphe des stations extrait de Neo4j pour les analyses de résilience."""
    return load_station_graph_from_neo4j()


@st.cache_data(ttl=120)
def get_cached_mongo_queries() -> dict:
    """Met en cache les résultats des analyses d'exploitation."""
    return run_all_mongo_queries()


@st.cache_data(ttl=120)
def get_cached_cypher_queries() -> dict:
    """Met en cache les résultats des analyses de topologie."""
    return run_all_cypher_queries()


@st.cache_data(ttl=120)
def get_cached_centrality() -> list[dict]:
    """Met en cache le calcul des pôles stratégiques."""
    return compute_centrality_metrics(load_graph())


@st.cache_data(ttl=120)
def get_cached_routes(dep_id: str, arr_id: str) -> dict:
    """Met en cache les itinéraires calculés pour une réponse instantanée."""
    return find_routes(dep_id, arr_id)


def render_route_map(route: dict) -> go.Figure:
    """Construit une carte interactive Plotly du trajet recommandé."""
    fig = go.Figure()

    for seg in route["segments"]:
        seg_stations = [
            st_obj
            for st_obj in route["stations"]
            if st_obj["nom"] in seg["stations"]
        ]
        # Conserver l'ordre exact le long du segment
        st_by_name = {s["nom"]: s for s in route["stations"]}
        ordered_seg = [st_by_name[name] for name in seg["stations"] if name in st_by_name]
        if not ordered_seg:
            ordered_seg = seg_stations

        fig.add_trace(
            go.Scattermap(
                lat=[s["latitude"] for s in ordered_seg],
                lon=[s["longitude"] for s in ordered_seg],
                mode="lines+markers",
                line={"width": 5, "color": seg["couleur"]},
                marker={"size": 10, "color": seg["couleur"]},
                text=[f"{s['nom']} ({seg['ligne_id']})" for s in ordered_seg],
                hoverinfo="text",
                name=f"{seg['ligne_id']} ({seg['depart']} → {seg['arrivee']})",
            )
        )

    # Marqueurs Départ et Arrivée
    dep, arr = route["depart"], route["arrivee"]
    fig.add_trace(
        go.Scattermap(
            lat=[dep["latitude"], arr["latitude"]],
            lon=[dep["longitude"], arr["longitude"]],
            mode="markers+text",
            marker={"size": 16, "color": ["#16A34A", "#DC2626"]},
            text=[f"Départ : {dep['nom']}", f"Arrivée : {arr['nom']}"],
            textposition="top center",
            name="Départ / Arrivée",
        )
    )

    center_lat = sum(s["latitude"] for s in route["stations"]) / len(route["stations"])
    center_lon = sum(s["longitude"] for s in route["stations"]) / len(route["stations"])
    fig.update_layout(
        map={"style": "open-street-map", "center": {"lat": center_lat, "lon": center_lon}, "zoom": 11.7},
        margin={"l": 0, "r": 0, "t": 10, "b": 0},
        height=460,
        legend={"orientation": "h", "yanchor": "bottom", "y": 0.01, "x": 0.01},
    )
    return fig


def render_route_details(route: dict, title_prefix: str = "Itinéraire recommandé") -> None:
    """Affiche le détail complet d'un itinéraire."""
    st.subheader(f"{title_prefix} : {route['depart']['nom']} → {route['arrivee']['nom']}")

    badges_html = " ".join(
        f"<span class='line-badge' style='background:{next((s['couleur'] for s in route['segments'] if s['ligne_id']==lid), '#334155')}'>{lid}</span>"
        for lid in route["lignes_utilisees"]
    )
    st.markdown(f"**Lignes à utiliser :** {badges_html}", unsafe_allow_html=True)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Distance estimée", f"{route['distance_totale_km']} km")
    k2.metric(
        "Durée estimée",
        f"{route['duree_estimee_min']} min" if route["duree_estimee_min"] is not None else "Non calculable",
    )
    k3.metric("Changements", route["nombre_changements"])
    k4.metric("Arrêts", route["nombre_arrets"])

    if route["perturbations_actives"]:
        for p in route["perturbations_actives"]:
            st.warning(
                f"⚠️ **Perturbation active** sur {', '.join(p['lignes_affectees'])} : "
                f"{p['titre']} (gravité : {p['gravite']}, impact capacité : {p['impact_capacite_pct']} %)"
            )

    col_steps, col_map = st.columns([1.05, 1.25])
    with col_steps:
        st.markdown("#### Feuille de route")
        for seg in route["segments"]:
            temps_txt = f"~{seg['temps_min']} min" if seg["temps_min"] is not None else "durée non disponible"
            if seg["type"] == "transit":
                st.markdown(
                    f"""
                    <div class="step-card" style="border-left-color:{seg['couleur']};">
                        <span class="line-badge" style="background:{seg['couleur']};">{seg['ligne_id']}</span>
                        <strong>{seg['mode']}</strong> — {seg['depart']} → {seg['arrivee']}<br/>
                        <small>{seg['arrets']} arrêt(s) • {seg['distance_km']} km • {temps_txt}</small>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    f"""
                    <div class="step-card" style="border-left-color:#64748B;">
                        <span class="line-badge" style="background:#64748B;">Marche</span>
                        <strong>Correspondance piétonne</strong> — {seg['depart']} → {seg['arrivee']}<br/>
                        <small>{seg['distance_km']} km • {temps_txt}</small>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        if route["correspondances"]:
            st.markdown("**Correspondances nécessaires :**")
            for corr in route["correspondances"]:
                st.markdown(
                    f"- **{corr['station']}** : `{corr['de_ligne']}` → `{corr['vers_ligne']}` ({corr['type']})"
                )

        if route["stations_intermediaires"]:
            with st.expander(f"Voir les {len(route['stations_intermediaires'])} stations intermédiaires"):
                st.write(" → ".join(route["stations_intermediaires"]))

    with col_map:
        st.plotly_chart(render_route_map(route), use_container_width=True)


data = load_base_data()
df_stations = pd.DataFrame(data["stations"])
df_lignes = pd.DataFrame(data["lignes"])
df_trajets = pd.DataFrame(data["trajets"])
df_perturbations = pd.DataFrame(data["perturbations"])

# Barre latérale façon menu de site web moderne (sans boutons radio)
MENU_ITEMS = [
    ("🏠 Accueil & Itinéraires", "🔍 Accueil et recherche d'itinéraire"),
    ("🗺️ Carte du réseau", "🗺️ Carte du réseau"),
    ("🚉 Stations et lignes", "🚉 Informations stations et lignes"),
    ("⚠️ Perturbations & Résilience", "⚠️ Perturbations et résilience"),
    ("📊 Statistiques & Analyses", "📊 Statistiques et analyses du réseau"),
    ("ℹ️ À propos du service", "📘 À propos du service"),
]

if "active_page" not in st.session_state:
    st.session_state["active_page"] = MENU_ITEMS[0][1]

st.sidebar.title("🚊 Mobilité Casablanca")
st.sidebar.caption("Réseau Casa Tramway & Casa Busway")
st.sidebar.markdown("---")

for label, page_key in MENU_ITEMS:
    is_active = st.session_state["active_page"] == page_key
    if st.sidebar.button(
        label,
        key=f"nav_{page_key}",
        use_container_width=True,
        type="primary" if is_active else "secondary",
    ):
        st.session_state["active_page"] = page_key
        st.rerun()

page = st.session_state["active_page"]
st.sidebar.markdown("---")
st.sidebar.caption(
    f"Réseau actif : {data['mongo_counts']['stations']} stations • "
    f"{data['mongo_counts']['lignes']} lignes • "
    f"{len(df_perturbations[df_perturbations['statut'] == 'active'])} alerte(s) en cours"
)


# ============================================================================
# 1. ACCUEIL ET RECHERCHE D'ITINÉRAIRE (PAGE PRINCIPALE)
# ============================================================================
if page == "🔍 Accueil et recherche d'itinéraire":
    st.markdown(
        """
        <div class="hero-box">
            <div class="hero-title">🚊 Mobilité Casablanca</div>
            <p class="hero-sub">
                Trouvez votre itinéraire optimal sur le réseau Casa Tramway (T1, T2, T3, T4)
                et Casa Busway (BW1, BW2).
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    station_labels = {
        f"{s['nom']} — {s['quartier']} ({', '.join(s['lignes'])})": s["station_id"]
        for s in data["stations"]
    }
    labels_list = list(station_labels.keys())

    default_dep_idx = next(
        (i for i, lbl in enumerate(labels_list) if "Sidi Maârouf" in lbl), 0
    )
    default_arr_idx = next(
        (i for i, lbl in enumerate(labels_list) if "Gare Casa Voyageurs" in lbl), 1
    )

    with st.form("route_search_form"):
        c_dep, c_arr, c_btn = st.columns([1.4, 1.4, 0.9])
        with c_dep:
            dep_label = st.selectbox(
                "Station de départ",
                options=labels_list,
                index=default_dep_idx,
            )
        with c_arr:
            arr_label = st.selectbox(
                "Station de destination",
                options=labels_list,
                index=default_arr_idx,
            )
        with c_btn:
            st.markdown("<br/>", unsafe_allow_html=True)
            submitted = st.form_submit_button(
                "Rechercher mon itinéraire",
                type="primary",
                use_container_width=True,
            )

    if submitted or "last_search" not in st.session_state:
        st.session_state["last_search"] = (
            station_labels[dep_label],
            station_labels[arr_label],
        )

    dep_id, arr_id = st.session_state["last_search"]
    search_result = get_cached_routes(dep_id, arr_id)

    if not search_result["found"]:
        st.error(search_result["message"])
    else:
        routes = search_result["routes"]
        render_route_details(routes[0], title_prefix="Meilleur itinéraire")

        if len(routes) > 1:
            st.markdown("---")
            st.subheader("Autres itinéraires possibles")
            for idx, alt in enumerate(routes[1:], start=2):
                dur = f"{alt['duree_estimee_min']} min" if alt["duree_estimee_min"] is not None else "N/A"
                with st.expander(
                    f"Option {idx} : {' → '.join(alt['lignes_utilisees'])} "
                    f"({alt['nombre_changements']} changement(s), {alt['distance_totale_km']} km, ~{dur})"
                ):
                    render_route_details(alt, title_prefix=f"Option {idx}")

    st.caption(
        "ℹ️ Les durées sont estimées à partir des vitesses commerciales moyennes du réseau "
        "et des correspondances piétonnes. Les coordonnées GPS des stations sont approximatives le long des corridors officiels."
    )


# ============================================================================
# 2. CARTE DU RÉSEAU
# ============================================================================
elif page == "🗺️ Carte du réseau":
    st.title("🗺️ Carte du réseau Casa Tramway & Casa Busway")

    mode_filtre = st.selectbox(
        "Filtrer par mode de transport",
        ["Tous", "Tramway", "Busway", "Intermodal (Tramway + Busway)"],
    )

    df_map = df_stations.copy()
    df_map["mode_principal"] = df_map["modes"].apply(
        lambda m: "Intermodal" if len(m) > 1 else m[0]
    )
    df_map["lignes_str"] = df_map["lignes"].apply(lambda l: ", ".join(l))

    if mode_filtre == "Tramway":
        df_map = df_map[df_map["modes"].apply(lambda m: "Tramway" in m)]
    elif mode_filtre == "Busway":
        df_map = df_map[df_map["modes"].apply(lambda m: "Busway" in m)]
    elif mode_filtre == "Intermodal (Tramway + Busway)":
        df_map = df_map[df_map["mode_principal"] == "Intermodal"]

    fig_map = px.scatter_map(
        df_map,
        lat="latitude",
        lon="longitude",
        color="mode_principal",
        size="frequentation_estimee_jour",
        hover_name="nom",
        hover_data={
            "quartier": True,
            "lignes_str": True,
            "frequentation_estimee_jour": True,
            "latitude": False,
            "longitude": False,
        },
        zoom=11.3,
        center={"lat": 33.5731, "lon": -7.6000},
        map_style="open-street-map",
        height=600,
    )
    st.plotly_chart(fig_map, use_container_width=True)


# ============================================================================
# 3. INFORMATIONS SUR LES STATIONS ET LES LIGNES
# ============================================================================
elif page == "🚉 Informations stations et lignes":
    st.title("🚉 Stations et lignes du réseau")

    tab_lignes, tab_stations = st.tabs(["Lignes (6)", f"Stations ({len(df_stations)})"])
    with tab_lignes:
        st.dataframe(
            df_lignes[
                [
                    "ligne_id",
                    "nom",
                    "mode",
                    "operateur",
                    "longueur_km",
                    "nombre_stations",
                    "frequence_pointe_min",
                    "frequence_creuse_min",
                    "capacite_vehicule",
                    "source_donnee",
                ]
            ],
            use_container_width=True,
        )

    with tab_stations:
        filtre_quartier = st.selectbox(
            "Filtrer par quartier",
            ["Tous"] + sorted(df_stations["quartier"].unique().tolist()),
        )
        df_view = df_stations.copy()
        df_view["lignes_str"] = df_view["lignes"].apply(lambda x: ", ".join(x))
        df_view["modes_str"] = df_view["modes"].apply(lambda x: ", ".join(x))
        if filtre_quartier != "Tous":
            df_view = df_view[df_view["quartier"] == filtre_quartier]
        st.dataframe(
            df_view[
                [
                    "station_id",
                    "nom",
                    "quartier",
                    "lignes_str",
                    "modes_str",
                    "correspondance",
                    "accessibilite_pmr",
                    "frequentation_estimee_jour",
                ]
            ],
            use_container_width=True,
        )

        st.markdown("---")
        st.markdown("#### 🛠️ Gérer une station existante")
        all_ligne_ids = [l["ligne_id"] for l in data["lignes"]]
        st_choices = {
            f"{row['nom']} — {row['quartier']} ({row['station_id']})": row["station_id"]
            for _, row in df_stations.sort_values("nom").iterrows()
        }
        c_st_sel, c_st_del = st.columns([3, 1])
        with c_st_sel:
            sel_st_lbl = st.selectbox(
                "Sélectionner une station :",
                options=list(st_choices.keys()),
                key="manage_station_select",
            )
            sel_st_id = st_choices[sel_st_lbl]
        with c_st_del:
            st.markdown("<br/>", unsafe_allow_html=True)
            if st.button("🗑️ Supprimer la station", use_container_width=True):
                delete_station(sel_st_id)
                st.cache_data.clear()
                st.cache_resource.clear()
                st.success(f"Station {sel_st_id} supprimée.")
                st.rerun()

        current_st = df_stations[df_stations["station_id"] == sel_st_id].iloc[0]
        with st.expander(f"✏️ Modifier la station {current_st['nom']}"):
            with st.form(f"edit_station_form_{sel_st_id}"):
                es1, es2 = st.columns(2)
                with es1:
                    es_nom = st.text_input("Nom de la station", value=str(current_st["nom"]))
                    es_quartier = st.text_input("Quartier", value=str(current_st["quartier"]))
                    es_lignes = st.multiselect(
                        "Ligne(s)",
                        options=all_ligne_ids,
                        default=[l for l in current_st["lignes"] if l in all_ligne_ids],
                    )
                with es2:
                    es_lat = st.number_input("Latitude", value=float(current_st["latitude"]), format="%.6f")
                    es_lon = st.number_input("Longitude", value=float(current_st["longitude"]), format="%.6f")
                    es_freq = st.number_input(
                        "Fréquentation estimée / jour",
                        min_value=0,
                        max_value=100000,
                        value=int(current_st["frequentation_estimee_jour"]),
                        step=100,
                    )
                    es_pmr = st.checkbox("Accessibilité PMR", value=bool(current_st["accessibilite_pmr"]))
                if st.form_submit_button("💾 Enregistrer les modifications", type="primary"):
                    if not es_nom.strip() or not es_quartier.strip() or not es_lignes:
                        st.error("Veuillez renseigner le nom, le quartier et au moins une ligne.")
                    else:
                        update_station(
                            station_id=sel_st_id,
                            nom=es_nom,
                            quartier=es_quartier,
                            latitude=float(es_lat),
                            longitude=float(es_lon),
                            lignes=es_lignes,
                            accessibilite_pmr=es_pmr,
                            frequentation_estimee_jour=int(es_freq),
                        )
                        st.cache_data.clear()
                        st.cache_resource.clear()
                        st.success(f"Station {es_nom} mise à jour.")
                        st.rerun()

        st.markdown("---")
        st.markdown("#### ➕ Ajouter une nouvelle station")
        with st.form("add_station_form"):
            as1, as2 = st.columns(2)
            with as1:
                as_nom = st.text_input("Nom de la station", placeholder="Ex : Maarif Centre")
                as_quartier = st.text_input("Quartier", placeholder="Ex : Maârif")
                as_lignes = st.multiselect("Ligne(s)", options=all_ligne_ids, default=["T1"])
            with as2:
                as_lat = st.number_input("Latitude", value=33.580000, format="%.6f")
                as_lon = st.number_input("Longitude", value=-7.620000, format="%.6f")
                as_freq = st.number_input(
                    "Fréquentation estimée / jour",
                    min_value=0,
                    max_value=100000,
                    value=3500,
                    step=100,
                )
                as_pmr = st.checkbox("Accessibilité PMR", value=True)
            if st.form_submit_button("Ajouter la station", type="primary"):
                if not as_nom.strip() or not as_quartier.strip() or not as_lignes:
                    st.error("Veuillez renseigner le nom, le quartier et au moins une ligne.")
                else:
                    created_st = add_station(
                        nom=as_nom,
                        quartier=as_quartier,
                        latitude=float(as_lat),
                        longitude=float(as_lon),
                        lignes=as_lignes,
                        accessibilite_pmr=as_pmr,
                        frequentation_estimee_jour=int(as_freq),
                    )
                    st.cache_data.clear()
                    st.cache_resource.clear()
                    st.success(f"Station {created_st['nom']} ({created_st['station_id']}) ajoutée.")
                    st.rerun()


# ============================================================================
# 4. PERTURBATIONS ET RÉSILIENCE
# ============================================================================
elif page == "⚠️ Perturbations et résilience":
    st.title("⚠️ Perturbations et simulation de résilience")

    col_a, col_b = st.columns(2)
    with col_a:
        fig_grav = px.histogram(
            df_perturbations,
            x="gravite",
            color="statut",
            barmode="group",
            title="Perturbations synthétiques par gravité et statut",
        )
        st.plotly_chart(fig_grav, use_container_width=True)
    with col_b:
        fig_type = px.pie(df_perturbations, names="type", title="Types d'incidents")
        st.plotly_chart(fig_type, use_container_width=True)

    st.subheader("Simulation de fermeture de stations")
    graph = load_graph()
    station_options = {
        f"{graph.nodes[nid]['nom']} ({nid})": nid
        for nid in sorted(graph.nodes(), key=lambda x: graph.nodes[x]["nom"])
    }
    sim_state_file = ROOT_DIR / "data" / "processed" / "simulation_state.json"
    default_ids = ["ST_ABDELMOUMEN", "ST_GARE_CASA_VOYAGEURS", "ST_PLACE_NATIONS_UNIES"]

    if sim_state_file.exists():
        try:
            saved_ids = json.loads(sim_state_file.read_text(encoding="utf-8"))
        except Exception:
            saved_ids = default_ids
    else:
        saved_ids = default_ids

    saved_labels = [
        lbl for lbl, sid in station_options.items() if sid in set(saved_ids)
    ]

    selected_labels = st.multiselect(
        "Stations fermées temporairement :",
        options=list(station_options.keys()),
        default=saved_labels,
    )
    selected_ids = [station_options[l] for l in selected_labels]
    sim_state_file.write_text(json.dumps(selected_ids), encoding="utf-8")

    sim = analyze_connectivity_and_resilience(
        graph, removed_station_ids=selected_ids
    )
    base, pert = sim["baseline"], sim["simulation_perturbation"]

    c1, c2, c3 = st.columns(3)
    c1.metric("Composantes connexes", pert["composantes_connexes"], delta=pert["composantes_connexes"] - base["composantes_connexes"], delta_color="inverse")
    c2.metric("Couverture réseau (%)", f"{pert['couverture_plus_grande_composante_pct']} %")
    c3.metric("Longueur moyenne (sauts)", pert["longueur_moyenne_chemin_sauts"])

    st.subheader("Perturbations actives sur le réseau")
    active_perts_df = df_perturbations[df_perturbations["statut"] == "active"]
    st.dataframe(active_perts_df, use_container_width=True)

    if not active_perts_df.empty:
        st.markdown("#### 🛠️ Gérer une perturbation active")
        pert_choices = {
            f"{row['perturbation_id']} — {row['titre']} ({', '.join(row['lignes_affectees'])})": row["perturbation_id"]
            for _, row in active_perts_df.iterrows()
        }
        c_sel, c_res, c_del = st.columns([2.2, 1, 1])
        with c_sel:
            selected_pert_lbl = st.selectbox(
                "Sélectionner une perturbation :",
                options=list(pert_choices.keys()),
                key="manage_pert_select",
            )
            selected_pert_id = pert_choices[selected_pert_lbl]
        with c_res:
            st.markdown("<br/>", unsafe_allow_html=True)
            if st.button("✅ Marquer comme résolue", use_container_width=True):
                resolve_perturbation(selected_pert_id)
                st.cache_data.clear()
                st.success(f"Perturbation {selected_pert_id} marquée comme résolue.")
                st.rerun()
        with c_del:
            st.markdown("<br/>", unsafe_allow_html=True)
            if st.button("🗑️ Supprimer", use_container_width=True):
                delete_perturbation(selected_pert_id)
                st.cache_data.clear()
                st.success(f"Perturbation {selected_pert_id} supprimée.")
                st.rerun()

        current_pert = active_perts_df[
            active_perts_df["perturbation_id"] == selected_pert_id
        ].iloc[0]
        with st.expander(f"✏️ Modifier la perturbation {selected_pert_id}"):
            with st.form(f"edit_pert_form_{selected_pert_id}"):
                e_col1, e_col2 = st.columns(2)
                incident_types = [
                    "Incident technique rame",
                    "Travaux de voirie",
                    "Affluence exceptionnelle",
                    "Coupure d'alimentation électrique",
                    "Condition météorologique dégradée",
                    "Incident voyageur",
                    "Accident tiers sur plateforme",
                ]
                gravite_levels = ["faible", "moyenne", "haute", "critique"]
                statut_levels = ["active", "resolue"]
                with e_col1:
                    e_titre = st.text_input("Titre", value=str(current_pert["titre"]))
                    type_idx = (
                        incident_types.index(current_pert["type"])
                        if current_pert["type"] in incident_types
                        else 0
                    )
                    e_type = st.selectbox("Type d'incident", incident_types, index=type_idx)
                    grav_idx = (
                        gravite_levels.index(current_pert["gravite"])
                        if current_pert["gravite"] in gravite_levels
                        else 1
                    )
                    e_gravite = st.selectbox("Gravité", gravite_levels, index=grav_idx)
                    stat_idx = (
                        statut_levels.index(current_pert["statut"])
                        if current_pert["statut"] in statut_levels
                        else 0
                    )
                    e_statut = st.selectbox("Statut", statut_levels, index=stat_idx)
                with e_col2:
                    all_lignes = [l["ligne_id"] for l in data["lignes"]]
                    e_lignes = st.multiselect(
                        "Ligne(s) affectée(s)",
                        options=all_lignes,
                        default=[l for l in current_pert["lignes_affectees"] if l in all_lignes],
                    )
                    st_id_to_lbl = {
                        s["station_id"]: f"{s['nom']} ({s['station_id']})"
                        for s in data["stations"]
                    }
                    st_lbl_to_id = {v: k for k, v in st_id_to_lbl.items()}
                    e_stations_lbls = st.multiselect(
                        "Station(s) affectée(s)",
                        options=list(st_lbl_to_id.keys()),
                        default=[
                            st_id_to_lbl[sid]
                            for sid in current_pert["stations_affectees"]
                            if sid in st_id_to_lbl
                        ],
                    )
                    e_duree = st.number_input(
                        "Durée estimée (minutes)",
                        min_value=5,
                        max_value=720,
                        value=int(current_pert["duree_estimee_min"]),
                        step=5,
                    )
                    e_impact = st.slider(
                        "Impact sur la capacité (%)",
                        min_value=10,
                        max_value=100,
                        value=int(current_pert["impact_capacite_pct"]),
                        step=5,
                    )
                if st.form_submit_button("💾 Enregistrer les modifications", type="primary"):
                    if not e_lignes or not e_stations_lbls:
                        st.error("Veuillez sélectionner au moins une ligne et une station affectée.")
                    else:
                        update_perturbation(
                            perturbation_id=selected_pert_id,
                            titre=e_titre,
                            type_incident=e_type,
                            gravite=e_gravite,
                            statut=e_statut,
                            lignes_affectees=e_lignes,
                            stations_affectees=[st_lbl_to_id[lbl] for lbl in e_stations_lbls],
                            duree_estimee_min=int(e_duree),
                            impact_capacite_pct=int(e_impact),
                        )
                        st.cache_data.clear()
                        st.success(f"Perturbation {selected_pert_id} mise à jour dans les deux bases.")
                        st.rerun()

    st.markdown("---")
    st.subheader("➕ Signaler une nouvelle perturbation")
    with st.form("add_perturbation_form"):
        p_col1, p_col2 = st.columns(2)
        with p_col1:
            p_titre = st.text_input(
                "Titre de l'incident (optionnel)",
                placeholder="Ex : Travaux boulevard Mohammed V",
            )
            p_type = st.selectbox(
                "Type d'incident",
                [
                    "Incident technique rame",
                    "Travaux de voirie",
                    "Affluence exceptionnelle",
                    "Coupure d'alimentation électrique",
                    "Condition météorologique dégradée",
                    "Incident voyageur",
                    "Accident tiers sur plateforme",
                ],
            )
            p_gravite = st.selectbox(
                "Niveau de gravité",
                ["faible", "moyenne", "haute", "critique"],
                index=1,
            )
        with p_col2:
            p_lignes = st.multiselect(
                "Ligne(s) affectée(s)",
                options=[l["ligne_id"] for l in data["lignes"]],
                default=["T1"],
            )
            station_map_name_to_id = {
                f"{s['nom']} ({s['station_id']})": s["station_id"]
                for s in data["stations"]
            }
            p_stations_lbls = st.multiselect(
                "Station(s) affectée(s)",
                options=list(station_map_name_to_id.keys()),
            )
            p_duree = st.number_input("Durée estimée (minutes)", min_value=5, max_value=720, value=45, step=5)
            p_impact = st.slider("Impact sur la capacité (%)", min_value=10, max_value=100, value=50, step=5)

        submit_pert = st.form_submit_button("Enregistrer la perturbation", type="primary")
        if submit_pert:
            if not p_lignes or not p_stations_lbls:
                st.error("Veuillez sélectionner au moins une ligne et une station affectée.")
            else:
                created = add_perturbation(
                    titre=p_titre,
                    type_incident=p_type,
                    gravite=p_gravite,
                    lignes_affectees=p_lignes,
                    stations_affectees=[station_map_name_to_id[lbl] for lbl in p_stations_lbls],
                    duree_estimee_min=int(p_duree),
                    impact_capacite_pct=int(p_impact),
                )
                st.cache_data.clear()
                st.success(f"Perturbation {created['perturbation_id']} enregistrée et publiée sur le réseau.")
                st.rerun()


# ============================================================================
# 5. STATISTIQUES ET ANALYSES DU RÉSEAU
# ============================================================================
elif page == "📊 Statistiques et analyses du réseau":
    st.title("📊 Statistiques et analyses du réseau")

    tab_kpi, tab_graph, tab_queries = st.tabs(
        ["Indicateurs globaux", "Pôles stratégiques", "Analyses détaillées"]
    )

    with tab_kpi:
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Stations", data["mongo_counts"]["stations"])
        k2.metric("Lignes", data["mongo_counts"]["lignes"])
        k3.metric("Trajets (synthétiques)", data["mongo_counts"]["trajets"])
        k4.metric("Perturbations (synthétiques)", data["mongo_counts"]["perturbations"])

        df_tr_ligne = df_trajets.groupby(["ligne_id", "mode"], as_index=False).agg(
            nb_trajets=("trajet_id", "count"),
            passagers_moy=("passagers_estimes", "mean"),
        )
        fig_tr = px.bar(
            df_tr_ligne,
            x="ligne_id",
            y="passagers_moy",
            color="mode",
            title="Charge moyenne estimée par trajet et par ligne",
        )
        st.plotly_chart(fig_tr, use_container_width=True)

    with tab_graph:
        df_cent = pd.DataFrame(get_cached_centrality())
        fig_bet = px.bar(
            df_cent.head(12),
            x="centralite_intermediarite",
            y="nom",
            orientation="h",
            color="degre",
            title="Top 12 des stations les plus centrales (intermédiarité)",
        )
        fig_bet.update_layout(yaxis={"categoryorder": "total ascending"})
        st.plotly_chart(fig_bet, use_container_width=True)
        st.dataframe(df_cent.head(20), use_container_width=True)

    with tab_queries:
        col_m, col_c = st.columns(2)
        with col_m:
            st.subheader("Indicateurs d'exploitation")
            mongo_res = get_cached_mongo_queries()
            mq = st.selectbox(
                "Choisir une analyse :",
                list(mongo_res.keys()),
                format_func=lambda k: mongo_res[k]["titre"],
                key="sel_mongo_analysis",
            )
            st.dataframe(pd.DataFrame(mongo_res[mq]["data"]), use_container_width=True, key=f"df_m_{mq}")
        with col_c:
            st.subheader("Analyses de topologie")
            cypher_res = get_cached_cypher_queries()
            cq = st.selectbox(
                "Choisir une vue réseau :",
                list(cypher_res.keys()),
                format_func=lambda k: cypher_res[k]["titre"],
                key="sel_cypher_analysis",
            )
            st.dataframe(pd.DataFrame(cypher_res[cq]["data"]), use_container_width=True, key=f"df_c_{cq}")


# ============================================================================
# 6. À PROPOS DU SERVICE
# ============================================================================
elif page == "📘 À propos du service":
    st.title("📘 À propos de Mobilité Casablanca")
    st.markdown(
        f"""
        ### Présentation du service
        **Mobilité Casablanca** vous permet de planifier vos déplacements sur les réseaux **Casa Tramway**
        (lignes T1, T2, T3, T4) et **Casa Busway** (lignes BW1, BW2), de consulter les correspondances,
        de suivre les perturbations en cours et d'évaluer la résilience du réseau urbain.

        - **{data['mongo_counts']['stations']} stations** et **{data['mongo_counts']['lignes']} lignes** structurantes modélisées.
        - **Calcul d'itinéraires intelligent** prenant en compte les correspondances en station et piétonnes.
        - **Suivi des perturbations** avec alerte automatique sur les trajets impactés.
        """
    )
