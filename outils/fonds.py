#!/usr/bin/env python3
"""Catalogue des fonds de carte par région (fonds.json publié avec les fichiers), lu par l'application.

  fonds.py fiche CODE CARTE.pmtiles RELIEF.pmtiles > CODE.json
      Fiche d'une région de regions.json : nom, emprise, date, nom et taille des deux fichiers.
  fonds.py fusion ANCIEN.json DOSSIER_DES_FICHES > fonds.json
      Remplace dans l'ancien catalogue les régions refaites.
"""
import datetime
import json
import os
import sys


def fiche(code, carte, relief):
    with open('regions.json') as f:
        region = next(r for r in json.load(f) if r['code'] == code)
    fichier = lambda chemin: {'nom': os.path.basename(chemin), 'octets': os.path.getsize(chemin)}
    print(json.dumps({
        'code': code,
        'nom': region['nom'],
        'bbox': region['bbox'],
        'date': datetime.date.today().isoformat(),
        'carte': fichier(carte),
        'relief': fichier(relief),
    }, ensure_ascii=False))


def fusion(ancien, dossier):
    try:
        with open(ancien) as f:
            regions = {r['code']: r for r in json.load(f)}
    except (OSError, ValueError):
        regions = {}
    for name in sorted(os.listdir(dossier)):
        if name.endswith('.json'):
            with open(os.path.join(dossier, name)) as f:
                region = json.load(f)
            regions[region['code']] = region
    print(json.dumps(sorted(regions.values(), key=lambda r: r['nom']), ensure_ascii=False, separators=(',', ':')))


if __name__ == '__main__':
    if sys.argv[1] == 'fiche':
        fiche(*sys.argv[2:5])
    else:
        fusion(*sys.argv[2:4])
