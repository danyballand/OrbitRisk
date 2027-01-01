# Phase 43 — Que change la distance à la station météo ?

La [phase 44](WINE_RISKS.md) étend les prévisions datées aux séquences
sèches, aux fortes chaleurs et aux pluies intenses sur le réseau métropolitain.

[Explorer le gel du 7 avril 2021 en Gironde](http://127.0.0.1:8000/map/?view=stations&crop=wine&zone=33&year=2021&position=0&variant=dense&episode=2021-04-07)
dans **Entraînement → Gel → Stations et images**. Sélectionner la source
météo ou la série satellite pour changer un seul paramètre. Le calendrier
se parcourt avec les flèches. Les cartes suivent la paire choisie. Cliquer
sur une parcelle admissible pour isoler les mêmes cellules sur les cartes.

Sur les 80 campagnes de dix départements de 2018 à 2025, **42 disposent
d’une comparaison autour d’un gel en station** dans la variante qui combine
les deux ajouts. La [phase 42](WINE_FROST.md) en comptait 21. Les nouvelles
stations expliquent une grande partie de ce changement. On détecte d’autres
jours de gel et on peut étudier davantage de campagnes après coup.

Le nombre de prévisions évaluables avec des éditions météo et satellite
antérieures à leur échéance passe **d’une à deux**. Les images n’améliorent
pas le score sur ces deux cas. Il faut d’autres récoltes pour évaluer la
qualité du modèle.

## Comparer les quatre combinaisons

| Station | Série Sentinel‑2 | Observations | Paires | Campagnes avec paire | Prévisions rétrospectives |
| --- | --- | ---: | ---: | ---: | ---: |
| SYNOP | Initiale | 1 472 | 55 | 21 | 2 |
| SYNOP | Enrichie | 1 950 | 83 | 22 | 2 |
| Proximité | Initiale | 1 472 | 85 | 39 | 13 |
| Proximité | Enrichie | 1 950 | 111 | 42 | 13 |

Une observation correspond à une date dans un carré de 2,56 km de côté.
Les 187 fenêtres annuelles comportent des observations sur des cellules
de vigne de 20 m. Certaines scènes couvrent plusieurs fenêtres. Le nombre
de scènes distinctes passe de 539 à 710. Les 478 observations supplémentaires
sont toutes inédites à leur emplacement. Parmi elles, 356 satisfont aux
critères de couverture et 92 ont aussi des éditions antérieures au 1er août
de leur campagne. Une image seule ne garantit pas de paire exploitable.

Les paires sont dédupliquées dans chaque fenêtre et pour chaque variante.
On peut compter plusieurs épisodes pour une même paire. Les séries se
recoupent entre variantes. On ne peut donc pas additionner les quatre lignes.

## Bordeaux-Mérignac et Saint-Émilion ne donnent pas la même information

Le 7 avril 2021, la station SYNOP de Bordeaux-Mérignac, à 47,7 km du
centre du carré, relève du gel. Le poste de Saint-Émilion, à 11,4 km,
indique un minimum de **+0,5 °C**. Il relève aussi du gel les 9 et 10 mars,
comme la station SYNOP. La variante de proximité ne forme donc aucune paire
pour le 7 avril dans cette fenêtre. Il serait imprudent de conclure qu’il
a gelé, ou qu’il n’a pas gelé, au niveau des ceps.

Le changement de dates est également important. En gardant la station
SYNOP, les deux paires suivantes couvrent les **mêmes 2 922 cellules**.

| Prises de vue | Durée | Variation du NDVI | Variation du NDMI |
| --- | ---: | ---: | ---: |
| 3 et 23 avril 2021 | 20 jours | −0,05447 | −0,04657 |
| 5 et 15 avril 2021 | 10 jours | −0,00985 | −0,00196 |

Le NDVI décrit la verdure et le NDMI est lié à l’humidité du couvert.
Un intervalle plus court inclut moins d’autres changements possibles.
Ces mesures ne permettent pas d’attribuer la variation au gel, ni de
mesurer le rendement d’une parcelle.

Pour étudier la sensibilité aux dates, regrouper les lignes de
`contrasts.csv` par source. Retenir celles qui ont deux identifiants
différents et des indices calculables sur les mêmes cellules. Les images
changent pour 55 épisodes par fenêtre avec SYNOP et 61 avec les postes
locaux. Dans les deux groupes, la durée médiane passe de 20 à 10 jours.
Le signe de la variation du NDVI s’inverse dans 6 et 12 cas respectivement.
Les épisodes partagés entre fenêtres ne sont pas indépendants.

## Données et limites

- **Postes locaux.** Les [minima sous abri de Météo-France](https://www.data.gouv.fr/datasets/donnees-climatologiques-de-base-quotidiennes)
  sont filtrés selon les [champs TN et QTN](https://meteofrance.s3.sbg.io.cloud.ovh.net/data/synchro_ftp/BASE/QUOT/Q_descriptif_champs_RR-T-Vent.csv).
  Les codes de qualité admis sont 0 et 1. Sur les dix départements pilotes,
  1 706 séries poste-année sur 2 236 renseignent les 122 jours de mars à juin.
  Pour chaque fenêtre et chaque année, le poste complet le plus proche du
  centre est choisi par distance géodésique WGS84, puis par identifiant.
  Les postes hors de ces départements ne sont pas candidats. Le poste peut
  changer d’une année à l’autre. Aucune valeur n’est interpolée.
- **Distances.** Les 187 fenêtres avec images ont toutes une station plus
  proche, avec une médiane de 9,22 km contre 52,78 km. Elles utilisent
  24 postes locaux distincts. Sur les 153 fenêtres annuelles dont les quatre
  mois sont suffisamment renseignés des deux côtés, les jours de gel diffèrent
  dans 114 cas. SYNOP échantillonne toutes les trois heures par jour UTC.
  Un minimum quotidien suit le calendrier climatologique du producteur.
  Fréquence, calendrier, couverture et emplacement changent ensemble.
- **Versions météo.** Les archives QUOT de 2018 à 2024 et les exports
  Hydra de data.gouv.fr couvrant 2025 sont des éditions révisées de décembre
  2026 et janvier 2027. Leur première publication demeure inconnue. Elles sont
  exclues du test daté. Les références et les empreintes des fichiers bruts
  sont conservées dans le manifeste de `frost_stations.zip`.
- **Images.** Les scènes [Sentinel‑2 L2A du catalogue Earth Search](https://element84.com/geospatial/introducing-earth-search-v1-new-datasets-now-available/)
  sont alignées sur les mêmes grilles et masques du registre parcellaire
  graphique (RPG) N−2. Les ajouts couvrent mars et avril. Les bandes rouge,
  proche infrarouge, infrarouge à ondes courtes et la classification des
  scènes fournissent les indices et les masques de visibilité. La date
  retenue est la plus tardive des éditions STAC et des quatre fichiers.
- **Échantillonnage.** Ce complément rétrospectif cible 205 couples site-date.
  Il retient les deux premières dates inédites admissibles par campagne selon
  la couverture nuageuse et la proximité du gel SYNOP, les tuiles à 5 % de
  nuages ou moins et des dates visant les épisodes insuffisamment couverts.
  Les 5, 8 et 15 avril 2021 en Gironde ont été demandés explicitement pour
  examiner le cas de la phase 42. Ni le rendement, ni la variation d’indice,
  ni les minima révisés ne servent à ce choix. Le test daté vérifie les
  versions des données. Il ne reproduit pas une collecte automatique
  effectivement exécutée ces années-là.
- **Appariement.** Conserver une température strictement négative comme
  critère de gel. Pour chaque épisode de jours consécutifs, il faut une
  image strictement avant et une strictement après, à 21 jours maximum de
  chaque côté. Le classement de la phase 42 minimise la durée puis le
  plus grand écart, et privilégie ensuite la surface commune. Le minimum
  est de 25 cellules claires et 60 % du masque de vigne. Les comparaisons
  des deux paires exigent ces seuils sur l’intersection des quatre images.
  La partie affichable d’une parcelle exige cinq cellules et 60 % de couverture.

## Backtest au 1er août

La cible est une baisse du rendement viticole départemental d’au moins
10 % par rapport aux cinq campagnes précédentes. Les deux régressions
logistiques de la [phase 42](WINE_FROST.md) sont entraînées sur les mêmes
récoltes pour chaque variante. Les variables de gel de mars et avril sont
moyennées par fenêtre pour les postes de proximité, en comptant chaque
fenêtre une fois. Les variations d’indice sont moyennées sur les paires
distinctes. Une campagne départementale donne au maximum un exemple.

Le test couvre 2021 à 2025. Toute la région cible est exclue de
l’apprentissage, limité à N−2. Il faut dix exemples sur au moins deux
années, les deux classes et six rendements publiés à temps par étiquette.
Dans le volet daté, chaque paire est choisie après filtrage des éditions
disponibles avant l’échéance. Le volet rétrospectif accepte les révisions
satellite et les minima locaux. Le décalage sur les récoltes est maintenu.
La diffusion de la version exacte du RPG N−2 reste incertaine.

| Volet | Station | Images | Prévisions | Baisses réelles | Brier météo | Brier météo et images |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Daté | SYNOP | Initiales | 1 | 0 | 0,2676 | 0,2759 |
| Daté | SYNOP | Enrichies | 2 | 1 | 0,2029 | 0,2418 |
| Rétrospectif | SYNOP | Initiales | 2 | 1 | 0,1892 | 0,2380 |
| Rétrospectif | SYNOP | Enrichies | 2 | 1 | 0,1851 | 0,2385 |
| Rétrospectif | Proximité | Initiales | 13 | 4 | 0,2561 | 0,2532 |
| Rétrospectif | Proximité | Enrichies | 13 | 4 | 0,2309 | 0,2534 |

Un score de Brier plus bas indique une erreur quadratique moindre. Comparer
les deux dernières colonnes au sein d’une ligne. Les récoltes disponibles
peuvent différer entre lignes. Les deux variantes locales portent sur les
mêmes 13 récoltes. Les deux prévisions datées avec images enrichies sont
la Côte-d’Or en 2024 et le Gers en 2025. Elles appartiennent aussi aux
13 cas rétrospectifs.

Les paires disponibles à temps passent de 7 à 10, réparties sur les mêmes
quatre campagnes. Pour la Côte-d’Or en 2024, les images de la campagne cible
restent identiques. L’ajout de la Gironde et du Maine-et-Loire en 2021 et
du Gers en 2022 fait passer l’apprentissage de 9 à 12 exemples. Cela suffit
à franchir le seuil d’entraînement.

## Vérification et export

Avec le paquet installé et son option Python `forecast`, ces commandes
lisent les archives locales sans accès au réseau.

```sh
python -m orbitrisk.catalog.frost_extra_build --verify
python -m orbitrisk.catalog.wine_stations_build --verify
python scripts/wine_stations_benchmark.py --output reports/phase43
```

La commande séparée ci-dessous vérifie la sélection des stations depuis
les éditions brutes conservées sur ce Mac. Les fichiers publics changent
au fil des mises à jour. Pour reproduire la collecte, conserver les caches
d’origine. La reconstruction des images depuis les bandes mises en cache
utilise `frost_extra_build --build`.

```sh
python -m orbitrisk.catalog.frost_stations_build --cache "$HOME/Library/Caches/OrbitRisk/frost-stations" --verify
```

Ouvrir `reports/phase43/bilan.html` hors ligne pour explorer le calendrier
et le bilan. L’API locale authentifiée expose `/v2/wine-stations/wine`,
le détail des cartes sous `/pairs/{id}` et le téléchargement sous `/export`.

Dans `wine-stations.zip`, le guide décrit les sept CSV, les empreintes,
les modèles et les archives d’entrée. Les 217 GeoTIFF UTM de sept bandes
sont partagés entre plusieurs variantes. Les 8 859 observations de parcelle
dans le GeoJSON représentent les cellules communes, pas des limites
juridiques. L’identifiant RPG est annuel. Relier les données par paire
et identifiant de parcelle, ou par paire et valeur de la bande 7.
