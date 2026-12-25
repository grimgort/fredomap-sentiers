#!/usr/bin/env python3
"""Fabrique le fichier de sentiers d'un pays pour FredoMap.

Entrée : un extrait OpenStreetMap (.osm.pbf, déjà réduit par `osmium tags-filter`).
Sortie : une archive PMTiles dont chaque tuile, au zoom 11 (carreaux d'une quinzaine de km), contient
en JSON compressé les éléments qu'Overpass renverrait à l'application pour ce carreau : relations
« route=hiking » (seulement leurs chemins qui touchent le carreau), chemins cotés (« sac_scale ») et
points utiles (refuges, avec téléphone et site, eau, cols…). Pour gagner de la place, chaque géométrie n'y figure qu'une fois :

  {"v": 2, "g": {"<id du chemin>": [lon0, lat0, dlon1, dlat1, ...]}, "e": [éléments],
   "r": [ids des chemins qui sont des routes]}

Coordonnées en entiers de 1e-5 degré, puis écarts au point précédent. Un chemin coté porte
`"g": id` au lieu de `geometry`, et les membres d'une relation sont la liste des ids de chemins.
« r » (toujours présent, même vide) : routes ouvertes aux voitures et chemins goudronnés, que l'application
sait éviter dans sa recherche de boucles.

Avec `--sans-itineraires` (édition Pro de l'application) : aucune relation, donc ni itinéraire balisé ni chemin qui n'y
figure que pour cela, et aucun nom sur les chemins cotés (« GR 10 » s'y lit parfois).

Usage : construire.py extrait.osm.pbf sortie.pmtiles [--sans-itineraires]
"""
import gzip
import json
import math
import sys
from collections import defaultdict

import osmium
from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import Writer

Z = 11
N = 2**Z
SCALE = 100_000  # 1e-5 degré, environ 1 m

POI_TAGS = {
    'natural': {'saddle', 'spring'},
    'mountain_pass': {'yes'},
    'tourism': {'alpine_hut', 'wilderness_hut', 'viewpoint', 'camp_site'},
    'amenity': {'shelter', 'drinking_water', 'parking'},
    'waterway': {'waterfall'},
}
# Les nœuds seulement pour ces clés (comme la requête Overpass).
NODE_ONLY = {'natural', 'mountain_pass', 'waterway'}
KEEP_TAGS = {'route', 'ref', 'name', 'highway', 'sac_scale', 'tourism', 'amenity', 'shelter_type',
             'natural', 'mountain_pass', 'waterway', 'ele'}
# Pour réserver : seulement sur les refuges et cabanes, ailleurs ce serait du poids pour rien.
HUTS = {'alpine_hut', 'wilderness_hut'}
HUT_TAGS = {'phone', 'contact:phone', 'mobile', 'contact:mobile', 'website', 'contact:website',
            'email', 'contact:email', 'capacity', 'opening_hours'}

# Une route : ouverte aux voitures, sauf si son sol est dit naturel ; ou une piste, un chemin goudronné.
ROADS = {'motorway', 'trunk', 'primary', 'secondary', 'tertiary', 'unclassified', 'residential', 'living_street',
         'road', 'service', 'motorway_link', 'trunk_link', 'primary_link', 'secondary_link', 'tertiary_link'}
TRACKS = {'track', 'path', 'bridleway', 'cycleway'}
PAVED = {'asphalt', 'paved', 'concrete', 'chipseal', 'concrete:plates', 'concrete:lanes'}
UNPAVED = {'unpaved', 'ground', 'dirt', 'earth', 'grass', 'gravel', 'fine_gravel', 'compacted', 'pebblestone',
           'sand', 'mud', 'rock', 'stone', 'woodchips'}


def is_road(tags):
    highway, surface = tags.get('highway'), tags.get('surface')
    return (highway in ROADS and surface not in UNPAVED) or (highway in TRACKS and surface in PAVED)


