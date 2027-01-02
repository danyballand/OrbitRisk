# Phases 60 et 61 · Jusqu’où peut-on se fier à la carte mondiale ?

[Ouvrir les territoires dans l’Observatoire](http://127.0.0.1:8000/map/?view=observatoire&tab=territoires&profile=pinot&year=2025&cell=3688).
La carte montre où les conditions de température et de pluie se sont
rapprochées d’un profil agricole sur 44 saisons. Les contrôles régionaux
servent à vérifier comment la réponse change quand on affine l’analyse.

## Phase 60 · Lire la carte

1. Choisir le pinot noir, la vigne à plage large, la pomme de terre ou la carotte.
   La carte part de la maille contenant Dinard. La liste des pays aide à se
   repérer. Elle ne sert pas à calculer des statistiques nationales.
2. Choisir **Évolution du score** ou **Score climatique** et avancer d’une
   décennie à la suivante. La période de référence est 1982–1991.
   La lecture décale la fenêtre de dix saisons d’un an par étape. La
   première comparaison sans chevauchement avec la référence finit en 2001.
3. Cliquer sur une maille colorée, utiliser les flèches du clavier ou choisir
   son centre dans la liste. Les boutons de zoom et le glissement de la carte
   permettent d’inspecter les mailles voisines. Un carré peut traverser une
   côte ou une frontière. Une maille grise manque de données comparables.
4. Essayer les [zones de recul sur le profil pinot noir](http://127.0.0.1:8000/map/?view=observatoire&tab=territoires&layer=persistent&profile=pinot&cell=4049).
   Dans **Changements persistants**, la période est fixe. Le classement
   regroupe les mailles voisines qui franchissent le seuil dans le même sens
   dans les six comparaisons. Sélectionner une zone pour voir son contour,
   la surface étudiée et son changement moyen.
5. Descendre jusqu’au tableau **Le résultat dépend-il de l’échelle ?**.
   Cliquer sur un territoire ou un point pour en retrouver la maille. Pour
   les régions, la carte se centre sur la maille la plus représentée dans la
   surface commune. Le tableau utilise toutes les mailles qui la recouvrent.

Les [données CRU-TS et le filtre des stations](EARTH_GRID.md) et les
[règles de persistance et de voisinage](EARTH_SHIFT.md) sont détaillés
séparément. La grille de 2° est une vue d’ensemble. Elle couvre 43,99 % de
la surface terrestre modélisée après le filtre. Les changements portent sur
la compatibilité climatique estimée, sans mesurer la présence des cultures,
les sols, les pratiques agricoles, la qualité de la production ou les récoltes.

Les noms des pays sont des repères issus de
[Natural Earth, Admin 0 à 1:110 millions](https://www.naturalearthdata.com/downloads/110m-cultural-vectors/110m-admin-0-countries/).
On utilise le pays qui contient le plus de centres de pixels de 0,5° dans
la maille de 2°, indépendamment de la couverture météo. Les contours
généralisés peuvent manquer de petites îles.

## Phase 61 · Comparer deux échelles sur une même surface

Le tableau donne le changement du score moyen du pinot noir entre 1982–1991
et 2016–2025, avec un poids de 70 % pour la température. Les colonnes de
scores sont en points sur 100. La couverture se rapporte au contour régional.

| Territoire | Mailles fines retenues | Couverture | CRU-TS 2° | TerraClimate 1/30° |
| --- | ---: | ---: | ---: | ---: |
| Bretagne | 3 256 sur 3 276 | 99,93 % | −8,14 | +1,35 |
| Gironde | 1 168 sur 1 176 | 99,63 % | −28,18 | −25,69 |
| Marne | 1 009 sur 1 009 | 100 % | −1,66 | −3,24 |
| Serra Gaúcha, fenêtre pilote | 930 sur 930 | 100 % | −1,37 | −0,84 |

**Les deux estimations divergent en Bretagne.** Le recul du pinot noir
observé sur la carte mondiale ne se retrouve pas dans l’étude plus fine.
Pour la [carotte](http://127.0.0.1:8000/map/?view=observatoire&tab=territoires&profile=carrot&cell=3688),
les mêmes terres bretonnes gagnent 17,86 points sur la carte mondiale et
17,35 dans l’Atlas. Le choix du profil modifie donc aussi la conclusion.

Les quatre empreintes proviennent de l’[Atlas de la phase 20](ATLAS.md).
Le dernier territoire est une fenêtre de recherche au Brésil. Pour chaque
maille de 1/30°, le code de grille détermine directement le pixel CRU de
0,5° et la maille de 2° qui l’englobent. Les limites nominales sont alignées.
Le calcul conserve uniquement les surfaces où le pixel CRU passe le filtre
des stations et les deux températures saisonnières et la pluie de
TerraClimate sont renseignées pendant les 44 années.

On applique le même barème annuel aux deux produits, chacun à sa résolution
d’étude. On pondère ensuite chaque écart par la surface de la maille fine
intersectée avec le contour de l’Atlas. Le score CRU reste celui de la
maille de 2° entière, y compris si elle déborde du territoire. La comparaison
ne crée donc aucune observation fine à partir de la grille mondiale.
L’écart absolu moyen donne le même poids à chacun des quatre territoires.

### Contrôle aux points NASA POWER

Sur les [28 points de la phase 53](CLIMATE_SHIFT.md), 24 sont dans un
pixel CRU retenu. Kōfu, Yinchuan, Paarl et Otago central restent sans
comparaison. Pour le pinot noir, l’écart absolu moyen entre les changements
de score des deux produits est de 8,92 points sur les 24 cas. Chaque point
a le même poids. Un point POWER représente lui aussi une maille météorologique.
Les échelles, la construction des données et la couverture diffèrent.
Ce contrôle ne permet pas de désigner une source comme vérité de terrain.

## Accès aux données et reproduction

Le lanceur local expose les routes authentifiées
`GET /v2/observatory/earth` et `GET /v2/observatory/earth/export`.
Le ZIP contient le manifeste, les contrôles d’intégrité, les séries annuelles,
les zones et les comparaisons en CSV, les carrés de 2° en GeoJSON et cinq
GeoTIFF géoréférencés. Les champs et unités sont décrits dans `LIRE.txt`.
Le rapport autonome et ses quatorze téléchargements se reconstruisent à partir
des archives du projet, sans requête aux fournisseurs.

```sh
python -m orbitrisk.catalog.earth_grid_build
python -m pytest -q tests/unit/test_earth*.py tests/unit/test_observatory.py
python scripts/observatory_benchmark.py --output reports/phases67-71
```

Pour reconstruire aussi la référence régionale, il faut les quatre entrées
de la base SQLite locale de l’Atlas identifiées dans
`earth_reference_build.py`, GDAL avec `ogr2ogr` et
[l’archive Natural Earth](https://naturalearth.s3.amazonaws.com/110m_cultural/ne_110m_admin_0_countries.zip).
La commande ci-dessous écrit une seconde archive pour comparaison.

```sh
python -m orbitrisk.catalog.earth_reference_build ne_110m_admin_0_countries.zip --output /tmp/earth_reference.zip
cmp /tmp/earth_reference.zip src/orbitrisk/catalog/earth_reference.zip
```

Les données issues de [CRU-TS v4.10](https://crudata.uea.ac.uk/cru/data/hrg/cru_ts_4.10/)
sont attribuées à la Climatic Research Unit, University of East Anglia.
La base dérivée CRU-TS relève de l’ODbL 1.0, les contenus de la DbCL 1.0.
Les références originales et les empreintes des fichiers sont conservées.
