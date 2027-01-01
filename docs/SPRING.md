# Phase 35 — Le printemps aide-t-il à prévoir le rendement de la vigne ?

**Sur les 47 récoltes vérifiables avec images, la trajectoire de la végétation
et de l’humidité repère 5 baisses sur 20.** Le modèle qui utilise la même
météo avec les seuls indices de mai en repère 2. Chacun déclenche une fausse
alerte. Les cinq détections ont lieu en 2024. En 2025, les deux modèles
manquent les neuf baisses. La fréquence historique reste plus précise en
moyenne sur les 47 récoltes. Ce résultat ne justifie pas une alerte automatique.

Dans **Entraînement → Printemps**, changer la campagne, l’indice ou la
quinzaine pour examiner les observations disponibles au 1er juillet. Les
probabilités concernent le département. Le bilan annuel ou global rassemble
tous les départements retenus.

- [Marne, 2024](http://127.0.0.1:8000/map/?view=printemps&crop=wine&zone=51&year=2024).
  À Villers-le-Château, l’ajout des pentes fait passer la probabilité de
  41,4 % à 51,0 %. L’alerte franchit de peu le seuil. Le rendement
  départemental baisse de 22,3 %.
- [Gironde, 2025](http://127.0.0.1:8000/map/?view=printemps&crop=wine&zone=33&year=2025).
  À 47,7 km de Saint-Magne-de-Castillon, la station de Bordeaux-Mérignac
  mesure 193,1 mm de pluie sur 731 des 735 intervalles, un jour de gel et
  huit jours à 25 °C ou plus, dont trois consécutifs. Le NDVI passe de
  0,605 en mars à 0,638 en mai. Le modèle estime le risque à 21,9 %.
  Le rendement baisse finalement de 10,5 %.

La [phase 36](COVERAGE.md) étend la météo aux 96 départements métropolitains depuis 2014 et mesure l’effet de cette extension sur les mêmes récoltes.

## Comment lire les résultats

Une baisse désigne un rendement départemental par hectare inférieur d’au
moins 10 % à la moyenne des cinq campagnes précédentes. L’alerte part dès
50 % de probabilité. Le score de Brier mesure la moyenne des écarts au
carré entre les probabilités et les résultats 0 ou 1. Plus il est bas,
mieux c’est. Les mesures de détection et d’erreur répondent à deux questions
différentes. Une probabilité peut s’améliorer sans franchir le seuil d’alerte.

Le pilote couvre 30 départements et quatre campagnes de test. Chaque groupe
impose les mêmes données disponibles à tous ses modèles, en apprentissage
et en test. La colonne « vérifiables » exige aussi un rendement final et ses
cinq références. Les absences de données restent distinctes des non-alertes.

| Juillet | Prévisions météo | Vérifiables | Prévisions avec images | Vérifiables | Baisses parmi celles-ci | Repérées avec trajectoire |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2022 | 22 | 15 | 0 | 0 | — | — |
| 2023 | 20 | 14 | 16 | 12 | 0 | 0 |
| 2024 | 28 | 21 | 16 | 15 | 11 | 5 |
| 2025 | 25 | 20 | 25 | 20 | 9 | 0 |
| Ensemble | 95 | 70 | 57 | 47 | 20 | 5 |

### Quelle information ajoute l’imagerie sur les 47 mêmes récoltes ?

| Variables utilisées | Brier | Baisses repérées sur 20 | Fausses alertes |
| --- | ---: | ---: | ---: |
| Fréquence dans l’apprentissage | 0,2366 | 0 | 0 |
| Météo complète | 0,2585 | 0 | 1 |
| Température et indices de mai | 0,2374 | 2 | 0 |
| Météo complète et indices de mai | 0,2523 | 2 | 1 |
| Météo complète, indices de mai et pentes | 0,2509 | 5 | 1 |

Sans les résultats de 2024, la comparaison des deux dernières lignes
s’inverse sur les 32 cas restants. L’erreur passe de 0,2224 sans les pentes
à 0,2257 avec elles. En retirant une campagne évaluable à la fois, le gain
de la trajectoire par rapport à la fréquence varie de −0,0369 à +0,0082.
Ce calcul retire des résultats sans réentraîner les modèles. Il indique
leur sensibilité au choix des années.

Sur les 43 récoltes aussi évaluées en [phase 34](DATED.md), le score du
modèle à un carré était de 0,2453 et celui à trois carrés de 0,2468.
La trajectoire atteint 0,2521. Les apprentissages changent entre les phases.
Le fichier `matched.csv` permet de retrouver ces 43 comparaisons.

### Que montre la météo sur un échantillon plus large ?

| Variables utilisées | Brier sur 70 cas | Baisses repérées sur 24 | Fausses alertes |
| --- | ---: | ---: | ---: |
| Fréquence dans l’apprentissage | 0,2014 | 0 | 0 |
| Température moyenne de mai | 0,2020 | 0 | 0 |
| Température et pluie | 0,2070 | 0 | 0 |
| Température et gel | 0,2126 | 0 | 0 |
| Température et chaleur | 0,2003 | 1 | 2 |
| Météo complète | 0,2130 | 0 | 2 |

La combinaison température et chaleur devance de peu la fréquence.
Son gain varie de −0,0128 à +0,0202 lorsqu’on retire une campagne à la
fois. Pour mesurer l’apport des images, utiliser uniquement le tableau
sur les 47 récoltes communes où la météo a été réentraînée.

**Et si l’on exige 100 % des intervalles de pluie ?** Après réentraînement,
il reste 29 cas vérifiables en météo et 19 avec images. Sur ces 19 cas,
la trajectoire manque les sept baisses et n’émet aucune alerte. Son score
de Brier vaut 0,2054 contre 0,2142 pour la fréquence. Ce contrôle change
à la fois l’échantillon et les modèles. Aucun de ces petits groupes ne
suffit à établir une amélioration durable.

## Observations de mars à mai, de 2018 à 2025

**Météo.** On conserve les 18 stations de la [phase 34](DATED.md), à 8,1
à 88 km des centres, avec leurs positions [NOAA ISD de 2018](https://www.ncei.noaa.gov/pub/data/noaa/2018/).
Les 24 fichiers de l’[archive SYNOP de Météo-France](https://www.data.gouv.fr/datasets/archive-synop-omm)
sont contrôlés par empreinte et date de modification. La
[fiche des paramètres SYNOP](https://donneespubliques.meteofrance.fr/client/document/parametres-inclus-dans-les-fichiers-de-donnees-synop_283.pdf)
décrit les températures en kelvins et les durées des cumuls en millimètres.

- À la moyenne de mai, le modèle météo complet ajoute la pluie de tout le
  printemps, le nombre de jours avec au moins une température sous 0 °C,
  le nombre de jours atteignant 25 °C et la plus longue série de ces
  derniers, même à cheval sur deux mois. Ce sont des relevés espacés de
  trois heures. Ils peuvent manquer des extrêmes entre deux mesures. La
  série de jours chauds est un indicateur du pilote.
- Par mois, il faut au moins 90 % des températures prévues, quatre par
  jour et 25 pour chaque horaire UTC. Sur 240 printemps, 222 passent ce
  contrôle. Les seuils de gel et de chaleur portent sur les relevés
  en degrés Celsius.
- Pour la pluie, une programmation dynamique maximise la durée mesurée
  sans chevauchement puis privilégie les cumuls de trois heures.
  Des cumuls de 6, 12 ou 24 heures peuvent remplacer des intervalles
  manquants sans franchir la limite mensuelle. Par convention, une trace
  codée −0,1 est comptée séparément avec un apport nul. Aucun trou n’est
  extrapolé. Les relevés du 1er avril et du 1er mai à 00 h UTC peuvent
  clôturer le mois précédent. La série s’arrête le 31 mai à 21 h UTC
  pour ne dépendre d’aucune archive de juin.
- On exige 98 % des intervalles dans **chacun** des trois mois.
  La pluie suffit pour 215 printemps, dont 93 complets. Avec le contrôle
  des températures, il reste respectivement 207 et 91 printemps.

**Satellite.** Pour isoler l’apport du suivi temporel, on conserve le carré
central de 2,56 km de côté de chaque site de la [phase 33](FIELDS.md).
Il couvre toutes les surfaces, y compris les autres cultures. Les masques
annuels du registre parcellaire n’ont pas de preuve de version suffisante
pour cette simulation. Les trois carrés de la phase 34 restent consultables
dans l’onglet À date.

- Deux créneaux par mois et par site donnent 1 440 fenêtres attendues.
  Il en manque 22 en mars 2018. Les 1 418 autres utilisent 1 073 scènes
  distinctes [Sentinel-2 L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a).
  La date retenue est la plus tardive des dates de création et de mise à
  jour de la notice STAC et des modifications des objets B04, B08, B11 et
  SCL. Les 4 292 objets ont une date contrôlée. Les horodatages documentent
  les éditions retrouvées. La sélection des scènes est celle du catalogue
  rétrospectif. Elle ne reconstitue pas l’offre historique exhaustive.
- Parmi les 720 créneaux de test, 503 ont une version datée à temps, dont
  aucun en 2022. Après filtrage des nuages, 331 sont exploitables. Chaque
  image doit offrir au moins 25 cellules valides de 20 m et 60 % de couverture.
  Les indices NDVI et NDMI mesurent respectivement le contraste de végétation
  et celui lié à l’humidité. Les pixels clairs et les deux dates d’un mois
  sont moyennés successivement.
- La trajectoire exige mai et au moins un mois parmi mars et avril.
  Pour chaque indice, une droite est ajustée aux moyennes mensuelles,
  à poids égaux, avec les jours moyens d’acquisition comme abscisses.
  La pente s’exprime en points d’indice par 30 jours. Sur les 47 récoltes,
  35 disposent de trois mois exploitables et 12 de deux mois seulement.

## Éviter les fuites d’information

Pour chaque simulation au 1er juillet à 00 h UTC, les dates de version
doivent précéder strictement l’échéance. La règle s’applique aussi aux
années historiques à cette échéance. L’apprentissage s’arrête au plus tard
en N−2 et exclut toute la région cible. Cinq stations desservent plusieurs
régions. Une station peut donc avoir fourni des mesures d’années antérieures
dans l’apprentissage. La couverture d’un carré et d’une station reste une
limite importante pour interpréter un rendement départemental.

Les six rendements nécessaires à chaque étiquette d’apprentissage doivent
être documentés à temps dans les [versions des Douanes](https://www.douane.gouv.fr/la-douane/opendata/mots-cles/recolte).
Il faut dix exemples, deux campagnes et les deux classes. Les régressions
logistiques ont un paramètre C fixé à 0,1. Chaque standardisation est
ajustée dans son propre échantillon d’apprentissage. Les résultats des
campagnes de test sont joints après le calcul de toutes les probabilités.

Seule la vigne remplit ces conditions. Pour le blé tendre, le maïs, la
pomme de terre et la carotte, l’édition [Agreste SAA](HARVESTS.md) est
arrêtée en octobre 2026. L’application montre les observations et les
rendements connus après coup. Elle s’abstient de donner une probabilité.
La date réelle des récoltes n’étant pas établie partout, le délai
d’anticipation avant récolte reste inconnu.

## Exporter et vérifier

Dans l’environnement Python du projet, la commande suivante produit le
bilan autonome et les archives des cinq cultures sans accès réseau.

```sh
python scripts/spring_benchmark.py --output reports/phase35
```

Ouvrir `bilan.html` pour examiner la vigne et les deux critères de pluie
hors ligne. La première image NDVI exploitable de chaque mois illustre
le site choisi. Sur l’application, les deux quinzaines et les deux
indices sont consultables.

- `predictions.csv` conserve les cas sans prévision et leur motif.
  `scores.csv` donne les résultats par groupe et campagne. Les variantes
  `complete_rain_` concernent la vigne. Les codes sont à lire comme du texte.
- `observations.csv` donne les 720 décisions par créneau. Dans chaque
  ZIP, `manifest.json` décrit le résultat, `sources.json` et
  `observations.json` conservent les versions et mesures pour l’audit,
  y compris les éditions tardives. `folds.json` décrit les apprentissages.
- Les 90 GeoTIFF communs aux cinq cultures contiennent douze bandes à
  20 m par site et campagne. Elles alternent NDVI et NDMI de la première
  quinzaine de mars à la seconde de mai. Appliquer `code × 0,01 − 1`
  hors valeur 255. Les créneaux tardifs restent vides. Les cartes gardent
  les pixels clairs même si la couverture est insuffisante. Le calcul
  des statistiques précède l’arrondi des cartes.
- L’API locale authentifiée expose `GET /v2/spring/{crop}`,
  `/export` et `/image/{code}/{year}/{month}/{half}/{index}.png`
  sous ce même chemin. Une image absente ou tardive renvoie HTTP 404.

Pour revérifier les sources, utiliser l’option Python `forecast` et
les [caches de la phase 34](DATED.md). Les quatre premières commandes
complètent les caches auprès des fournisseurs si nécessaire. Les deux
contrôles finaux fonctionnent hors ligne. Une révision des sources peut
empêcher la reproduction à l’identique.

```sh
python -m orbitrisk.catalog.season_collect --fields
python -m orbitrisk.catalog.dated_assets --spring
python -m orbitrisk.catalog.dated_weather
python -m orbitrisk.catalog.spring_weather
python -m orbitrisk.catalog.spring_weather --verify
python -m orbitrisk.catalog.spring_build --verify
```
