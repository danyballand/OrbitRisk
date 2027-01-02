# Phase 20 — Atlas agricole régional

Ouvre [Évolutions → Atlas](http://127.0.0.1:8000/map/?view=atlas). L’atlas sert à
repérer où le climat s’est rapproché ou éloigné d’un profil agricole, puis à
examiner les observations de chaque maille. Les couches issues de Sentinel-2
fournissent une seconde lecture du territoire, indépendante du score.

La [phase 21](ATLAS_SITE.md) ajoute une option **Sol, relief et soleil**
et une compatibilité multicritère. Cette page décrit le calcul climatique
d’origine, toujours disponible dans le menu **Indicateur**.

## Première exploration

1. Choisis **Nouvelle étude** si un rapport est déjà ouvert. Sélectionne
   **Bretagne**, conserve 1981–2025 et **Occupation du sol**, puis lance l’analyse.
   Le premier passage demande une connexion Internet. Une fois la collecte
   lancée, tu peux quitter l’onglet et y revenir.
2. Choisis **Vigne · pinot noir**, **Compatibilité climatique**, **10 ans**
   et la référence 1981–1990. La période observée se règle sous la carte.
   La carte **Évolution** compare la période observée à la référence.
   La carte **Valeurs** donne les moyennes de la période observée.
3. Lance la lecture pour décaler la seconde fenêtre d’un an par étape. Les
   deux périodes ont la même durée et ne se chevauchent pas. Deux images
   successives de l’animation peuvent donc partager neuf années sur dix.
4. Clique sur une maille pour lire ses séries. **Étudier ce point dans
   Satellite et météo** ouvre le [module ponctuel](WORLD.md) sur un point
   intérieur de la maille, jusqu’à la dernière année observée. Le lien prépare
   le formulaire et attend que tu lances la recherche. Pour une fin de période
   avant 2018, seule la météo ponctuelle est proposée.
5. Pour comprendre un écart, compare **Température de saison**, **Pluie
   annuelle** et **Déficit hydrique de saison**. Teste ensuite **Régler** pour
   modifier les plages cibles et le poids de chaque critère. Le profil de
   départ est une hypothèse à examiner.
6. Passe à **Part de cultures**, **Part de bâti** ou **Part d’eau**. Le
   calendrier s’adapte aux années satellite disponibles entre 2017 et 2023.
   Avec une seule année, seule la vue des valeurs est disponible.

## Exemple calculé sur les données du premier essai

Les températures ci-dessous sont les moyennes d’avril à octobre. La colonne
« Mailles » inclut toutes les intersections de surface positive. Les moyennes
utilisent seulement les cellules dont les observations sont complètes. Les
écarts sont calculés avant arrondi.

| Territoire | Mailles | 1981–1990 | 2016–2025 | Écart |
| --- | ---: | ---: | ---: | ---: |
| Bretagne | 3 276 | 14,20 °C | 15,26 °C | +1,06 °C |
| Gironde | 1 176 | 17,28 °C | 18,44 °C | +1,16 °C |
| Marne | 1 009 | 14,21 °C | 16,04 °C | +1,84 °C |

En Bretagne, le score climatique du profil pinot noir par défaut gagne plus de deux points sur
57,1 % de la surface comparable et en perd plus de deux sur 15,1 %. Les deux
points correspondent à une convention d’affichage. La différence entre
deux décennies ne constitue pas un test de tendance.

L’essai dans la Serra Gaúcha au Brésil porte sur un rectangle entre 52° et
51° O, de 29,65° à 28,65° S, soit 930 mailles. Pour la vigne, la saison
d’octobre à avril est rattachée à l’année d’avril. Le rectangle sert à
vérifier le passage entre deux années civiles et ne représente pas une
délimitation officielle de la région.

## Étendue et découpage

Les boutons utilisent les [contours Etalab 2025 simplifiés à 1 km](https://etalab-datasets.geo.data.gouv.fr/contours-administratifs/2025/geojson/),
région 53 et départements 33 et 51. L’auto-intersection du contour breton a
été réparée avant inclusion dans `web/src/atlasAreas.json`. Le contour reste
fixe dans le temps. Les limites simplifiées influencent surtout le littoral.

Pour une autre zone, trace le contour sur la carte, importe un fichier GeoJSON
ou reprends le polygone déjà sélectionné dans la carte cadastrale. Le formulaire
accepte un Polygon ou MultiPolygon, nu ou dans une Feature, en coordonnées
WGS84 [longitude, latitude]. La limite est de 8 Mo, 10 000 sommets, 6° par
axe et 23 000 mailles dans le rectangle englobant. La latitude doit rester
entre 56,56° S et 81,53° N. Sépare les zones traversant l’antiméridien.
Le fond local vient de [Natural Earth](https://www.naturalearthdata.com/).
**Plan en ligne** demande des tuiles à [OpenStreetMap](https://www.openstreetmap.org/copyright).

La grille suit les indices natifs de TerraClimate au 1/30° (environ 3,7 km
nord-sud, largeur variable selon la latitude). Le service place ses centres
1/7200° au sud et à l’ouest des centres théoriques. Le lecteur vérifie ce
décalage et le documente dans les métadonnées. OrbitRisk découpe la grille
nominale sur le contour, conserve îles et trous et calcule les surfaces en
projection équivalente EPSG:6933. Une parcelle minuscule ne gagne pas de
précision météo par ce découpage.

Pour chaque indicateur, seules les mailles renseignées chaque année de son
archive sélectionnée entrent dans la moyenne territoriale et les répartitions
de surfaces. La contribution d’une maille est proportionnelle à sa surface
dans le contour. Les mailles exclues apparaissent en gris. Une lacune
n’entre jamais dans le calcul comme un zéro.

## Climat et profils

[TerraClimate v1.1](https://www.climatologylab.org/terraclimate.html),
[Abatzoglou et coll., CC BY 4.0](https://doi.org/10.5281/zenodo.23961197),
fournit les variables mensuelles de cette vue régionale. La période retenue
est 1981–2025. Les valeurs sont modélisées et interpolées. Les évolutions
locales peuvent refléter des signaux à une échelle plus large.

- La température moyenne mensuelle vaut `(tmin + tmax) / 2`. La moyenne de la
  saison pondère chaque mois par son nombre de jours, année bissextile comprise.
- Les précipitations `ppt` sont cumulées de janvier à décembre de l’année
  affichée. Dans l’hémisphère Sud, cette convention inclut des mois après la
  récolte. L’indicateur décrit le climat de l’année entière.
- Le déficit hydrique climatique `def` est cumulé sur la saison. Il peut évoluer
  différemment des pluies annuelles. Cette couche permet d’examiner l’équilibre
  hydrique régional sans estimer les besoins d’irrigation d’une parcelle.

| Profil initial | Température moyenne | Pluie annuelle | Saison Nord | Saison Sud |
| --- | ---: | ---: | --- | --- |
| Vigne · pinot noir | 14–16 °C | 700–850 mm | avril–octobre | octobre–avril |
| Vigne · plage large | 13–21 °C | 700–850 mm | avril–octobre | octobre–avril |
| Pomme de terre | 15–20 °C | 500–800 mm | avril–juillet | octobre–janvier |
| Carotte | 15–24 °C | 600–1 200 mm | avril–juillet | octobre–janvier |

Les plages s’inspirent des travaux de [Gregory Jones sur la vigne](https://ives-openscience.eu/wp-content/uploads/2023/03/Climate_Grape_Wine_Jones.pdf)
et des fiches FAO EcoCrop sur [Vitis vinifera](https://ecocrop.apps.fao.org/ecocrop/srv/en/dataSheet?id=2160),
[Solanum tuberosum](https://ecocrop.apps.fao.org/ecocrop/srv/en/dataSheet?id=1971)
et [Daucus carota](https://ecocrop.apps.fao.org/ecocrop/srv/en/dataSheet?id=871).
Les calendriers et leur application par hémisphère sont simplifiés. Ils sont
particulièrement incertains sous les tropiques.

Chaque année et pour chaque maille, `dT` et `dP` désignent la distance à la
plage de température et de pluie, nulle dans la plage. Avec un poids de
température `w` sur 100, le calcul est le suivant.

```text
score = w × max(0, 1 − dT / 4) + (100 − w) × max(0, 1 − dP / 400)
```

OrbitRisk moyenne ensuite les scores annuels de la fenêtre. Le poids initial
de 70 % et les pénalités à 4 °C et 400 mm sont des choix exploratoires.
Le score climatique ignore notamment les sols, le gel tardif, les maladies, les extrêmes
journaliers, l’irrigation et les pratiques agricoles. Il ne prédit ni le
rendement ni la qualité du vin. Le déficit hydrique et les observations
satellite sont consultables séparément pour confronter cette hypothèse
climatique à d’autres données.

## Occupation du sol issue de Sentinel-2

OrbitRisk lit les aperçus à environ 160 m des classifications annuelles à
10 m [Impact Observatory V2, CC BY 4.0](https://planetarycomputer.microsoft.com/dataset/io-lulc-annual-v02).
Ces données donnent des estimations des classes de surface. Une même classe
peut regrouper plusieurs cultures ou diverses infrastructures.

Chaque maille entière comporte une grille régulière de 23 × 23 centres
échantillonnés au plus proche voisin. Les centres situés hors du contour ou
invalides au moins une année sont exclus. Les parts de cultures, bâti et
eau expriment le pourcentage des centres restants. Il faut au moins dix
centres valides et 70 % de couverture commune des centres intérieurs.
Plusieurs centres peuvent correspondre au même pixel source. Le résultat
reste une approximation et un changement de classe peut provenir de la
classification. Les photos datées à examiner séparément dans le module
ponctuel couvrent un carré de 1,28 km autour du point choisi.

## Fichiers et démarrage

Le **CSV** donne une ligne par maille avec surface, point intérieur, paramètres,
périodes, mesures moyennes, écart et série annuelle de l’indicateur actif.
Le **GeoJSON** ajoute la géométrie des mailles découpées et la provenance.
Pour les couches satellite, les écarts sont exprimés en points de pourcentage.
Les colonnes `samples` et `coverage` se rapportent uniquement au satellite.
L’historique conserve les observations. Les réglages personnalisés figurent
dans les exports et sont réinitialisés à la réouverture.

Après [installation](MAP.md), recompile l’interface et démarre un seul
processus local depuis la racine du dépôt.

```sh
(cd web && npm ci && npm run build)
ORBITRISK_ENV=local ORBITRISK_LOCAL_WORLD=1 uvicorn orbitrisk.api.main:app --host 127.0.0.1 --port 8000
```

Sur le Mac configuré, le lanceur `scripts/cadastre-local serve` active déjà
cette option. L’API vérifie la clé `X-API-Key` et un accès local.

| Route | Usage |
| --- | --- |
| `POST /v2/atlas/job` | Étude avec `name`, `zone` (Feature), `start`, `end`, `land` et `site` (booléens) |
| `GET /v2/atlas/job` | Progression du calcul régional unique |
| `DELETE /v2/atlas/job/{id}` | Arrêt après les lectures en cours |
| `GET /v2/atlas/reports` | Historique des rapports locaux |
| `GET /v2/atlas/reports/{id}` | Géométries, mesures et provenance |

Les fournisseurs reçoivent les emprises et périodes des sous-grilles
ou les noms des tuiles à lire. Le cache des sources sous `data/cache/atlas/`
et les rapports compressés sous `data/processed/atlas/` sont exclus de Git.
Un échec de la couche satellite laisse les données climatiques accessibles
avec un avertissement. Une nouvelle étude peut réutiliser les données en cache.