def tile_of(lon, lat):
    x = min(N - 1, max(0, int((lon + 180) / 360 * N)))
    r = math.radians(max(-85.0, min(85.0, lat)))
    y = min(N - 1, max(0, int((1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * N)))
    return x, y


def tiles_of_line(points):
    tiles = set()
    for x, y in points:
        tiles.add(tile_of(x / SCALE, y / SCALE))
    return tiles


def poi(tags, node):
    for key, values in POI_TAGS.items():
        if tags.get(key) in values and (node or key not in NODE_ONLY):
            return True
    return False


def kept(tags):
    wanted = KEEP_TAGS | HUT_TAGS if tags.get('tourism') in HUTS else KEEP_TAGS
    return {k: v for k, v in tags if k in wanted}


class Relations(osmium.SimpleHandler):
    """Premier passage : les relations de randonnée et leurs chemins."""

    def __init__(self):
        super().__init__()
        self.routes = {}
        self.members = set()

    def relation(self, r):
        if r.tags.get('route') != 'hiking':
            return
        ways = [(m.ref, m.role) for m in r.members if m.type == 'w']
        self.routes[r.id] = (kept(r.tags), ways)
        self.members.update(ref for ref, _ in ways)


class Ways(osmium.SimpleHandler):
    """Second passage, avec les positions des nœuds : chemins et points utiles."""

    def __init__(self, members, named):
        super().__init__()
        self.members = members
        self.named = named
        self.geometry = {}  # chemins des relations
        self.roads = set()
        self.tiles = defaultdict(list)  # (x, y) -> éléments

    def node(self, n):
        tags = n.tags
        if len(tags) and poi(tags, True) and n.location.valid():
            lon, lat = round(n.location.lon, 5), round(n.location.lat, 5)
            self.tiles[tile_of(lon, lat)].append({'type': 'node', 'id': n.id, 'lat': lat, 'lon': lon, 'tags': kept(tags)})

    def way(self, w):
        points = [(round(nd.location.lon * SCALE), round(nd.location.lat * SCALE)) for nd in w.nodes if nd.location.valid()]
        if not points:
            return
        tags = w.tags
        if w.id in self.members:
            self.geometry[w.id] = points
        if tags.get('highway') and tags.get('sac_scale') and len(points) > 1:
            self.geometry[w.id] = points
            tags_here = kept(tags)
            if not self.named:
                tags_here.pop('name', None)
                tags_here.pop('ref', None)
            element = {'type': 'way', 'id': w.id, 'tags': tags_here, 'g': w.id}
            for t in tiles_of_line(points):
                self.tiles[t].append(element)
        if w.id in self.geometry and is_road(tags):
            self.roads.add(w.id)
        if poi(tags, False):
            lon = round(sum(p[0] for p in points) / len(points) / SCALE, 5)
            lat = round(sum(p[1] for p in points) / len(points) / SCALE, 5)
            self.tiles[tile_of(lon, lat)].append({'type': 'way', 'id': w.id, 'center': {'lat': lat, 'lon': lon}, 'tags': kept(tags)})


def packed(points):
    """Entiers, puis écarts au point précédent : petits nombres, bien compressés."""
    out, px, py = [], 0, 0
    for x, y in points:
        out += [x - px, y - py]
        px, py = x, y
    return out


def geometry_ids(element):
    if element['type'] == 'relation':
        return element['members']
    return [element['g']] if 'g' in element else []


def main(source, target, routes=True):
    relations = Relations()
    if routes:
        relations.apply_file(source)
    ways = Ways(relations.members, named=routes)
    ways.apply_file(source, locations=True, idx='flex_mem')
    tiles = ways.tiles
    # Une relation par carreau, avec ses seuls chemins qui le touchent.
    for rid, (tags, members) in relations.routes.items():
        per_tile = defaultdict(list)
        for ref, _role in members:
            points = ways.geometry.get(ref)
            if not points or len(points) < 2:
                continue
            for t in tiles_of_line(points):
                per_tile[t].append(ref)
        for t, members_here in per_tile.items():
            tiles[t].append({'type': 'relation', 'id': rid, 'tags': tags, 'members': members_here})

    lons, lats, total = [], [], 0
    with open(target, 'wb') as f:
        writer = Writer(f)
        for (x, y) in sorted(tiles, key=lambda t: zxy_to_tileid(Z, t[0], t[1])):
            elements = tiles[(x, y)]
            used = {i for e in elements for i in geometry_ids(e)}
            content = {'v': 2, 'g': {str(i): packed(ways.geometry[i]) for i in sorted(used)}, 'e': elements,
                       'r': sorted(used & ways.roads)}
            data = gzip.compress(json.dumps(content, separators=(',', ':'), ensure_ascii=False).encode(), 9, mtime=0)
            total += len(data)
            writer.write_tile(zxy_to_tileid(Z, x, y), data)
            lons += [x / N * 360 - 180, (x + 1) / N * 360 - 180]
            lats += [math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * yy / N)))) for yy in (y, y + 1)]
        if not tiles:
            raise SystemExit('aucun sentier trouvé')
        e7 = lambda v: int(round(v * 1e7))
        writer.finalize(
            {
                'tile_type': TileType.UNKNOWN,
                'tile_compression': Compression.GZIP,
                'min_lon_e7': e7(min(lons)), 'min_lat_e7': e7(min(lats)),
                'max_lon_e7': e7(max(lons)), 'max_lat_e7': e7(max(lats)),
                'center_zoom': Z, 'center_lon_e7': e7((min(lons) + max(lons)) / 2),
                'center_lat_e7': e7((min(lats) + max(lats)) / 2),
            },
            {'name': 'Sentiers FredoMap', 'format': 'fredomap-sentiers-v2', 'attribution': '© OpenStreetMap contributors (ODbL)'},
        )
    print(f'{len(tiles)} carreaux, {len(relations.routes)} itinéraires, {total / 1e6:.1f} Mo de données', file=sys.stderr)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], routes='--sans-itineraires' not in sys.argv[3:])
