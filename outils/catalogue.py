#!/usr/bin/env python3
"""Catalogue des pays (pays.json publié avec les fichiers), lu par l'application.

  catalogue.py fiche CODE NOM FRONTIERE.poly FICHIER.pmtiles > CODE.json
      Fiche d'un pays : nom, taille, date, emprise et frontière simplifiée.
  catalogue.py fusion ANCIEN.json DOSSIER_DES_FICHES > pays.json
      Ajoute les fiches nouvelles à l'ancien catalogue, puis calcule les voisins.
"""
import datetime
import json
import os
import sys

from shapely.geometry import MultiPolygon, Polygon, mapping, shape

SIMPLIFY = 0.02  # degrés : environ 2 km, assez pour savoir dans quel pays on est
NEIGHBOUR = 0.05  # frontières à moins de 5 km l'une de l'autre


def read_poly(path):
    """Format .poly d'Osmosis (Geofabrik) : anneaux, les trous commencent par « ! »."""
    outers, holes, ring, name = [], [], None, None
    with open(path) as f:
        lines = [l.strip() for l in f][1:]
    for line in lines:
        if not line:
            continue
        if ring is None:
            if line == 'END':
                break
            name, ring = line, []
        elif line == 'END':
            (holes if name.startswith('!') else outers).append(ring)
            ring = None
        else:
            lon, lat = map(float, line.split()[:2])
            ring.append((lon, lat))
    polys = [Polygon(o) for o in outers]
    geom = MultiPolygon(polys) if len(polys) > 1 else polys[0]
    for h in holes:
        geom = geom.difference(Polygon(h))
    return geom


def fiche(code, nom, poly, fichier):
    geom = read_poly(poly).simplify(SIMPLIFY, preserve_topology=True)
    print(json.dumps({
        'code': code,
        'nom': nom,
        'fichier': os.path.basename(fichier),
        'octets': os.path.getsize(fichier),
        'date': datetime.date.today().isoformat(),
        'bbox': [round(v, 4) for v in geom.bounds],
        'frontiere': json.loads(json.dumps(mapping(geom), default=list)),
    }, ensure_ascii=False))


def round_coords(value):
    if isinstance(value, float):
        return round(value, 3)
    if isinstance(value, (list, tuple)):
        return [round_coords(v) for v in value]
    return value


def fusion(ancien, dossier):
    try:
        with open(ancien) as f:
            pays = {p['code']: p for p in json.load(f)}
    except (OSError, ValueError):
        pays = {}
    for name in sorted(os.listdir(dossier)):
        if name.endswith('.json'):
            with open(os.path.join(dossier, name)) as f:
                p = json.load(f)
            pays[p['code']] = p
    shapes = {c: shape(p['frontiere']).buffer(0) for c, p in pays.items()}
    for c, p in pays.items():
        p['frontiere']['coordinates'] = round_coords(p['frontiere']['coordinates'])
        p['voisins'] = sorted(o for o in pays if o != c and shapes[c].distance(shapes[o]) < NEIGHBOUR)
    print(json.dumps(sorted(pays.values(), key=lambda p: p['nom']), ensure_ascii=False, separators=(',', ':')))


if __name__ == '__main__':
    if sys.argv[1] == 'fiche':
        fiche(*sys.argv[2:6])
    else:
        fusion(*sys.argv[2:4])
