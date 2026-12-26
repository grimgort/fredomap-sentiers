# Sentiers par pays pour FredoMap

Fichiers de sentiers de randonnée tirés d'OpenStreetMap, un par pays, lus par l'application
[FredoMap](https://github.com/grimgort/fredoMap) : en ligne carreau par carreau, ou téléchargés en entier
pour s'en servir sans réseau.

- `pays.json` : la liste des pays fabriqués et leur extrait Geofabrik. Ajouter un pays = ajouter une ligne.
- `outils/construire.py` : extrait OSM → archive PMTiles au zoom 11 ; chaque tuile contient, en JSON
  compressé, les éléments qu'Overpass renverrait à l'application (itinéraires `route=hiking`, chemins
  `sac_scale`, refuges avec leur téléphone et leur site, eau, cols…) et la liste des chemins qui sont des routes.
- `outils/catalogue.py` : catalogue `pays.json` publié (taille, date, frontière simplifiée, voisins).
- `.github/workflows/sentiers.yml` : tout refait le 2 de chaque mois, ou à la demande (Actions › Sentiers
  par pays › Run workflow, avec éventuellement une liste de codes).

Les fichiers sont dans la Release [`donnees`](../../releases/tag/donnees) :
`https://github.com/grimgort/fredomap-sentiers/releases/download/donnees/sentiers-fr.pmtiles`, etc.

La Release [`donnees-pro`](../../releases/tag/donnees-pro) a les mêmes fichiers sans les itinéraires balisés
(`construire.py --sans-itineraires`) : c'est elle que lit l'édition Pro de l'application, faite pour être vendue.

## Fonds de carte par région

- `regions.json` : la liste des régions, leur groupe et leur emprise.
- `.github/workflows/fonds.yml` : fabrique les régions qui manquent quand la liste change, ou celles demandées.
  Les extraits Geofabrik nécessaires sont trouvés d'après l'emprise.
- `outils/fonds.py` : catalogue `fonds.json`.

Dans la Release [`fonds`](../../releases/tag/fonds) : `carte-<région>.pmtiles` (OpenStreetMap au schéma
OpenMapTiles, fait par Planetiler), `relief-<région>.pmtiles` (Mapterhorn, jusqu'au zoom 12) et
`sources-relief.json` (organismes et licences du relief, à citer). Un fichier doit rester sous 2 Go.

Données © les contributeurs d'OpenStreetMap, licence [ODbL](https://opendatacommons.org/licenses/odbl/).
