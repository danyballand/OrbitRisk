# Phase 34 — Qu’aurait-on pu calculer le 1er juillet ?

**Pour la vigne, la fréquence historique des baisses fait mieux que les
deux modèles testés.** Sur 50 récoltes, l’erreur moyenne des probabilités
(score de Brier) est de 0,2449 avec la fréquence historique, de 0,2537
avec un seul carré satellite et de 0,2556 avec trois carrés. Une erreur
plus faible est préférable. Ce pilote ne justifie pas une alerte automatique.

Ouvrir [la Gironde en 2025](http://127.0.0.1:8000/map/?view=adate&crop=wine&zone=33&year=2025)
dans **Entraînement → À date**. Changer de date ou d’indice pour examiner
les trois vues de la même acquisition. L’écran sépare les signaux du 1er juillet,
la probabilité de baisse quand elle est calculable et le résultat publié ensuite.

À Saint-Magne-de-Castillon, la station de Bordeaux-Mérignac est distante
de 47,7 km. En mai 2025, la température est supérieure de 1,41 °C à la
médiane des six mois de mai retenus. Les indices de végétation et
d’humidité des trois zones dépassent aussi leurs médianes de 0,041
et 0,023. Seul le critère de chaleur est atteint. La règle ne déclenche
aucune alerte. Le modèle apprend sur 88 récoltes hors Nouvelle-Aquitaine
et estime le risque à 19,5 % avec trois zones. Le rendement viticole de
Gironde baisse finalement de 10,5 %.

La [phase 35](SPRING.md) étend le suivi à mars et avril et teste l’apport de la pluie, du gel, de la chaleur et des trajectoires de végétation et d’humidité.

## Les données disponibles à chaque échéance

La date de prévision est le 1er juillet à 00 h UTC, avec des observations
jusqu’au 31 mai. Une édition datée du 1er juillet ou après est écartée, tout
comme une date de version inconnue. La date de mesure seule ne suffit pas.

| Campagne | Créneaux datés à temps sur 60 | Créneaux assez clairs sur les trois zones | Départements avec un signal sur 30 |
| --- | ---: | ---: | ---: |
| 2022 | 0 | 0 | 0 |
| 2023 | 49 | 30 | 20 |
| 2024 | 59 | 17 | 15 |
| 2025 | 60 | 52 | 28 |
| Ensemble | 168 | 99 | 63 |

Sur les 120 couples département et campagne, 30 sont écartés faute
d’édition satellite datée à temps, 23 faute de couverture commune et 4
pour données météo insuffisantes après le contrôle satellite. Une absence
de signal reste distincte d’une décision de ne pas alerter.

**En 2022, toutes les notices de mai archivées sont postérieures à
l’échéance.** Une édition plus ancienne a pu exister. Le test porte sur
les versions retrouvées, sans inventer leur première date de publication.
Le catalogue de départ conserve les deux acquisitions choisies par la
[phase 33](FIELDS.md). Lorsqu’une version manque, on retire la date.
L’historique complet des autres scènes proposées à l’époque reste inconnu.

### Trois zones et une station par département

- Le centre de chacun des 30 sites est fixé pour toute la période.
  On lui ajoute deux carrés disjoints de 2,56 km de côté, décalés de 6
  ou 10 km en projection UTM. Les décalages sont fixes, inscrits dans
  `dated_collect.py` et les emprises vérifiées sur les
  [contours Etalab de 2019](https://etalab-datasets.geo.data.gouv.fr/contours-administratifs/2019/geojson/departements-1000m.geojson).
  Aucun rendement ni masque annuel ne sert à choisir les zones voisines.
- Les 480 créneaux de mai 2018–2025 correspondent à 366 scènes distinctes
  de [Sentinel-2 L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a).
  On a lu 1 440 fenêtres, dont 960 nouvelles. La date de version est la
  plus tardive des dates de création et de modification STAC et des quatre
  [dates de modification S3](https://docs.aws.amazon.com/AmazonS3/latest/API/API_HeadObject.html)
  des objets B04, B08, B11 et SCL. Les en-têtes et empreintes sont conservés.
- Le calcul des NDVI et NDMI reprend la [grille de la phase 33](FIELDS.md).
  Chaque zone doit offrir au moins 25 cellules claires de 20 m et 60 %
  de couverture le même jour. On compare la zone centrale à la moyenne
  des trois zones à poids égaux sur les mêmes dates admissibles. Les deux
  quinzaines ont le même poids si elles sont toutes deux utilisables.
- Pour chaque centre, on sélectionne la station la plus proche parmi 42
  stations métropolitaines actives en mai 2018. Les positions proviennent
  des [enregistrements NOAA ISD de 2018](https://www.ncei.noaa.gov/pub/data/noaa/2018/),
  datés du 5 décembre 2020. Les 18 stations retenues restent fixes. Elles
  se trouvent à 8,1 à 88 km des centres, avec une médiane de 47,3 km.
- La température moyenne est calculée sur les relevés toutes les trois
  heures de l’[archive SYNOP de Météo-France](https://www.data.gouv.fr/datasets/archive-synop-omm).
  Il faut 90 % des 248 relevés, au moins quatre par jour et 25 par horaire
  UTC sur le mois. Aucun remplacement n’est effectué. Sur les 240 mois
  associés aux centres, 231 franchissent ces seuils.

## Deux questions distinctes

### Le territoire présente-t-il des anomalies ?

Les cinq cultures partagent un même indicateur territorial indépendant
des récoltes. Au moins deux mois de mai antérieurs avec données complètes
sont nécessaires. À chaque échéance on recalcule la médiane de chaque
variable sur les années disponibles depuis 2018. Une version trop tardive
pour juillet 2022 peut ainsi entrer dans la référence en juillet 2024 si
sa date de version le permet.

La chaleur seule déclenche une vigilance dès +1 °C. Avec les images, deux
des trois conditions doivent être atteintes. On retient une température au
moins 1 °C au-dessus de la médiane, un NDVI au moins 0,05 en dessous ou un
NDMI au moins 0,05 en dessous. Ces seuils sont exploratoires. Ils restent
fixes sur les quatre campagnes. Les trois règles sont évaluées sur les
mêmes cas, y compris pour la référence météo.

| Récolte vérifiée ensuite | Cas évalués | Baisses réelles | Repérées par la chaleur seule | Repérées avec 1 zone | Repérées avec 3 zones | Fausses alertes avec 3 zones |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Vigne | 50 | 21 | 4 | 1 | 0 | 2 |
| Blé tendre | 63 | 10 | 1 | 3 | 2 | 0 |
| Maïs grain | 63 | 8 | 2 | 0 | 0 | 2 |
| Pomme de terre de consommation | 63 | 2 | 0 | 0 | 0 | 2 |
| Carotte | 63 | 6 | 0 | 1 | 0 | 2 |

Ces 302 récoltes départementales avec un résultat vérifiable réutilisent
63 observations territoriales. Elles ne constituent donc pas 302 expériences
indépendantes. Le rendement par hectare doit être inférieur ou égal à
90 % de la moyenne des cinq récoltes antérieures pour compter comme baisse.

**À échantillon commun avec la phase 33**, on retrouve 136 récoltes dont
25 baisses. La règle à une zone en repère 3 pour 7 fausses alertes, celle
à trois zones en repère 2 pour 3 fausses alertes. Le modèle rétrospectif
sur parcelles de la phase 33 en repérait 4 pour 5 fausses alertes au seuil
de 50 %. Les variables et les algorithmes ont aussi changé. Cet écart ne
mesure donc pas le seul effet de la date des données. La jointure est faite
après émission des signaux, dans `matched.csv`.

### Peut-on estimer une probabilité propre à une culture ?

Les [17 classeurs viticoles des Douanes](https://www.douane.gouv.fr/la-douane/opendata/mots-cles/recolte)
sont vérifiés par empreinte. On retient pour chaque fichier la plus tardive
des dates de notice et de modification HTTP. Par exemple, la version de
2021 porte une notice du 28 février 2022 et une modification du 10 mai
2024. Un exemple d’apprentissage de 2021 est donc exclu en juillet 2023.

Pour la vigne, les deux régressions logistiques utilisent la température
de mai et les niveaux NDVI et NDMI, avec une ou trois zones. Toute la
région évaluée est retirée. L’apprentissage utilise uniquement des années
jusqu’à N−2 et les six rendements nécessaires à chaque étiquette doivent
être datés à temps. On exige dix exemples, deux campagnes et les deux
classes. La standardisation est ajustée dans chaque entraînement avec
C = 0,1. La référence est la fréquence des baisses dans ce même échantillon.

| Échéance | Cas évalués | Fréquence historique | Une zone | Trois zones |
| --- | ---: | ---: | ---: | ---: |
| Juillet 2023 | 14 | 0,0920 | 0,0989 | 0,1054 |
| Juillet 2024 | 14 | 0,3519 | 0,3359 | 0,3327 |
| Juillet 2025 | 22 | 0,2742 | 0,2998 | 0,3022 |
| Ensemble | 50 | 0,2449 | 0,2537 | 0,2556 |

Les colonnes donnent le score de Brier, moyenne des erreurs de probabilité
au carré. L’amélioration de 2024 ne se retrouve pas sur les autres années.
Le fichier [Agreste SAA](HARVESTS.md) des quatre autres cultures est
une édition définitive arrêtée en octobre 2026. Aucune probabilité supervisée
n’est publiée pour elles. Les valeurs finales servent à vérifier les décisions
après coup, jamais à les produire.

## Pourquoi avoir écarté le parcellaire annuel ?

Les copies WFS du [registre parcellaire](PARCEL_SCENES.md) n’ont pas de
date de version suffisamment documentée pour le rejeu. L’audit séparé
`rotation.csv` compare le masque du site central deux ans auparavant et
celui de la campagne, y compris les cultures absentes. Pour chaque culture
on divise la somme des cellules communes par celle des anciennes cellules.

| Culture | Part des anciennes cellules encore consacrées à la culture |
| --- | ---: |
| Vigne | 84,2 % |
| Blé tendre | 51,9 % |
| Maïs | 49,3 % |
| Pomme de terre | 8,3 % |
| Carotte | 1,1 % |

Même un ancien masque disponible à temps peut donc décrire d’autres
cultures. Les carrés utilisés ici mélangent plusieurs types de couverture.
La distance des stations, les nuages, le faible nombre d’années observables
et les dates réelles de récolte rarement documentées limitent l’interprétation.
L’expérience ne mesure pas un délai d’anticipation garanti avant la récolte.

## Reproduire et auditer

Le paquet inclut `dated.zip`. Pour exporter les résultats sans réseau
depuis le dépôt avec l’environnement Python du projet, exécuter

```sh
python scripts/dated_benchmark.py --output reports/phase34
```

Ouvrir `bilan.html`. La première date commune exploitable de chaque mois
est illustrée en NDVI. L’application montre les deux dates et les deux
indices. Les fichiers CSV consolidés incluent les décisions sur les images,
les prévisions et leurs exclusions, les bilans, les rotations et les cas
communs à la phase précédente. Dans chaque ZIP par culture, `folds.json`
décrit les entraînements, `observations.json` les séries avant filtrage et
`sources.json` les éditions. Les 270 GeoTIFF communs aux cinq cultures
contiennent quatre bandes à 20 m, NDVI puis NDMI par quinzaine.
Appliquer `code × 0,01 − 1` hors valeur 255. Les créneaux tardifs restent
vides. Les statistiques sont calculées avant l’arrondi des images.

L’API locale authentifiée expose `GET /v2/dated/{crop}`, son suffixe
`/export` et `/image/{code}/{year}/{half}/{position}/{index}.png`.
Les positions 0, 1 et 2 correspondent au centre et aux deux voisins.
Une image trop tardive renvoie HTTP 404.

Pour reconstruire depuis les sources, utiliser l’option Python `forecast`
et les commandes suivantes. La collecte réseau complète les caches. Les
indices STAC des sites d’origine doivent correspondre à l’édition de la
phase 33. Une révision du fournisseur peut empêcher une reproduction exacte.

```sh
python -m orbitrisk.catalog.season_collect --fields
python -m orbitrisk.catalog.dated_collect
python -m orbitrisk.catalog.dated_assets
python -m orbitrisk.catalog.dated_weather
python -m orbitrisk.catalog.dated_build --verify
```

Les répertoires sont configurables par `ORBITRISK_SERIES_CACHE`,
`ORBITRISK_DATED_CACHE`, `ORBITRISK_ASSETS_CACHE` et
`ORBITRISK_WEATHER_CACHE`. Ajouter `--check-wine` à la dernière commande
pour revérifier en ligne les classeurs viticoles. Sans `--verify`, la
dernière commande remplace l’archive locale après construction complète.
Les données contiennent des produits Copernicus Sentinel modifiés de
2018 à 2025, des observations Météo-France et NOAA, des déclarations
RPG IGN / ASP et des statistiques des Douanes et d’Agreste.
