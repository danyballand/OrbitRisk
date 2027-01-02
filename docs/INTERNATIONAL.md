# Phases 77 à 81 · La météo aide-t-elle à estimer les rendements d’un autre pays ?

[Comparer le maïs au Brésil et en France en 2025](http://127.0.0.1:8000/map/?view=observatoire&tab=monde&crop=maize&iso=BRA&peer=FRA&year=2025&method=specific)
ou ouvrir `bilan.html` hors ligne. Au Brésil, la moyenne de 2019 à 2023
était de **5,45 t/ha**. La tendance des pays étrangers portait cette estimation
à **5,88 t/ha**. Le modèle météo par culture donnait **5,81 t/ha**, avec
les données climatiques arrêtées au 28 février. La FAO indique **6,38 t/ha**.
Sur cette récolte, la tendance seule approchait donc mieux le résultat.

## Lire la carte et les essais

- Sélectionner la culture, deux pays et une campagne. La carte montre au choix
  la valeur FAO, la simulation, la variation FAO par rapport à la moyenne
  locale ou l’erreur signée (simulation moins valeur FAO). Le gris indique une
  valeur manquante. Certains petits territoires sont accessibles par la liste
  uniquement. La courbe conserve les interruptions de la série 1981–2025.
- Cliquer sur un modèle dans le bilan pour mettre à jour les deux simulations
  et la carte des erreurs. Le bilan permet d’isoler une année, le premier
  pays ou les seules vérifications classées officielles. Ce dernier filtre
  porte sur la cible évaluée. Les données d’apprentissage restent identiques.
- Sélectionner une barre du graphique de stabilité. Un gain positif indique
  une baisse d’erreur absolue moyenne par rapport à la tendance étrangère
  sans météo. Le bilan général pondère chaque récolte vérifiable de la même
  façon. Une grande surface cultivée ne donne aucun poids supplémentaire.

## Résultats rétrospectifs de 2005 à 2025

Les [séries FAOSTAT](GLOBAL_HARVEST.md) contiennent **27 372 valeurs**
dans 186 pays et territoires. Une fois les contrôles appliqués,
**6 674** cas disposent d’une simulation commune aux cinq méthodes.
Les **6 665** cas vérifiables concernent 137 pays et territoires, dont
5 929 cas marqués officiels. Les neuf simulations sans rendement de
vérification restent dans les exports. Une unité est un triplet pays,
culture et année. Les colonnes d’erreur sont en tonnes par hectare.
Plus l’erreur absolue moyenne est faible, meilleure est l’estimation.

| Culture | Pays évalués | Cas vérifiés | Moyenne locale | Tendance étrangère | Température et pluie | Météo par culture | Avec le pays cible |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Blé | 94 | 1 850 | 0,3891 | 0,3708 | 0,3767 | 0,3752 | 0,3746 |
| Maïs | 110 | 1 923 | 0,6078 | 0,5792 | 0,5805 | 0,5697 | 0,5678 |
| Riz | 83 | 1 398 | 0,3930 | 0,3740 | 0,3781 | 0,3811 | 0,3800 |
| Soja | 32 | 597 | 0,2308 | 0,2256 | 0,2248 | 0,2273 | 0,2259 |
| Pomme de terre | 50 | 897 | 2,0189 | 2,0029 | 2,0037 | 2,0148 | 2,0122 |

**Le gain du maïs dépend de 2022.** Pour cette culture, la météo spécialisée
réduit l’erreur de 1,65 % par rapport à la tendance étrangère seule.
Sur les 1 742 vérifications officielles, la réduction atteint 2,08 %.
Le modèle fait mieux dans 11 campagnes sur 21 et 53 pays sur 110.
En retirant les vérifications de 2022 du bilan, sans réentraîner les
modèles, la réduction globale tombe à 0,009 %. Les quatre autres cultures
ne montrent aucun gain moyen du modèle spécialisé sur cette même référence.
Ces écarts descriptifs ne prouvent ni un effet causal ni une performance future.

## Calendriers, météo et date de décision

La phase 78 reconstruit les [calendriers régionaux SAGE](GLOBAL_CALENDAR.md).
La phase 79 affecte les centres des mailles climatiques de 0,5° aux pays du
fond [Natural Earth](https://www.naturalearthdata.com/). Les frontières
restent fixes, avec des approximations aux frontières et sur les îles.
La saison d’un pays est celle du mois de récolte dominant en hectares
historiques couverts par un calendrier. S’il y a égalité, le premier mois
dans l’année est retenu.

1. Garder les mailles dont la récolte tombe à un mois ou moins de ce mois
   dominant dans la même année civile. Chaque maille commence à son mois
   de semis, éventuellement l’année précédente. Un semis et une récolte
   le même mois ne permettent pas de définir la saison.
2. Fixer la décision au premier jour du mois qui précède la récolte
   dominante. Ne conserver que les mois entiers antérieurs à cette date,
   entre deux et onze mois. Pour une récolte de janvier, la météo se
   termine donc en novembre de l’année précédente.
3. Exiger les mêmes pixels sur la saison et les dix précédentes. Chaque
   mois doit être appuyé par au moins une station pour la pluie et une pour
   la température, avec une évapotranspiration potentielle disponible.
   Il faut au moins trois pixels et 40 % des hectares du cycle sélectionné.
   Ce pourcentage ne représente pas la couverture de tout le territoire.
4. Calculer par maille la température moyenne pondérée par le nombre de jours,
   la plus chaude des moyennes mensuelles, la pluie cumulée et la somme
   mensuelle de `max(évapotranspiration potentielle − pluie, 0)`. Agréger
   chaque grandeur par les hectares historiques des pixels communs, puis
   soustraire la moyenne des dix saisons précédentes. Le déficit décrit
   la demande climatique. Il ne mesure pas directement l’eau du sol.

Les surfaces autour de 2000 et les calendriers fixes représentent mal
certaines rotations et récoltes multiples. Pour la pomme de terre, seuls
12,81 % des hectares de la source mondiale ont un calendrier retenu, avant
les contrôles météo. L’interface conserve les rendements français de cette
culture même en l’absence de simulation.

## Apprentissage, limites et audit

En phase 80, les [méthodes de transfert](GLOBAL_TRANSFER.md) apprennent des
variations de rendement sur les campagnes de 1992 à N−2. Les cinq méthodes
utilisent la moyenne nationale des cinq années consécutives N−6 à N−2. On
écarte N−1 pour limiter l’usage de récoltes potentiellement encore inédites.
Les ajustements étrangers retirent toutes les lignes du pays testé.
Le dernier modèle réintègre les campagnes locales admissibles. Les
prédictions sont figées avant la jointure avec les résultats de l’année N.
Les éditions révisées de la FAO et du climat, ainsi que les cartes agricoles
historiques, ne permettent pas de garantir une disponibilité en temps réel.
Les cibles sont des rendements annuels nationaux. Ce test n’utilise aucune
image satellite locale pour estimer le rendement d’une parcelle.

La phase 81 expose `GET /v2/observatory/international/{crop}` et le même chemin
suivi de `/export` dans l’API locale authentifiée. Les clés sont `wheat`,
`maize`, `rice`, `soy` et `potato`. Chaque ZIP contient les séries FAO,
les simulations et motifs d’abstention en CSV, les contours en GeoJSON,
un manifeste, `audit.json`, les empreintes des fichiers et un guide.
Dans l’audit d’une année, prendre les `train_end` premières lignes de `train`,
puis exclure le pays testé sauf pour `pooled`. Les paramètres sont dans
`epochs[année].folds`. Les erreurs relatives utilisent la moyenne locale
comme dénominateur, sans division par le rendement de vérification.

## Reproduire localement

La consultation lit deux extraits vérifiés du paquet Python. Pour reconstruire
le second, il faut GDAL avec `ogr2ogr`, les archives [CRU-TS](EARTH_GRID.md)
et [d’évapotranspiration](LAND_POTENTIAL.md) et les limites Natural Earth.
La commande utilise le cache local du Mac. Une première collecte des
calendriers est possible si les fichiers SAGE manquent.

```sh
cache="$HOME/Library/Caches/OrbitRisk"
python -m orbitrisk.catalog.global_weather_build \
  --cru "$cache/cru-ts-4.10" --pet "$cache/soil-water" \
  --calendar "$cache/global-calendar" \
  --boundaries "$cache/ne_110m_admin_0_countries.zip" \
  --output /tmp/global_weather.json.gz
python -m pytest -q tests/unit/test_global_*.py tests/unit/test_international.py tests/unit/test_observatory.py
python scripts/observatory_benchmark.py --output reports/phases77-81
```

Le SHA-256 du JSON météo décompressé est
`a417687e48c91057cb0cf04d0b6e1771bf5b01409085842e8d03b052ff255da5`.
Données [CRU-TS v4.10](https://crudata.uea.ac.uk/cru/data/hrg/cru_ts_4.10/),
Climatic Research Unit, University of East Anglia,
[Harris et coll. (2020)](https://doi.org/10.1038/s41597-020-0453-3).
Base dérivée sous ODbL 1.0, contenus sous DbCL 1.0. Les fiches
[FAOSTAT](GLOBAL_HARVEST.md) et [SAGE](GLOBAL_CALENDAR.md) détaillent
l’origine des rendements, des surfaces et des dates.
