"""Prepare reviewed map references for the Bang Talat pilot area."""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'outputs/nonthaburi_bang_talat_screening'
DATA = SOURCE / 'candidates'  # Partial pilot only. Never replace the province inventory.

def read(name):
    with (SOURCE / name).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def write(name, fields, rows):
    with (DATA / name).open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main():
    objects = {
        'way/105567376': ('central_chaengwattana', 'shopping_mall'),
        'way/207488687': ('beehive_lifestyle_mall', 'shopping_mall'),
        'way/32017575': ('sukhothai_thammathirat_university', 'university'),
        'way/238296741': ('world_medical_hospital', 'hospital'),
    }
    poi = []
    for r in read('osm_named_activity_and_chargers.csv'):
        key = r['osm_url'].split('openstreetmap.org/')[-1]
        if key not in objects:
            continue
        slug, category = objects[key]
        poi.append(dict(poi_id='nonthaburi_'+slug, province='Nonthaburi', district='Pak Kret',
                        name=r['name'], category=category, lat=r['lat'], lon=r['lon'],
                        demand_role='activity_anchor', source='OpenStreetMap', source_url=r['osm_url'],
                        confidence='medium', verification_status='public_map_reference_needs_field_verification',
                        verification_date='2026-12-03', coordinate_precision='mapped_feature_center_not_entrance',
                        public_access='unknown', notes='Pilot area references only; mapped feature centre, not verified entrance or activity volume.'))
    assert len(poi) == len(objects)


    # Keep nationwide natural IDs so that the map merges the same stations once.
    reviewed = {
        '7-Eleven Satit PIM': ('120', '2', 'DC CCS2', 'https://evnavth.com/en/province/nonthaburi', 'directory'),
        'PTT KCC Petroleum': ('120', '2', 'DC CCS2', 'https://evnavth.com/en/province/nonthaburi', 'directory'),
        'PTT Phachachuen 2': ('120', '3', 'DC CCS2', 'https://evnavth.com/en/province/nonthaburi', 'directory'),
        'Mori Walk': ('40', '2', 'DC CCS2', 'https://evnavth.com/en/province/nonthaburi', 'directory'),
        'PTT Mitrtae Capital': ('120', '2', 'DC CCS2', 'https://evnavth.com/en/province/nonthaburi', 'directory'),
        'PTT Dancoon Green Power': ('180', '2', 'DC CCS2', 'https://evnavth.com/en/province/nonthaburi', 'directory'),
        'OR space Phong Phet Intersection': ('120', '1', 'DC CCS2', 'https://evnavth.com/en/province/nonthaburi', 'directory'),
        'SUSCO Pak Kret': ('120', '2', 'DC CCS2', 'https://evnavth.com/en/province/nonthaburi', 'directory'),
        'One One Food Avenue (ถนนซอยสามัคคี)': ('55', '', 'DC CCS2 + AC Type2', 'https://chargethai.com/station/ea-205', 'directory'),
        'PTT At Park Power': ('120', '2', 'DC CCS2', 'https://evnavth.com/en/province/nonthaburi', 'directory'),
        'PT ท่าทราย 2': ('150', '', 'DC CCS2', 'https://egatev.egat.co.th/ev-maps/', 'operator_listing_head_count_conflict'),
        'Shell Changwattana Nonthaburi 180kW': ('180', '2', 'DC CCS2', 'https://find.shell.com/th/fuel/10041748-co-wannasuk-b13-changwattana-nbi/th_TH', 'operator_listing'),
    }
    stations = []
    for r in read('public_stations_within_5km.csv'):
        if r['name'] not in reviewed:
            continue
        kw, guns, summary, url, status = reviewed[r['name']]
        stations.append(dict(station_id=r['station_id'], province='Nonthaburi', name=r['name'],
                             operator=r['operator'], network=r['network'], lat=r['lat'], lon=r['lon'],
                             connector_summary=summary, power_summary=f'{kw} kW maximum listed',
                             guns=guns, max_kw=kw, source_url=url, source_type=status,
                             confidence='medium', verification_status='public_listing_needs_field_verification',
                             notes='Location from KML public listing; status, access and exact entrance require confirmation.'))
    assert len(stations) == len(reviewed)
    DATA.mkdir(exist_ok=True)
    write('poi_nonthaburi_seed.csv', list(poi[0]), poi)
    write('competitors_nonthaburi_seed.csv', list(stations[0]), stations)
    print('POIs', len(poi), 'station records', len(stations))


if __name__ == '__main__':
    main()
