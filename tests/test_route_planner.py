"""Tests du moteur de recherche d'itinéraires MongoDB + Neo4j."""

from src.route_planner import find_routes, get_all_stations_from_mongo


def test_stations_loaded_from_mongodb():
    stations = get_all_stations_from_mongo()
    assert len(stations) == 91
    ids = {s["station_id"] for s in stations}
    assert "ST_SIDI_MAAROUF" in ids
    assert "ST_GARE_CASA_VOYAGEURS" in ids


def test_route_sidi_maarouf_to_casa_voyageurs():
    res = find_routes("ST_SIDI_MAAROUF", "ST_GARE_CASA_VOYAGEURS")
    assert res["found"] is True
    assert len(res["routes"]) >= 1
    best = res["routes"][0]
    assert best["depart"]["station_id"] == "ST_SIDI_MAAROUF"
    assert best["arrivee"]["station_id"] == "ST_GARE_CASA_VOYAGEURS"
    assert best["distance_totale_km"] > 0
    assert best["duree_estimee_min"] is not None
    assert "BW2" in best["lignes_utilisees"]
    assert "T1" in best["lignes_utilisees"]


def test_direct_route_t1():
    res = find_routes("ST_SIDI_MOUMEN", "ST_GARE_CASA_VOYAGEURS")
    assert res["found"] is True
    best = res["routes"][0]
    assert best["nombre_changements"] == 0
    assert best["lignes_utilisees"] == ["T1"]


def test_multiple_routes_casablanca():
    pairs = [
        ("ST_GARE_CASA_PORT", "ST_LISSASFA"),
        ("ST_AIN_DIAB_PLAGE", "ST_SIDI_MOUMEN"),
        ("ST_ERRAHMA_CENTRE", "ST_PLACE_NATIONS_UNIES"),
    ]
    for dep, arr in pairs:
        res = find_routes(dep, arr)
        assert res["found"] is True
        assert res["routes"][0]["depart"]["station_id"] == dep
        assert res["routes"][0]["arrivee"]["station_id"] == arr


def test_same_station_and_no_route_cases():
    same = find_routes("ST_ABDELMOUMEN", "ST_ABDELMOUMEN")
    assert same["found"] is False

    missing = find_routes("ST_INEXISTANTE_A", "ST_GARE_CASA_VOYAGEURS")
    assert missing["found"] is False
    assert missing["routes"] == []
