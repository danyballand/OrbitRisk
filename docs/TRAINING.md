# Phase 23 — Préparer les données d’entraînement

[Ouvrir la vigne en Gironde en 2025](http://127.0.0.1:8000/map/?view=entrainement&crop=wine&zone=33&year=2025&target=drop_10)
dans **Évolutions → Entraînement**. L’écran relie les
[récoltes publiées](HARVESTS.md) aux observations de l’environnement.
Chaque ligne représente une culture, un département métropolitain et une
campagne. Une couleur par période indique les usages prévus pour les lignes
retenues. Le gris indique les lignes écartées. Clique sur une année puis
sur un département pour lire les variables et le motif d’une éventuelle
exclusion. **Télécharger ZIP** inclut toutes les campagnes de la culture
choisie. La recherche et le filtre de statut agissent seulement sur l’écran.

La [phase 24](FORECAST.md) utilise ces données pour entraîner deux modèles par cible et comparer leurs résultats à une référence simple dans la vue **Modèles**.

## Exemple de lecture

En Gironde au 1er juillet 2025, la fenêtre mensuelle s’arrête en mai. De
janvier à mai, le département cumule 382,36 mm de précipitations et sa
température moyenne est de 11,27 °C. Le NDVI estimé de mai vaut 0,694.
Le rendement déclaré ensuite atteint 34,95 hl/ha, contre une moyenne de
39,07 hl/ha en 2020–2024. Avec un écart de −10,54 %, la cible « Baisse
d’au moins 10 % » vaut 1. **Ce 1 décrit la récolte passée. Il ne représente
ni une probabilité ni une prévision.**

La base couvre les vins et moûts à partir de 2009 et quatre cultures
Agreste à partir de 2010. Les séries se terminent en 2025. Avec les 16
variables, la date simulée du 1er juillet et le test à partir de 2023,
voici les effectifs par cible. Les trois colonnes de découpage portent
sur la cible rendement. La dernière indique le nombre de baisses constatées
sur les campagnes pour lesquelles la cible binaire est calculable et les
variables sont valides.

| Culture | Publiées | Rendements retenus | Apprentissage | Validation | Test | Baisses ≥ 10 % / lignes retenues |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Vins et moûts | 1 473 | 1 357 | 1 001 | 87 | 269 | 293 / 871 |
| Blé tendre | 1 520 | 1 452 | 1 087 | 91 | 274 | 225 / 997 |
| Maïs grain | 1 520 | 1 424 | 1 066 | 89 | 269 | 303 / 976 |
| Pomme de terre de consommation | 1 520 | 1 458 | 1 093 | 91 | 274 | 166 / 1 003 |
| Carotte | 1 520 | 1 434 | 1 077 | 89 | 268 | 121 / 979 |
| **Total** | **7 553** | **7 125** | **5 324** | **447** | **1 354** | **1 108 / 4 826** |

Ces effectifs comptent des observations, sans pondération par la surface.
Un département dont la récolte est absente apparaît dans la liste avec le
statut « Absente » et ne produit aucune ligne artificielle. Les variables
d’environnement d’une année et d’un département sont communes aux cultures.

## Variables et calendrier

La date simulée est le premier jour du mois M, d’avril à août. Un mois
calendaire entier sépare la fin nominale des observations et cette date.
Par exemple, une simulation en juillet utilise la météo de janvier à mai
et la végétation d’avril et mai. Le [produit mensuel MYD13A3 de la NASA](https://www.earthdata.nasa.gov/data/catalog/lpcloud-myd13a3-061)
combine des composites de 16 jours qui peuvent chevaucher deux mois.
Cette marge réduit ce risque sans garantir le délai de publication.

Les calculs utilisent des [contours Etalab 2025 à 1 km](https://www.data.gouv.fr/datasets/contours-administratifs)
sous ODbL pour les 96 départements. Les limites sont fixes, les valeurs
couvrent l’ensemble du territoire. Il n’y a pas de masque des parcelles
cultivées. La végétation forestière et les zones urbaines peuvent donc
influencer les moyennes.

- **Météo, 6 variables.** [TerraClimate v1.1, Abatzoglou et al.](https://doi.org/10.5281/zenodo.23961197)
  sous CC BY 4.0, 19 584 mois départementaux à partir des mailles de 1/30°.
  Les surfaces d’intersection sont calculées en EPSG:6933. Température
  moyenne et rayonnement solaire journalier moyen sont pondérés par le
  nombre de jours. Précipitations et déficit hydrique sont cumulés.
  Température et pluie du dernier mois sont également fournies.
- **Végétation, 2 variables.** [NASA EOSDIS GIBS, MODIS Aqua](https://gibs.earthdata.nasa.gov/layer-metadata/v1.0/MODIS_Aqua_L3_NDVI_Monthly.json),
  510 images de janvier à juin sur 17 ans. Le NDVI est approximé par le
  milieu de 140 [classes de couleurs](https://gibs.earthdata.nasa.gov/colormaps/v1.3/MODIS_L3_NDVI.xml)
  sur la [grille de visualisation](https://nasa-gibs.github.io/gibs-api-docs/access-advanced-topics/)
  au pas de 9°/512. Les pixels transparents, dont le NDVI nul ou négatif,
  sont exclus. Les centres sont pondérés par le cosinus de la latitude.
  Le NDVI du dernier mois utilise ses pixels valides. Sa variation est
  calculée sur les seuls centres valides pendant les deux mois. Cette
  estimation ne bénéficie pas du contrôle qualité du produit scientifique natif.
- **Sol, 5 variables.** [ISRIC SoilGrids 2.0](https://isric.org/explore/soilgrids)
  sous CC BY 4.0. Prédictions fixes à 0–5 cm pour le pH, l’argile, le sable,
  le limon et le carbone organique. Grille source à 250 m, échantillonnée
  à 1/150° sur les centres communs aux cinq propriétés et pondérée par
  le cosinus de la latitude.
- **Relief, 3 variables.** [Copernicus DEM GLO-90](https://registry.opendata.aws/copernicus-dem/).
  Altitude moyenne de surface, pente moyenne et part de surface orientée
  au sud à 60° près sur une pente d’au moins 2°. Le dénominateur inclut
  les surfaces planes. Les centres terrestres ont un voisinage complet
  de 3 × 3 dans leur tuile. Pondération par surface de maille sur WGS84.
  Le modèle de surface peut inclure constructions et végétation.

> produced using Copernicus WorldDEM-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved

Une ligne requiert au moins 70 % de couverture pour chaque source active
et chacun des mois requis, y compris les pixels communs du NDVI. Hors
météo, il faut aussi au moins 10 centres valides. Ces seuils sont des
choix de préparation à tester. Si une source échoue, ses variables restent
vides et la ligne sort des matrices. Les motifs de rejet peuvent se cumuler.

## Cibles et prévention des fuites

Les récoltes proviennent des [Douanes](https://www.douane.gouv.fr/la-douane/opendata/mots-cles/recolte)
et d’[Agreste](https://agreste.agriculture.gouv.fr/agreste-web/disaron/SAA-SeriesLongues/detail/).
Les règles de conversion et les discontinuités sont décrites dans
[Récoltes](HARVESTS.md). Un rendement exige une surface strictement
positive et un volume connu. Un volume explicitement nul reste nul.

| Cible | Calcul |
| --- | --- |
| `yield_ha` | Volume / hectares, en hl/ha pour les vins et moûts et en t/ha pour les autres cultures |
| `change_pct` | 100 × (rendement annuel / référence − 1) |
| `drop_10` | 1 si rendement annuel ≤ 90 % de la référence, 0 sinon |

La référence est la moyenne arithmétique des cinq rendements des années
N−5 à N−1 pour ce département et cette culture. Elle doit être complète
et positive pour les deux dernières cibles. Les surfaces, volumes, dates
de notice, rendements passés ou présents, identifiants et références restent
hors des variables explicatives. Les surfaces inférieures à 10 ha sont
signalées pour étudier la sensibilité aux valeurs extrêmes.

Le découpage est chronologique pour l’ensemble des départements. L’année
qui précède le premier test sert à la validation. Les années antérieures
servent à l’apprentissage. Par défaut, on apprend jusqu’en 2021, on valide
sur 2022 et on réserve 2023–2025 au test. Les modèles et transformations
devront être ajustés sur l’apprentissage seul. Pour comparer deux sélections
de variables, garder les mêmes identifiants dans chaque partition. Pour
évaluer le transfert vers de nouveaux territoires, réserver aussi des
départements entiers. Les propriétés fixes peuvent identifier un département.

**Limite temporelle.** Les données sont rétrospectives. Les révisions
d’Agreste, les notices des Douanes, les reconstructions météo, les images
retraitées et les couches statiques ne permettent pas de certifier la
disponibilité effective à une date passée. Avec la vigne au 1er avril
2025, la notice 2024 est datée du 25 mai 2025. Cette validation ne pouvait
pas s’appuyer sur cette notice à la date simulée. Le diagnostic signale
les notices connues postérieures au début du test parmi les lignes retenues
d’apprentissage et de validation. Zéro alerte ne prouve pas la disponibilité.
Un backtest opérationnel demandera des versions datées et des délais par
source, y compris pour les cibles d’apprentissage. Le mois choisi devra
aussi précéder la récolte locale, qui peut commencer avant juillet.

## Export et utilisation hors ligne

L’API locale utilise la même clé et le même mode local que l’Atlas
(`ORBITRISK_LOCAL_WORLD=1`). Le JSON et le ZIP acceptent les mêmes paramètres.

```sh
curl -f -H "X-API-Key: $ORBITRISK_API_KEY" \
  'http://127.0.0.1:8000/v2/atlas/training.zip?crop=wine&target=drop_10&as_of=7&features=all&test_from=2023' \
  -o vigne.zip
```

| Paramètre | Valeurs acceptées | Défaut |
| --- | --- | --- |
| `crop` | `wine`, `wheat`, `maize`, `potato`, `carrot` | `wine` |
| `target` | `yield_ha`, `change_pct`, `drop_10` | `yield_ha` |
| `as_of` | Mois entier de 4 à 8 | 7 |
| `features` | `weather` seul, `satellite` avec météo, `site` avec météo, sol et relief, `all` pour les quatre groupes | `all` |
| `test_from` | Année de 2019 à 2025 | 2023 |

- `GET /v2/atlas/training` renvoie les observations avec variables, cibles,
  provenance et motifs d’exclusion. Filtrer sur `eligible` avant tout usage.
- `GET /v2/atlas/training.zip` contient `train`, `validation` et `test`.
  Chaque dossier comporte `X.csv`, `y.csv` et `index.csv` dans le même ordre,
  trié par année et code INSEE. Conserver les codes comme chaînes.
- `audit.csv` recense les lignes publiées et leurs contrôles, y compris
  les exclusions. Ce fichier contient la réponse et doit rester hors de X.
  `manifest.json` décrit les paramètres, unités, effectifs et versions.
  `sources.json` donne les adresses et empreintes des fichiers utilisés.

Pour lire une partition après extraction du ZIP dans le dossier courant,

```python
import pandas as pd

index = pd.read_csv("train/index.csv", dtype={"department": str})
X = pd.read_csv("train/X.csv")
y = pd.read_csv("train/y.csv").iloc[:, 0]
assert len(index) == len(X) == len(y)
assert index.id.is_unique and not X.isna().any().any() and not y.isna().any()
```

L’installation inclut les agrégats compressés dans `training.json.gz` et les
récoltes dans `harvest.json`. Les consultations ordinaires ne téléchargent
aucune source. La reconstruction suivante sollicite les fournisseurs en cas
de cache incomplet et écrit une archive distincte à contrôler avant remplacement.

```sh
python -m orbitrisk.catalog.training --output training-candidate.json.gz
```

L’empreinte des données environnementales porte sur le JSON décompressé.
La version de l’expérience combine les deux empreintes, les paramètres,
les colonnes et la version du schéma de calcul.
