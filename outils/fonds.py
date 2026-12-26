#!/usr/bin/env python3
"""Catalogue des fonds de carte par région (fonds.json publié avec les fichiers), lu par l'application.

  fonds.py choisir CATALOGUE.json INDEX.json [CODES] > a-faire.json
      Régions à fabriquer, avec les extraits Geofabrik qui les couvrent. Sans codes : celles qui manquent au
      catalogue ou dont l'emprise a changé. « tout » : toutes.
  fonds.py fiche CODE CARTE.pmtiles RELIEF.pmtiles > CODE.json
      Fiche d'une région de regions.json : nom, emprise, date, nom et taille des deux fichiers.
  fonds.py fusion ANCIEN.json DOSSIER_DES_FICHES > fonds.json
      Remplace dans l'ancien catalogue les régions refaites.
"""
import datetime
import json
import os
import sys


# Extraits de Geofabrik qui en réunissent d'autres.
REUNIONS = {'alps', 'dach', 'britain-and-ireland', 'great-britain', 'nordic-countries'}
# Les courbes de niveau lisent aussi les tuiles voisines.
MARGE = 0.1


def lire(chemin):
    try:
        with open(chemin) as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def choisir(catalogue, index, codes=''):
    from shapely.geometry import box, shape
    from shapely.ops import unary_union

    connues = {r['code']: r for r in lire(catalogue)}
    voulus = {c.strip() for c in codes.split(',') if c.strip()}
    regions = lire('regions.json')
    inconnus = voulus - {r['code'] for r in regions} - {'tout'}
    if inconnus:
        sys.exit(f'régions inconnues : {sorted(inconnus)}')
    entrees = [e for e in lire(index)['features'] if e['properties']['id'] not in REUNIONS]
    parents = {e['properties'].get('parent') for e in entrees}
    # Les plus petits extraits : ceux qui ne sont pas eux-mêmes découpés.
    feuilles = [(e['properties'], shape(e['geometry']).buffer(0)) for e in entrees
                if e['properties']['id'] not in parents and e.get('geometry')]
    choix = []
    for r in regions:
        connue = connues.get(r['code'], {})
        if voulus and not voulus & {r['code'], 'tout'} or not voulus and connue.get('bbox') == r['bbox']:
            continue
        o, s, e, n = r['bbox']
        zone = box(o - MARGE, s - MARGE, e + MARGE, n + MARGE)
        pris = [(p, g) for p, g in feuilles if g.intersects(zone)]
        couvert = unary_union([g for _, g in pris]).intersection(zone).area / zone.area
        print(f"{r['code']} : {couvert:.0%} de l'emprise, {', '.join(p['id'] for p, _ in pris)}", file=sys.stderr)
        if not pris:
            sys.exit(f"{r['code']} : aucun extrait")
        choix.append({**r, 'extraits': [p['urls']['pbf'] for p, _ in pris]})
    print(json.dumps(choix, ensure_ascii=False))


def fiche(code, carte, relief):
    with open('regions.json') as f:
        region = next(r for r in json.load(f) if r['code'] == code)
    fichier = lambda chemin: {'nom': os.path.basename(chemin), 'octets': os.path.getsize(chemin)}
    print(json.dumps({
        'code': code,
        'nom': region['nom'],
        'groupe': region['groupe'],
        'bbox': region['bbox'],
        'date': datetime.date.today().isoformat(),
        'carte': fichier(carte),
        'relief': fichier(relief),
    }, ensure_ascii=False))


def fusion(ancien, dossier):
    regions = {r['code']: r for r in lire(ancien)}
    for name in sorted(os.listdir(dossier)):
        if name.endswith('.json'):
            with open(os.path.join(dossier, name)) as f:
                region = json.load(f)
            regions[region['code']] = region
    # Nom et groupe à jour, dans l'ordre de regions.json ; une région retirée de la liste disparaît.
    regions = [{**regions[r['code']], 'nom': r['nom'], 'groupe': r['groupe']}
               for r in lire('regions.json') if r['code'] in regions]
    print(json.dumps(regions, ensure_ascii=False, separators=(',', ':')))


if __name__ == '__main__':
    if sys.argv[1] == 'choisir':
        choisir(*sys.argv[2:5])
    elif sys.argv[1] == 'fiche':
        fiche(*sys.argv[2:5])
    else:
        fusion(*sys.argv[2:4])
