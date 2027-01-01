# Phase 57 — Quelles terres peut-on comparer de 1982 à 2025 ?

[Ouvrir les territoires de l’observatoire](http://127.0.0.1:8000/map/?view=observatoire&tab=territoires&profile=pinot&cell=4049).
La carte utilise une grille de 2° de latitude sur 2° de longitude.
Elle compare **44 saisons sur une surface fixe**. La source climatique
couvre des terres sur six continents. L’exigence d’une série soutenue par
des stations sur toute la période limite l’étude à **43,99 %** de la surface
terrestre représentée dans la source.

| Domaine | Mailles avec terre | Mailles comparables | Terre du modèle (km²) | Surface retenue (km²) |
| --- | ---: | ---: | ---: | ---: |
| Hémisphère Nord | 4 079 | 2 176 | 108 100 630 | 51 310 767 |
| Hémisphère Sud | 1 140 | 422 | 38 276 218 | 13 082 126 |
| Total | 5 219 | 2 598 | 146 376 849 | 64 392 893 |

Les surfaces sont arrondies après calcul. Une maille peut contenir de la
mer ou des terres écartées. Par exemple, la maille 4049 entre 2° O et 0°,
44° N et 46° N, contient Bordeaux. Le modèle classe 12 de ses 16 pixels
comme terrestres. Les 12 passent le contrôle. Sa couverture de 100 %
porte donc sur 26 227 km². Elle ne signifie ni que chaque point a sa propre
station ni que le climat est uniforme dans ce rectangle.

## Contrôle des stations et sélection géographique

Les champs mensuels de [CRU-TS v4.10](https://crudata.uea.ac.uk/cru/data/hrg/cru_ts_4.10/)
sont des estimations interpolées sur une grille de 0,5°. À chaque pixel
et pour chaque mois, le nombre de stations ayant contribué à la valeur
accompagne la mesure. Une valeur climatique peut être présente même si
ce nombre est nul. Le simple contrôle des valeurs manquantes ne suffit donc
pas à établir qu’un apport d’observations existe au cours du temps.

1. Lire les 20 archives ASCII de 1981 à 2025, en vérifiant leurs empreintes,
   les dimensions, les plages physiques et la stabilité du masque terrestre
   entre les mois, variables et fichiers. Les données commencent au sud.
   Les valeurs `-999` désignent les pixels hors du masque.
2. Sur les 67 420 pixels terrestres, conserver un pixel uniquement s’il y a
   au moins une station contributrice pour chacun des **528 mois de pluie**
   et des **308 mois de température de la saison longue**. Ce seul ensemble
   sert aux quatre profils, y compris ceux dont la saison est courte.
   Les 31 615 pixels retenus ne changent jamais en cours de comparaison.
3. Grouper les pixels par carrés de 4 × 4. Les centres des mailles vont de
   89° N à 89° S et de 179° O à 179° E. Le poids d’un pixel est proportionnel
   à la différence des sinus de ses latitudes nord et sud. Le calcul de
   surface utilise une sphère de rayon 6 371,0088 km.
4. Si aucun pixel ne passe le contrôle, conserver une absence de valeur.
   Parmi les 2 598 mailles exploitables, 624 ne gardent qu’une partie des
   terres initiales. Le calcul des moyennes utilise uniquement la surface
   effectivement retenue. Les 1 974 autres conservent tous leurs pixels
   terrestres.

Les stations contributrices peuvent changer et être distantes. La règle
écarte davantage les régions peu instrumentées, notamment en Afrique et en
Océanie. Elle entraîne un biais de sélection important. Une part de surface
calculée dans cet échantillon ne s’extrapole pas à toutes les terres du monde.
L’absence de résultat ne dit rien du potentiel agricole local.

## Calendriers, unités et interprétation

Les fichiers de température (`tmp`) et de précipitations (`pre`) sont
exprimés en dixièmes de degré Celsius et en dixièmes de millimètre. La
température moyenne de saison pondère chaque mois par son nombre de jours.
L’année désigne celle du dernier mois de la saison.

| Saison | Nord | Sud |
| --- | --- | --- |
| Longue, vigne | avril à octobre | octobre précédent à avril |
| Courte, pomme de terre et carotte | avril à juillet | octobre précédent à janvier |

La première saison australe commence en octobre 1981. Le cumul de pluie
couvre l’année civile affichée pour les deux hémisphères. Il comprend donc
des mois postérieurs à la fin de la saison. Ces calculs rétrospectifs ne
sont pas des prévisions disponibles le jour de la récolte.

Les [phases 58 et 59](EARTH_SHIFT.md) appliquent les barèmes aux conditions
moyennes de chaque maille. L’[étude ponctuelle](CLIMATE_SHIFT.md) utilise
NASA POWER et l’[atlas régional](ATLAS.md) utilise TerraClimate. Les trois
sources ont des résolutions et des méthodes différentes. Le score d’une
maille de 2° ne peut pas valider le rendement d’une parcelle.

## Vérification et reproduction

Le paquet contient `earth_grid.zip`. Les couches `long.npy`, `short.npy` et
`rain.npy` contiennent les moyennes annuelles de température de saison
et les cumuls annuels de pluie, en 44 × 90 × 180 valeurs. Les absences
sont codées `NaN`. Le masque `support.npy` contient 360 × 720 pixels source.
Les codes 0, 1 et 2 désignent respectivement les pixels hors emprise, les
terres écartées et les terres retenues. Les tableaux embarqués sont rangés
du nord au sud et de l’ouest à l’est. Le fichier `sources.json` fournit
les liens d’origine, les empreintes des fichiers et les conventions.

Avec l’environnement Python du projet, ces commandes contrôlent l’archive
et les algorithmes sans accès au réseau.

```sh
python -m orbitrisk.catalog.earth_grid_build
python -m pytest -q tests/unit/test_earth_grid.py
```

Le contrôle intégral recalcule chaque couche à partir des 20 fichiers
de la version figée et la compare octet par octet à l’édition fournie.

```sh
python -m orbitrisk.catalog.earth_grid_build --cache "$HOME/Library/Caches/OrbitRisk/cru-ts-4.10"
```

Sur une autre machine, l’option explicite `--collect` permet d’acquérir les
fichiers absents du cache depuis le fournisseur (environ 164 Mo). Une
empreinte différente interrompt le calcul. L’option `--output copie.zip`
écrit une copie une fois la comparaison réussie.

## Attribution et licence de la base climatique

Les données proviennent de **CRU-TS v4.10, Climatic Research Unit,
University of East Anglia**. [Harris, Osborn, Jones et Lister (2020)](https://doi.org/10.1038/s41597-020-0453-3)
décrivent la méthode d’interpolation. Les données climatiques et la base
dérivée par sélection et agrégation sont proposées sous
[Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
Les contenus individuels relèvent de la
[Database Contents License 1.0](https://opendatacommons.org/licenses/dbcl/1-0/).
Conserver ces mentions avec les données et leurs dérivés.
