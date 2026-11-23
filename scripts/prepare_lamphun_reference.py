"""Rebuild Lamphun reference layers from reviewed, attributable evidence.

Run one layer at a time. This script never connects to the production database.
Raw downloads live under data/raw/lamphun_20261111 (gitignored); compact evidence
snapshots under data/reference_evidence are retained for reproducible review.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import base64
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = DATA / "raw/lamphun_20261111"
EVIDENCE = DATA / "reference_evidence/lamphun_20261111"
DATE = "2026-11-12"
DOH_URL = "https://opendata.doh.go.th/dataset/ed101df4-f0a1-4d7f-b9d9-76859b2ca73e/resource/f88f9c4e-b32e-4cd1-bf51-4e1f84ba7b16/download/aadt-68.csv"
DLT_URL = "https://web.dlt.go.th/statistics/load_file_select_new_car.php?t=3&data_file=1340"


def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="raise")
        writer.writeheader()
        writer.writerows(rows)


def write_json(name, content):
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / name).write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def archive(name):
    path = DATA / name
    target = EVIDENCE / "before" / name
    if path.exists() and not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())


def boundary_rings(relation, role):
    segments = [[(p["lon"], p["lat"]) for p in m["geometry"]]
                for m in relation["members"] if m.get("role") == role and m.get("geometry")]
    rings = []
    while segments:
        ring = segments.pop()
        while ring[0] != ring[-1]:
            for index, segment in enumerate(segments):
                if ring[-1] == segment[0]:
                    ring.extend(segment[1:])
                elif ring[-1] == segment[-1]:
                    ring.extend(reversed(segment[:-1]))
                else:
                    continue
                segments.pop(index)
                break
            else:
                raise ValueError("Unclosed OSM district boundary")
        rings.append(ring)
    return rings


def inside_ring(lat, lon, ring):
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > lat) != (y2 > lat) and lon < (x2-x1)*(lat-y1)/(y2-y1)+x1:
            inside = not inside
    return inside


def districts():
    rows = json.loads((RAW / "osm_district_boundaries.json").read_text(encoding="utf-8"))["elements"]
    return {r["tags"]["name:en"].removesuffix(" District"): {
        "osm_relation_id": r["id"], "outer": boundary_rings(r, "outer"), "inner": boundary_rings(r, "inner")}
        for r in rows}


def district_for(lat, lon, boundaries):
    matched = [name for name, b in boundaries.items()
        if any(inside_ring(lat, lon, ring) for ring in b["outer"])
        and not any(inside_ring(lat, lon, ring) for ring in b["inner"])]
    if len(matched) != 1:
        raise ValueError(f"Expected one Lamphun district at {lat},{lon}; got {matched}")
    return matched[0]


def pois():
    elements = json.loads((RAW / "osm_inventory.json").read_text(encoding="utf-8"))["elements"]
    by_id = {(r["type"], r["id"]): r for r in elements}
    boundaries = districts()
    # Reviewed physical anchors only. Do not ingest anonymous pins, individual
    # factories, every hotel, or polygon centroids as public charging entrances.
    selected = [
        ("lamphun_railway_station", "node",674670481,"railway_station","intercity_gateway"),
        ("pa_sao_railway_station", "node",674670498,"railway_station","intercity_gateway"),
        ("khun_tan_railway_station", "node",914733544,"railway_station","intercity_gateway"),
        ("sala_mae_tha_railway_station", "node",2094249669,"railway_station","intercity_gateway"),
        ("tha_chomphu_railway_station", "node",2094249670,"railway_station","intercity_gateway"),
        ("lamphun_bus_terminal", "node",1572587488,"bus_station","intercity_gateway"),
        ("doi_ti_bus_stop", "node",13110396502,"transport_corridor","intercity_gateway"),
        ("big_c_lamphun", "way",262291001,"supermarket","retail_destination"),
        ("makro_lamphun", "way",262290987,"supermarket","retail_destination"),
        ("jampha_shopping_mall_lamphun", "way",802104766,"shopping_mall","retail_destination"),
        ("lotus_ban_hong", "way",328170661,"supermarket","retail_destination"),
        ("jampha_savemart_ban_thi", "way",1462489202,"supermarket","retail_destination"),
        ("lamphun_hospital", "way",204887357,"hospital","local_community_anchor"),
        ("pa_sang_hospital", "way",335326025,"hospital","local_community_anchor"),
        ("mae_tha_hospital", "way",1020282004,"hospital","local_community_anchor"),
        ("ban_hong_hospital", "way",335316421,"hospital","local_community_anchor"),
        ("li_hospital", "way",483141408,"hospital","local_community_anchor"),
        ("ban_thi_hospital", "way",318369725,"hospital","local_community_anchor"),
        ("thung_hua_chang_hospital", "way",1019302238,"hospital","local_community_anchor"),
        ("hariphunchai_memorial_hospital", "node",7856667784,"hospital","local_community_anchor"),
        ("lamphun_klaimor_hospital", "way",829706370,"hospital","local_community_anchor"),
        ("princ_lamphun_hospital", "way",1029281206,"hospital","local_community_anchor"),
        ("lamphun_technical_college", "way",200549597,"education","commuter_anchor"),
        ("lamphun_industrial_estate", "way",477111621,"office","commuter_anchor"),
        ("mueang_lamphun_market", "node",4520725289,"local_market","local_community_anchor"),
        ("san_pa_fai_industrial_market", "node",1059298259,"local_market","local_community_anchor"),
        ("suk_jai_market", "way",156818675,"local_market","local_community_anchor"),
        ("wat_pratu_pa_market", "way",541037810,"local_market","local_community_anchor"),
        ("khua_mung_tha_sing_market", "way",1450770168,"local_market","local_community_anchor"),
        ("phra_that_hariphunchai_park", "node",13304753156,"tourism_museum","tourism_anchor"),
        ("lamphun_community_museum", "node",3735398269,"tourism_museum","tourism_anchor"),
        ("wiang_ko_klang_museum", "way",1463147992,"tourism_museum","tourism_anchor"),
        ("khruba_si_wichai_museum", "way",1463174795,"tourism_museum","tourism_anchor"),
        ("khun_tan_national_park_visitor", "node",2043472190,"tourism","tourism_anchor"),
        ("ko_luang_waterfall", "node",3419097415,"tourism","tourism_anchor"),
        ("terracotta_garden_lamphun", "way",204514249,"recreation","tourism_anchor"),
        ("royal_princess_city_hotel", "node",2894887201,"hotel","tourism_anchor"),
        ("easy_hotel_lamphun", "way",1106830230,"hotel","tourism_anchor"),
        ("gassan_khuntan_resort", "node",2043421171,"hotel","tourism_anchor"),
        ("li_resort", "way",1020863547,"hotel","tourism_anchor"),
    ]
    output, evidence = [], []
    for poi_id, kind, number, category, role in selected:
        source = by_id[(kind, number)]
        position = source if kind == "node" else source["center"]
        tags = source["tags"]
        name = tags.get("name:en") or tags.get("name")
        if not name: raise ValueError(f"Unnamed POI: {number}")
        if poi_id == "princ_lamphun_hospital": name = "PRINC Lamphun Hospital"
        if poi_id == "mueang_lamphun_market": name = "Nong Dok fresh market"
        url = f"https://www.openstreetmap.org/{kind}/{number}"
        output.append(dict(poi_id=poi_id,province="Lamphun",district=district_for(position["lat"],position["lon"],boundaries),
            name=name,category=category,lat=position["lat"],lon=position["lon"],demand_role=role,
            source="OpenStreetMap object snapshot 2026-11-11",source_url=url,confidence="medium",
            verification_status="public_map_reference_needs_field_verification",verification_date=DATE,
            coordinate_precision="mapped_point" if kind == "node" else "mapped_feature_center_not_entrance",
            public_access="unknown",notes=("Employment context only; industrial-estate centroid is not a public charging entrance. " if poi_id == "lamphun_industrial_estate" else "") +
                "Source identity and map position checked; parking access, visitor traffic, current opening and charger suitability are not field-verified."))
        evidence.append(source)
    # The province PAO publishes the market map coordinate; its opening text
    # conflicts with its timetable, so do not infer always-open access.
    extra = [
        ("hariphunchai_temple","Wat Phra That Hariphunchai","tourism",18.577135721925085,99.00840096664683,
         "tourism_anchor","Lamphun Provincial Administrative Organization", "https://travel.lamphunpao.go.th/tourist-attraction/b6esn60ecz10p6he8ohqrsxw","high"),
        ("wiang_nong_long_hospital","Wiang Nong Long Hospital","hospital",18.42490699,98.74647103,
         "local_community_anchor","Healthcare Accreditation Institute", "https://www.ha.or.th/TH/Hospitals/สถานะการรับรอง/Details/952","high"),
        ("lamphun_chatuchak_market","Lamphun Chatuchak Market","local_market",18.5582967,99.0365023,
         "retail_destination","Lamphun Provincial Administrative Organization", "https://travel.lamphunpao.go.th/tourist-attraction/x8zs719ibwha1d0xbd4gktiw","high"),
        ("cmu_hariphunchai_centre","CMU Hariphunchai Education Centre","university",18.51180169275,99.111485481262,
         "commuter_anchor","Chiang Mai University contact page map link", "https://www.cmu.ac.th/th/Organization/chiang_mai_university_hariphunchai_centre/contact","high"),
    ]
    for poi_id,name,category,lat,lon,role,source,url,confidence in extra:
        output.append(dict(poi_id=poi_id,province="Lamphun",district=district_for(lat,lon,boundaries),name=name,
            category=category,lat=lat,lon=lon,demand_role=role,source=source,source_url=url,confidence=confidence,
            verification_status="official_location_reference_not_site_survey",verification_date=DATE,
            coordinate_precision="published_venue_map_coordinate_not_entrance",public_access="unknown",
            notes="Venue identity and published map coordinate only; no observed vehicle visits or public charging access assumed."))
    archive("poi_lamphun_seed.csv")
    write_csv(DATA / "poi_lamphun_seed.csv", list(output[0]), output)
    write_json("poi_osm_objects.json", {"source_url":"https://overpass-api.de/api/interpreter", "reviewed_on":DATE,
        "raw_snapshot_sha256":digest(RAW/"osm_inventory.json"),"elements":evidence})
    write_json("district_boundaries.json", {"source":"OpenStreetMap administrative relations; not cadastral boundaries",
        "reviewed_on":DATE,"raw_snapshot_sha256":digest(RAW/"osm_district_boundaries.json"),"districts":boundaries})
    # Preserve replaced seeds as history and prevent old DB rows being merged
    # back into the CSV-led runtime before the reviewed DB release is published.
    before = read_csv(EVIDENCE / "before/poi_lamphun_seed.csv")
    write_json("poi_review.json", {"reviewed_on":DATE,"rows":len(output),
        "districts":sorted({r["district"] for r in output}),
        "retired_seed_ids":sorted({r["poi_id"] for r in before}-{r["poi_id"] for r in output}),
        "official_location_rows":len(extra),"public_map_rows":len(selected),
        "field_verified":False,"traffic_counts_observed":False,
        "source_urls":[r[7] for r in extra],
        "coordinate_evidence":{"wiang_nong_long_hospital":"HA Details/952 published coordinate",
            "hariphunchai_temple":"PAO map URL: https://www.google.com/maps?q=18.577135721925085,99.00840096664683",
            "lamphun_chatuchak_market":"PAO detail page map URL: https://www.google.com/maps?q=18.5582967%2C99.0365023",
            "cmu_hariphunchai_centre":"CMU contact iframe https://her.is/2DfKhHO resolves to HERE encoded coordinate"}})
    print(f"POI: {len(output)} sourced anchors across {len({r['district'] for r in output})} districts")


def competitors():
    boundaries = districts()
    kml = {r["station_id"]:r for r in read_csv(DATA / "competitors_thailand_kml.csv") if r["province"] == "Lamphun"}
    pea_desc = json.loads((RAW/"pea_charger_description.json").read_text(encoding="utf-8-sig"))["data"]
    pea_status = {r["chargerID"]:r for r in json.loads((RAW/"pea_charger_status.json").read_text(encoding="utf-8-sig"))["data"]}
    pea_ids = {"V26-1123-1103":"lamphun_kml_9d52120080d9", "V26-1123-1102":"lamphun_kml_48cdde696572",
               "C2335A009A0":"lamphun_kml_a9a9a9fdd83e"}
    output, evidence = [], []
    def add(station_id, name, network, operator, lat, lon, guns, power, connectors, source, url,
            status, confidence, hardware_source, notes, hours="unknown", coordinate_source=None):
        output.append(dict(station_id=station_id,province="Lamphun",name=name,operator=operator,network=network,
            lat=lat,lon=lon,district=district_for(float(lat),float(lon),boundaries),dc_fast="true",guns=guns,
            max_kw=power,total_site_kw="",connector_summary=connectors,
            power_summary=(f"Maximum connector/nameplate rating {power} kW; no site-total power inferred" if power else "Power not specified in reviewed operator record"),
            source=source,source_type="official" if status == "verified" else "directory",source_url=url,
            verification_status=status,confidence=confidence,verification_date=DATE,opening_hours=hours,
            coordinate_source_url=coordinate_source or url,hardware_source_url=hardware_source,
            public_access="unknown",live_status="snapshot_only_not_realtime_guarantee",active="true",notes=notes))
    for row in pea_desc:
        if row["description"].get("textProvinceNameEN") != "Lamphun": continue
        sid = pea_ids[row["chargerID"]]
        status = pea_status[row["chargerID"]]
        connectors = [c for c in status["connector"] if c["powerType"] == "DC"]
        if not connectors: raise ValueError("Expected official PEA DC connectors")
        add(sid,row["location"]["textTH"],"PEA VOLTA","Provincial Electricity Authority",row["lat"],row["lng"],
            len(connectors),max(float(c["kW"]) for c in connectors),f"DC {len(connectors)} CCS2 heads",
            "PEA VOLTA public station description and connector feeds", "https://peavoltaev.pea.co.th/find-charging-station/?province=Lamphun",
            "verified","high","https://peavoltaev.pea.co.th/wp-content/import-json/chargerStatus.json",
            "Station identity, coordinates and connector ratings read from operator feed on review date. Charger availability changes; do not multiply max kW by head count as site power.",
            "Daily 00:00-23:59 (published schedule)")
        evidence.append({"source":"PEA VOLTA", "station_id":sid, "description":row,
            "connectors":[{k:c[k] for k in ("connectorID","connectorType","powerType","kW")} for c in connectors]})
    egat = next(r for r in json.loads((RAW/"egat_stations.json").read_text(encoding="utf-8")) if r.get("Province") == "ลำพูน")
    heads = [h for c in egat["Chargers"] if c["Type"] == "DC" for h in c["ChargeHeads"]]
    add("lamphun_kml_6bd71d4f4a6d",egat["Name"],"EleX by EGAT","EGAT",egat["Latitude"],egat["Longitude"],len(heads),
        max(float(re.search(r"[\d.]+",h["PowerRating"])[0]) for h in heads),f"DC {len(heads)} CCS2 heads",
        "EGAT public station locator feed","https://egatev.egat.co.th/ev-maps/","verified","high",
        "https://egatev.egat.co.th/api/station","One DC cabinet with two listed heads; 150 kW maximum rating is not proof of 300 kW site capacity.",
        "Daily 00:00-23:59 (published schedule)")
    evidence.append({"source":"EGAT","station_id":"lamphun_kml_6bd71d4f4a6d","record":egat})
    mg = json.loads((RAW/"mg_lamphun.json").read_text(encoding="utf-8"))["data"][0]
    add("lamphun_kml_35116180e441",next(x["ev_station_name"] for x in mg["lang"] if x["language"]=="en"),
        "MG Super Charge","MG",mg["ev_station_latitude"],mg["ev_station_longitude"],int(mg["current_dc"]),"","DC; operator lists 2 heads; connector subtype unknown",
        "MG public charging-station locator","https://ex-prod.mgcars.com/th/innovation/ev/charging-station","partial","medium_high",
        "https://ex-prod.mgcars.com/th/innovation/ev/charging-station/generalSearch?gen_province=39",
        "Official locator confirms identity, coordinate and two DC heads; power absent. Source updated in 2024; Saturday timetable is anomalous (23:00-23:59). Confirm hours, access and power with operator.")
    evidence.append({"source":"MG","station_id":"lamphun_kml_35116180e441", "record":{k:mg[k] for k in
        ("ev_station_id","ev_station_latitude","ev_station_longitude","current_ac","current_dc","is_active","updated_at","timetables")}})
    directory = "https://xn--82cd6a7cxdvb8g1a.com/station.php?id="
    # Reported specifications are attributed to directories, never promoted to
    # operator-confirmed or live verification. Existing KML IDs are retained.
    directory_rows = [
        ("lamphun_kml_02597f846eca","PTT Station Lamphun-Doi Ti","EV Station PluZ","PTT OR","ptt-station-lumpoon-doiti",120,2),
        ("lamphun_kml_6a2cdfa3e072","Big C Lamphun EV Station PluZ","EV Station PluZ","PTT OR","bigc-lamphun",120,2),
        ("lamphun_kml_1feae42e07a2","PTT Chor Chaya Petroleum","EV Station PluZ","PTT OR","ptt-station-chor-chaya-petroleum",120,2),
        ("lamphun_kml_4c2b78dd496b","BYD North Star Lamphun","REVERSHARGER / Sharge (listing conflict)","BYD North Star / charging operator to confirm","byd-north-star-lamphun",120,2),
        ("lamphun_kml_a88e7203b736","Pepsi-Cola (Thai) Trading Lamphun","EVolt","EVolt","pepsi-cola-thai-trading-lamphun",50,2),
    ]
    for sid,name,network,operator,slug,power,guns in directory_rows:
        old=kml[sid]
        note="Identity and map position cross-checked against public listing and existing KML; ratings/head counts are directory-reported, not operator-confirmed. Confirm current access, opening, capacity and live status."
        if "Pepsi" in name: note += " Office/industrial premises: public access requires explicit confirmation; AC counts differ between public directories."
        if "BYD" in name: note += " Network name differs between sources; dealer hours are not charger hours."
        add(sid,name,network,operator,old["lat"],old["lon"],guns,power,f"DC {guns} CCS2 heads (public listing)",
            "Public station directory + nationwide KML cross-check",directory+slug,
            "public_listing_needs_operator_verification","medium", "https://evnavth.com/province/lamphun" if network=="EV Station PluZ" else "https://saifah.app/province/lamphun",note)
    evolt_url="https://evolt.co.th/ชาว-ev-แอ่วเหนือปีนี้-สถานีชาร์จ/"
    add("lamphun_evolt_caltex_charoenkit","Gentari Caltex Charoenkit Oil","EVolt / Gentari","EVolt",
        18.54231,99.06311,2,150,"DC 2 CCS2 heads","Evolt operator article + public station directory coordinate",
        evolt_url,"partial","medium_high",evolt_url,
        "Operator article confirms DC 150 kW and two heads; coordinate from public directory. Current access, live status and power sharing require operator confirmation.",
        coordinate_source=directory+"gentari-caltex-charoenkit-oil-co-ltd")
    archive("competitors_lamphun_seed.csv")
    write_csv(DATA / "competitors_lamphun_seed.csv",list(output[0]),output)
    write_json("operator_station_records.json",{"reviewed_on":DATE,"records":evidence})
    directory_snapshot=json.loads((RAW/"saifah_province_stations.json").read_text(encoding="utf-8"))
    inventory, queue, matched, excluded = [], [], [], []
    for row in directory_snapshot["stations"]:
        try:
            district=district_for(float(row["Latitude"]),float(row["Longitude"]),boundaries)
        except ValueError:
            excluded.append({"id":row["Id"],"name":row["Name"],"lat":row["Latitude"],"lon":row["Longitude"],"reason":"outside all eight Lamphun district boundaries"})
            continue
        matched.append(row)
        if row["chargingPort"]["dc"]: continue
        sid="lamphun_ac_"+row["Id"].lower().replace("-","_")
        url="https://saifah.app/station/"+base64.b64encode(row["Id"].encode()).decode()
        inventory.append(dict(station_id=sid,province="Lamphun",name=row["Name"],operator=row["Provider"],network=row["Provider"],
            lat=row["Latitude"],lon=row["Longitude"],district=district,dc_fast="false",guns=row["chargingPort"]["ac"],
            max_kw=row["chargingPower"]["ac"],total_site_kw="",connector_summary=f"AC {row['chargingPort']['ac']} heads; connector subtype not confirmed",
            power_summary=f"Directory reports AC {row['chargingPower']['ac']} kW; not operator-confirmed",
            source="Saifah public province station inventory",source_type="directory",source_url=url,
            verification_status="public_listing_needs_operator_verification",confidence="medium",verification_date=DATE,
            opening_hours="unknown",coordinate_source_url=url,hardware_source_url=url,public_access="unknown",
            live_status="not_verified",active="true",notes="Map inventory only; excluded from legacy public-DC scoring. Workplace, apartment, resort and restaurant access require owner/operator confirmation."))
        queue.append(dict(candidate_id=sid,name=row["Name"],network=row["Provider"],district=district,lat=row["Latitude"],lon=row["Longitude"],
            max_kw=row["chargingPower"]["ac"],guns=row["chargingPort"]["ac"],status="mapped_listing_needs_operator_access_confirmation",
            source_url=url,reviewed_on=DATE,confidence="medium",notes="Exact directory coordinate now recorded; AC-only map context, not a public-DC competitor. Confirm access, connector type, rating, hours and live operation."))
    write_csv(DATA/"competitors_lamphun_inventory.csv",list(inventory[0]),inventory)
    write_json("public_inventory_snapshot.json",{"source_url":"https://saifah.app/api/getStaionByProvince",
        "request":{"province":"ลำพูน"},"retrieved_for_review_on":DATE,"source_sha256":digest(RAW/"saifah_province_stations.json"),
        "listed_rows":len(directory_snapshot["stations"]),"lamphun_rows":matched,"excluded_wrong_province":excluded})
    write_csv(EVIDENCE / "competitor_verification_queue.csv",list(queue[0]),queue)
    before=read_csv(EVIDENCE/"before/competitors_lamphun_seed.csv")
    write_json("competitor_review.json",{"reviewed_on":DATE,"runtime_rows":len(output),
        "operator_confirmed_identity_coordinates_and_power":4,"operator_identity_but_missing_power":1,
        "operator_hardware_directory_coordinates":1,"directory_only_rows":len(directory_rows),
        "retired_seed_ids":[r["station_id"] for r in before],"mapped_ac_inventory":len(inventory),"pending_ac_operator_checks":len(queue),
        "public_directory_province_rows":len(directory_snapshot["stations"]),"boundary_checked_lamphun_rows":len(matched),
        "excluded_wrong_province":"Saifah province listing includes Tesla Central Lampang; excluded from Lamphun",
        "complete_inventory_claimed":False,"retained_kml_ids":sorted(set(kml)&{r['station_id'] for r in output})})
    print(f"Competitors: {len(output)} DC/mixed stations + {len(inventory)} mapped AC-only stations; {len(excluded)} wrong-province listing excluded")


def context():
    pois_by_id = {r["poi_id"]:r for r in read_csv(DATA/"poi_lamphun_seed.csv")}
    hospitals = [("ln_mueang","Mueang Lamphun","lamphun_hospital"),
        ("ln_mae_tha","Mae Tha","mae_tha_hospital"),("ln_ban_hong","Ban Hong","ban_hong_hospital"),
        ("ln_li","Li","li_hospital"),("ln_thung_hua_chang","Thung Hua Chang","thung_hua_chang_hospital"),
        ("ln_pa_sang","Pa Sang","pa_sang_hospital"),("ln_ban_thi","Ban Thi","ban_thi_hospital"),
        ("ln_wiang_nong_long","Wiang Nong Long","wiang_nong_long_hospital")]
    archive("district_nodes_lamphun.csv")
    rows=[]
    for node_id,district,poi_id in hospitals:
        p=pois_by_id[poi_id]
        rows.append(dict(node_id=node_id,province="Lamphun",district_name=district,
            name=district+" hospital/service coverage node",node_type="coverage_anchor",lat=p["lat"],lon=p["lon"],
            radius_km=2.4,confidence_multiplier=0.8,confidence=p["confidence"],source=p["source"],source_url=p["source_url"],
            last_verified_date=DATE,notes="Physical hospital anchor, not administrative centroid or measured charging demand. Radius and multiplier are explicit screening assumptions. District boundary cross-check passed."))
    write_csv(DATA/"district_nodes_lamphun.csv",list(rows[0]),rows)
    archive("hot_zones_lamphun.csv")
    zones=read_csv(DATA/"hot_zones_lamphun.csv")
    for z in zones:
        if z["zone_id"] == "mae_tha_route106_south":
            p=pois_by_id["mae_tha_hospital"]
            z.update(name="Mae Tha / Highway 1033 service corridor",center_lat=p["lat"],center_lon=p["lon"],radius_km="2.4")
            z["capture_notes"]="Corrected from a western Route 106 seed to the mapped Mae Tha hospital/service cluster on Highway 1033. Demand-pool values remain legacy screening assumptions."
        elif z["zone_id"] == "lamphun_city_core_route106":
            z["capture_notes"]="Historic city and Route 106 context. Big C and Jampha positions are separate reviewed POIs; they are not assumed to lie at this centre. Legacy screening pool; not observed traffic."
        elif z["zone_id"] == "route11_chiang_mai_corridor":
            z["capture_notes"]="Conceptual commuter/intercity corridor envelope, not a surveyed traffic point or a site entrance count. Legacy screening pool."
        z.update(confidence="low",last_verified_date=DATE,source="legacy_screening_assumption_reviewed_20261111",
            source_url="",verification_status="model_context_not_observed_demand")
    write_csv(DATA/"hot_zones_lamphun.csv",list(zones[0]),zones)
    archive("business_areas_lamphun.csv")
    areas=read_csv(DATA/"business_areas_lamphun.csv")
    for a in areas:
        if a["business_area_id"] == "ln_wiang_yong_jampha_chatuchak":
            m,p=pois_by_id["jampha_shopping_mall_lamphun"],pois_by_id["lamphun_chatuchak_market"]
            a.update(center_lat=(float(m["lat"])+float(p["lat"]))/2,center_lon=(float(m["lon"])+float(p["lon"]))/2,
                notes="Retail-cluster centre is the mean of reviewed Jampha mall and PAO Chatuchak pins, not a venue entrance. Radius and demand pools remain legacy screening assumptions; no demand uplift added.",
                source_url=p["source_url"])
        else:
            a["notes"]="Conceptual Route 11/106 fringe envelope; not a measured traffic location. Radius and demand-pool values are legacy screening assumptions."
            a["source_url"]=""
        a.update(confidence="low",last_verified_date=DATE,source="legacy_screening_assumption_reviewed_20261111",
            verification_status="model_context_not_observed_demand")
    write_csv(DATA/"business_areas_lamphun.csv",list(areas[0]),areas)
    write_json("context_review.json",{"reviewed_on":DATE,"district_nodes":len(rows),"covered_districts":sorted(r["district_name"] for r in rows),
        "district_anchors":"reviewed hospital locations; not administrative centroids",
        "node_radius_km":2.4,"node_confidence_multiplier":0.8,"node_radius_and_multiplier_are_screening_assumptions":True,
        "hot_zone_rows":len(zones),"business_area_rows":len(areas),"demand_pools_remain_assumptions":True,
        "district_population_scope":"Existing runtime loader still uses legacy ADM2 fallback for Lamphun; registrar/municipal reconciliation not performed in this batch"})
    print(f"Context: {len(rows)} sourced service nodes; Mae Tha and east-retail cluster positions corrected; legacy pools explicitly labelled")


def aadt():
    source = RAW / "doh_aadt_2568.csv"
    rows = [r for r in read_csv(source) if r["จังหวัด"].strip() == "ลำพูน"]
    existing = [r for r in read_csv(DATA / "aadt_2568.csv") if r["จังหวัด"].strip() == "ลำพูน"]
    key = lambda r: (r["ทางหลวงสาย"].strip(), r["ตอนควบคุม"].strip(), r["จุดสำรวจ"].strip(), int(r["รวม"]))
    if not rows or {key(r) for r in rows} != {key(r) for r in existing}:
        raise ValueError("Downloaded DOH Lamphun counters differ from the bundled 2568 snapshot; review before replacing")
    old_path = EVIDENCE / "before/aadt_lamphun_seed.csv"
    old = read_csv(old_path if old_path.exists() else DATA / "aadt_lamphun_seed.csv")
    old_source = [r for r in read_csv(DATA / "aadt_2566.csv") if r["จังหวัด"].strip() == "ลำพูน"]
    old_keys = {(r["ทางหลวงสาย"].strip(), r["จุดสำรวจ"].strip(), int(r["รวม"])) for r in old_source}
    historical_match = sum((r["route"], r["km"], int(r["aadt"])) in old_keys for r in old if r["year_be"] == "2566")
    output = []
    for r in rows:
        output.append(dict(year_be=2568, route=r["ทางหลวงสาย"].strip(), control_section=r["ตอนควบคุม"].strip(),
            name=r["ชื่อสายทาง"].strip(), km=r["จุดสำรวจ"].strip(), aadt=int(r["รวม"]),
            heavy_vehicle_pct=float(r[list(r)[15]]), province="Lamphun", source="DOH aadt_2568.csv",
            source_url=DOH_URL, source_file_sha256=digest(source), source_confidence="high", confidence="high",
            verification_date=DATE, lat="", lon="", coordinate_status="official_route_control_chainage_no_latlon",
            notes="Official survey-point count identified by route/control/km; not site entrance traffic, directional traffic, unique customers or a province-wide route maximum. No coordinate inferred."))
    archive("aadt_lamphun_seed.csv")
    write_csv(DATA / "aadt_lamphun_seed.csv", list(output[0]), output)
    write_csv(EVIDENCE / "doh_lamphun_2568_source.csv", list(rows[0]), rows)
    write_json("aadt_verification.json", {"reviewed_on": DATE, "source_url": DOH_URL,
        "download_sha256": digest(source), "official_rows": len(rows), "matched_bundled_rows": len(existing),
        "distinct_routes": len({r["route"] for r in output}),
        "old_2566_seed_matches": historical_match, "old_seed_rows": len(old),
        "point_latlon_available": False, "geospatial_assignment_ready": False})
    print(f"AADT: {len(output)} official 2568 counters; all matched; lat/lon unavailable in source")


def dlt():
    import openpyxl
    workbook_path = ROOT / "tmp/fuel31Oct26_W.xlsx"
    expected_hash = "c56e3650f63a3fd64c5b5b9aff50cd2263db09f092b854a77ea2586e94a29f86"
    if digest(workbook_path) != expected_hash:
        raise ValueError("DLT source workbook changed; review it first")
    workbook = openpyxl.load_workbook(workbook_path, read_only=True, data_only=True)
    try:
        sheet = workbook["ลำพูน"]
        if "31 ตุลาคม 2569" not in str(sheet.cell(3, 1).value):
            raise ValueError("Unexpected DLT snapshot date")
        rows = [r for r in read_csv(DATA / "evhub_dlt_fleet_2569_10.csv") if r["province"] == "ลำพูน"]
        for row in rows:
            index = {"all_vehicle_law": 7, "ror1_passenger_car": 8}[row["vehicle_segment"]]
            for field, column in [("total_vehicles", 2), ("bev", 14), ("hev_gasoline", 15), ("hev_diesel", 16)]:
                if int(row[field]) != int(sheet.cell(index, column).value or 0):
                    raise ValueError(f"DLT mismatch: {field}")
            if int(row["phev_gasoline"]) != sum(int(sheet.cell(index, c).value or 0) for c in (19, 21)):
                raise ValueError("DLT PHEV mismatch")
        summary = next(r for r in read_csv(DATA / "dlt_ev_province_20261031.csv") if r["province"] == "ลำพูน")
        if int(summary["bev"]) != sum(int(sheet.cell(r, 14).value or 0) for r in (8, 9, 10)):
            raise ValueError("DLT Ror.1-3 BEV summary mismatch")
        checks = {"reviewed_on": DATE, "source_url": DLT_URL, "source_workbook": workbook_path.name,
            "source_sha256": expected_hash, "as_of": "2026-10-31", "verified_segment_rows": rows,
            "verified_ror1_3_summary": summary,
            "scope": "Provincial registered fleet, not traffic, local EV penetration or charging sessions"}
        write_json("dlt_verification.json", checks)
    finally:
        workbook.close()
    print("DLT: existing October rows verified against official Lamphun sheet; no fleet/model values changed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("layer", choices=["aadt", "dlt", "pois", "competitors", "context"])
    args = parser.parse_args()
    {"aadt": aadt, "dlt": dlt, "pois": pois, "competitors": competitors, "context": context}[args.layer]()
