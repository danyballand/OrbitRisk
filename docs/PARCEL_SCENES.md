# Phase 26 — Mesurer la végétation à l’intérieur des parcelles

[Ouvrir le blé tendre à Villars en mai 2025](http://127.0.0.1:8000/map/?view=parcelles&crop=wheat&zone=28&year=2025)
dans **Évolutions → Entraînement → Parcelles**.
Passe de la zone entière à la culture, clique sur un contour ou sélectionne
une parcelle dans la liste. Choisis ensuite une autre campagne sur la courbe.
La carte représente un indice de végétation calculé à partir du rouge et du
proche infrarouge. Les pixels gris bleuté sont écartés.

Le 16 mai 2025, la zone de Villars présente un NDVI moyen de **0,662**.
Sur les **18 665 pixels** à l’intérieur des 16 parcelles de blé tendre,
la moyenne atteint **0,853**. Le [17 mai 2024](http://127.0.0.1:8000/map/?view=parcelles&crop=wheat&zone=28&year=2024),
53 % seulement de la zone étaient exploitables. La scène est visible pour
inspection et exclue du test.

## Ce que les résultats permettent de dire

**Sur le blé, le masque améliore le score de risque sur les cinq campagnes
testées.** L’amélioration globale est de 8,8 % par rapport à la même image
sans masque. Sur la vigne, le score se dégrade de 1,0 %. Les données ne
permettent pas de généraliser ce gain à toutes les cultures ou régions.

| Méthode au 1er juillet | Brier blé tendre | Brier vigne |
| --- | ---: | ---: |
| Fréquence des baisses en apprentissage | 0,15059 | 0,26836 |
| Météo seule | 0,16134 | 0,26844 |
| Météo et NDVI MODIS départemental | 0,15980 | 0,26200 |
| Météo et NDVI Sentinel-2 de la zone entière | 0,15874 | **0,25575** |
| Météo et NDVI Sentinel-2 de la culture | **0,14483** | 0,25841 |

Le score de Brier est la moyenne des carrés des écarts entre les
probabilités et les observations binaires. Une valeur plus faible indique
une meilleure estimation du risque. Le gain publié compare uniquement les
deux dernières lignes du tableau, à date, capteur et observations identiques.

**Les alertes restent peu sensibles.** Au seuil fixe de 50 %, le modèle
utilisant les parcelles de blé détecte 1 baisse sur 20, avec 0 fausse alerte
sur 108 observations. Sur la vigne, il en détecte 3 sur 21, avec 2 fausses
alertes sur 47 observations. Le volume de données est faible, et les sites
d’une même année peuvent subir les mêmes phénomènes climatiques.

| Campagne | Cas de blé | Baisses réelles | Détectées avec les parcelles | Écart de Brier, zone moins culture |
| --- | ---: | ---: | ---: | ---: |
| 2021 | 23 | 1 | 0 | +0,00095 |
| 2022 | 19 | 5 | 1 | +0,03488 |
| 2023 | 26 | 2 | 0 | +0,00569 |
| 2024 | 17 | 12 | 0 | +0,02689 |
| 2025 | 23 | 0 | 0 | +0,00922 |

L’objectif reste la baisse d’au moins 10 % du **rendement départemental**
par rapport à la moyenne des cinq campagnes précédentes. Un rendement
individuel ne peut pas être déduit de ces résultats. Une seule image de mai
ne décrit pas toute la saison. Un NDVI élevé peut notamment dépendre du
stade de développement et de la date de prise de vue.

## Périmètre du pilote

Les [30 centres fixes](../src/orbitrisk/catalog/parcel_sites.py) ont été
choisis pour couvrir des zones de cultures variées en métropole. Le nom
de commune correspond au centre du carré, selon [API Géo](https://geo.api.gouv.fr/decoupage-administratif/communes).
Un carré de 2,56 km de côté représente environ 655 hectares. Il peut traverser
une limite communale. L’échantillon ne constitue pas un recensement national.
Chaque site dispose de huit images de mai de 2018 à 2025, soit 240 fenêtres
d’images. Plusieurs fenêtres peuvent appartenir à la même acquisition.

| Culture déclarée | Codes retenus | Sites avec au moins une parcelle | Sites-années exploitables | Parcelles-campagnes affichées |
| --- | --- | ---: | ---: | ---: |
| Blé tendre | BTH, BTP | 28 | 184 | 4 677 |
| Vigne | VRC | 10 | 77 | 7 697 |
| Maïs | MIS | 23 | 144 | 2 243 |
| Pomme de terre | PTC | 15 | 69 | 545 |
| Carotte | CAR | 8 | 29 | 63 |

Une parcelle visible peut ne couvrir qu’une partie du champ. Les identifiants
RPG sont propres à chaque campagne. Le tableau compte des observations,
y compris celles des scènes écartées. Un site peut figurer dans plusieurs
lignes. Les codes MIS et PTC ne garantissent pas la destination de la
production, notamment pour le maïs grain et l’ensilage. La carotte est peu
représentée. Ces trois cultures restent accessibles pour l’exploration.
Les surfaces de vigne déclarées ne garantissent pas toutes un usage vinicole.

## Construction de chaque observation

1. Lire les parcelles de la campagne dans le [registre parcellaire graphique IGN / ASP](https://www.data.gouv.fr/datasets/rpg)
   via le [WFS Géoplateforme](https://data.geopf.fr/wfs/ows?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetCapabilities).
   Contrôler le millésime de la couche, les codes, la projection Lambert-93
   et le nombre de résultats. L’alias mobile RPG.LATEST doit confirmer 2025
   dans son titre avant toute utilisation pour cette année.
2. Chercher les images [Sentinel-2 L2A sur Earth Search](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a)
   du mois de mai. Trier par couverture nuageuse de la tuile, proximité du
   15 mai puis identifiant. Retenir la première acquisition avec au moins
   90 % de pixels exploitables sur la zone. À défaut, prendre la meilleure
   des quatre premières dates distinctes exploitables. La sélection ignore
   le niveau du NDVI et les rendements.
3. Lire les fenêtres des bandes B04 et B08 à 10 m. Contrôler les grilles
   et les corrections radiométriques. Écarter les décalages ambigus.
   Rééchantillonner la [classification SCL](https://custom-scripts.sentinel-hub.com/custom-scripts/sentinel-2/scene-classification/)
   de 20 à 10 m au plus proche voisin. Conserver végétation, sol et eau
   (classes 4, 5, 6). Écarter les valeurs absentes, les réflectances
   négatives et les dénominateurs nuls. Calculer le [NDVI](https://custom-scripts.sentinel-hub.com/custom-scripts/sentinel-2/ndvi/)
   par pixel avec (B08 − B04) / (B08 + B04).
4. Reprojeter les parcelles en UTM dans la grille Sentinel. Retirer 10 m
   à l’intérieur des limites avant de découper au bord du carré. Retenir
   les pixels dont le centre tombe dans une seule parcelle. Écarter les
   chevauchements ambigus. Les contours SVG sont simplifiés pour l’affichage.
   Le calcul utilise les géométries avant simplification.
5. Agréger les pixels valides avec un poids identique par pixel. Exiger au
   moins 100 pixels de culture exploitables, soit environ 1 ha, et une
   couverture exploitable d’au moins 70 % sur la culture et sur la zone.
   Ces seuils sont des choix de ce pilote. La couverture nuageuse et la
   taille des parcelles influencent la sélection.

## Protocole temporel et limites

Les [modèles de la phase 24](FORECAST.md) et les contrôles de la
[phase 25](BACKTEST.md) sont repris pour le 1er juillet de 2021 à 2025.
À chaque simulation, les quatre forêts de 96 arbres utilisent exactement
les mêmes couples département et année en apprentissage et en test. On
utilise six variables météo de janvier à mai et, selon la variante, un
unique indice de mai. La moyenne MODIS mensuelle et le cliché local
Sentinel diffèrent à la fois par leur période, leur capteur et leur emprise.
Les scores nationaux de la phase précédente portent sur un autre échantillon.

Les récoltes d’apprentissage vont de 2018 à N−2. Il faut au moins dix
observations, deux années et les deux classes. Les contrôles des notices
s’appliquent aussi aux cinq récoltes nécessaires au calcul de chaque cible.
Les dates de diffusion inconnues restent comptabilisées. Le modèle
n’utilise aucune des récoltes de la campagne évaluée pour son apprentissage.

**Le masque de l’année est connu après coup.** Par exemple,
[l’IGN a annoncé le RPG 2025 en octobre 2026](https://cartes.gouv.fr/aide/fr/partenaires/ign/generalites-ign/actualites/2026-10-rpg2025/).
On ne pouvait donc pas présumer disposer de cette édition au 1er juillet
2025. Les images et données météo peuvent aussi avoir été retraitées.
L’expérience mesure ce que change la connaissance de la culture. Une
prévision en conditions réelles exigerait un masque produit ou communiqué
avant la date limite et une validation indépendante. Pour une culture
annuelle, un contour de l’année précédente ne garantit pas la même culture.

## Téléchargement et reproduction

Le service local lit l’archive embarquée et fonctionne sans compte satellite.
Les trois routes utilisent la clé `X-API-Key` avec `ORBITRISK_LOCAL_WORLD=1`.

- `GET /v2/atlas/parcel-scenes?crop=wheat` fournit mesures, contours, critères et scores.
- `GET /v2/atlas/parcel-image?crop=wheat&department=28&year=2025` rend l’image NDVI en PNG.
- `GET /v2/atlas/parcel-scenes.zip?crop=wheat` télécharge les fichiers de la culture.

Chaque ZIP contient les scènes et parcelles en CSV, les empreintes et
sources dans `sources.json` et les paramètres et mesures dans `manifest.json`.
Pour le blé et la vigne, il contient aussi les probabilités des modèles et
les scores annuels. La colonne `department_ndvi` de `predictions.csv` est
la probabilité issue du modèle avec MODIS. Le champ `department` est le
code du département. Les codes doivent être lus comme du texte.

Les GeoTIFF conservent leur projection UTM. La première bande représente le
NDVI arrondi au centième (valeur brute × 0,01 − 1, valeur absente 255).
Un lecteur qui applique déjà l’échelle et le décalage donne directement
le NDVI. La seconde bande conserve le masque de culture, avec 1 à
l’intérieur et 0 ailleurs, indépendamment de la présence des nuages.
Les moyennes publiées sont calculées avant la quantification du GeoTIFF.

Pour rejouer les évaluations hors connexion après installation des dépendances
et produire les cinq ZIP et le tableau comparatif, utiliser ces commandes.

```sh
python -m pip install -e ".[forecast]" "scikit-learn==1.8.0"
python scripts/parcel_benchmark.py --output reports/phase26
```

Pour reconstruire aussi les observations, la collecte suivante utilise
le réseau et conserve les entrées dans `data/cache/parcel-scenes`.
La dernière commande remplace l’archive embarquée après une construction
complète. Les catalogues distants peuvent évoluer. Conserver les entrées
brutes pour rejouer exactement la même édition.

```sh
python -m orbitrisk.catalog.parcel_collect rpg
python -m orbitrisk.catalog.parcel_collect image
python -m orbitrisk.catalog.parcel_build
```

Les images contiennent des données Copernicus Sentinel modifiées (2018–2025).
Les déclarations agricoles proviennent du RPG IGN / ASP sous Licence
Ouverte 2.0. Consulter les [sources météo et MODIS](TRAINING.md) et les
[séries de récoltes](HARVESTS.md) pour les autres données.
