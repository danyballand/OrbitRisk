# Phase 41 — Quel département voisin risque la plus forte baisse de rendement viticole ?

Au 1er juillet, ajouter la date et la durée du gel à la météo brute aide à
classer **117 paires sur 196**, contre 85 avec les seules variables de base.
Le gain se concentre en 2024 et 2025. Sur les 285 prévisions vérifiables
de juillet, l’erreur moyenne des probabilités reste presque identique.
Le classement et la capacité à déclencher des alertes utiles doivent donc
être évalués séparément.

La [phase 42](WINE_FROST.md) examine les mêmes cellules de vigne sur des
images Sentinel‑2 prises de part et d’autre d’un épisode de gel en station.

[Comparer la Gironde et les Landes en juillet 2025](http://127.0.0.1:8000/map/?view=voisins&crop=wine&zone=33&year=2025&month=7&panel=dated&model=frost&neighbor=40)
dans **Entraînement → Voisins**. Les points de référence sont distants
de 97,6 km. La météo brute place les Landes juste devant la Gironde
(20,91 % contre 20,83 %). Le modèle Gel inverse le classement, avec 17,75 %
en Gironde et 17,05 % dans les Landes. La variation de rendement observée
est de −10,5 % en Gironde et −2,4 % dans les Landes. La Gironde est bien
classée plus à risque, mais les deux probabilités sont faibles. Le faible
écart entre elles ne justifie pas une décision automatique.

## Comment lire les comparaisons

La cible est une perte d’au moins **10 % du rendement viticole par hectare**
du département par rapport à la moyenne de ses cinq récoltes précédentes.
Une paire sert au classement si, pour la même campagne et la même échéance,

- les deux points de référence sont distants de 150 km ou moins,
- les stations météorologiques sont différentes,
- les deux risques sont estimés et les deux résultats sont connus,
- un seul département a perdu au moins 10 %.

On attribue un point si le département en baisse a reçu le risque le plus
élevé, un demi-point si l’écart entre les probabilités avant arrondi ne
dépasse pas 10⁻¹², zéro si le classement est inversé. Le hasard donne 50 %
en moyenne. Chaque paire compte une fois, quel que soit l’ordre des deux
départements. Il s’agit d’un classement entre deux catégories de rendement.
Les probabilités ne prédisent ni les hectolitres produits ni le pourcentage
exact de perte.

Les 96 points fixes du [réseau météo](COVERAGE.md) permettent 457 liaisons
à 150 km ou moins. La distance géodésique WGS84 relie les points de référence
des départements. Deux départements peuvent être voisins au sens du test
sans frontière commune. Le rayon est un choix exploratoire. Les départements
peuvent figurer dans plusieurs paires et ne représentent pas des observations
indépendantes. Le bilan de droite concerne tout le réseau pour le mois et les
campagnes sélectionnés. La sélection du voisin sert à étudier un exemple.

Le choix automatique du premier voisin comparable utilise le résultat final
uniquement pour faciliter la lecture rétrospective. La liste permet aussi
d’examiner les autres cas et les motifs d’exclusion. Les modèles produisent
leurs estimations avant que les rendements de vérification soient rejoints.

## Météo datée

Le calcul repart des [échéances de la phase 38](WINE_CALENDAR.md). Le
1er du mois M, il utilise les relevés de mars à la fin de M−2. Les données
d’apprentissage et de prévision doivent être disponibles avant cette date.
L’apprentissage des rendements pour l’année N s’arrête au plus tard à N−2
et exclut toute la région du département prévu. La régression logistique
standardise les variables dans l’apprentissage, avec C = 0,1. Elle requiert
au moins dix exemples, deux campagnes et les deux classes.

Les comparaisons utilisent au moins trois printemps valides sur les cinq
précédents à la même station, avec exactement les mêmes mois. Les écarts
sont calculés par rapport à leur médiane. Ce filtre retire 24 des 1 516
pronostics météo admissibles dans les phases précédentes. Les modèles d’un
même volet sont réentraînés sur les mêmes exemples et comparés sur les mêmes
récoltes. La référence brute diffère ainsi de celle de la
[phase 40](WINE_CALIBRATION.md). On utilise des probabilités sans correction
de calibration pour conserver les cinq campagnes de test.

| Modèle | Variables |
| --- | --- |
| Météo brute | Température moyenne du dernier mois, pluie cumulée, jours sous 0 °C, jours à 25 °C ou plus, plus longue série de ces jours chauds |
| Écarts météo | Base et écarts de température, pluie, jours chauds et durée de chaleur |
| Gel | Base, écart du nombre de jours de gel, nombre de jours de gel depuis avril, durée de la plus longue série et rang du dernier gel depuis le 1er mars inclus |
| Météo locale | Base et ensemble des deux ajouts |

Le rang du dernier gel vaut zéro en l’absence de gel. Au 1er mai, la fenêtre
s’arrête en mars. Le compteur depuis avril est donc toujours nul à cette
échéance. Les mesures SYNOP sont espacées de trois heures. Elles décrivent
l’air à la station et peuvent manquer un gel bref dans une vigne.

### Classements corrects de 2021 à 2025

| Échéance | Récoltes vérifiées | Paires | Brute | Écarts météo | Gel | Locale |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1er mai | 333 | 277 | 46,6 % | 46,6 % | 50,9 % | 46,2 % |
| 1er juin | 323 | 247 | 46,6 % | 45,3 % | 50,2 % | 51,0 % |
| 1er juillet | 285 | 196 | 43,4 % | 43,9 % | 59,7 % | 59,2 % |
| 1er août | 258 | 165 | 38,8 % | 39,4 % | 61,2 % | 60,0 % |

Les effectifs changent avec la disponibilité des relevés. Additionner les mois
compterait plusieurs fois certaines récoltes. En juillet, 68 départements
participent aux 196 paires classées et 57 paires aux résultats opposés sont
écartées parce que les deux départements partagent une station.

| Juillet | Paires | Bons classements bruts | Bons classements avec gel |
| --- | ---: | ---: | ---: |
| 2021 | 37 | 16 | 13 |
| 2022 | 15 | 2 | 4 |
| 2023 | 27 | 11 | 14 |
| 2024 | 58 | 33 | 45 |
| 2025 | 59 | 23 | 41 |

Sur les 32 bons classements supplémentaires en juillet, **30 viennent de
2024 et 2025**. Le modèle Gel classe correctement 31 des 79 paires des trois
premières années. En donnant le même poids à chaque année, son score passe
de 59,7 % à 52,1 %. Donner le même poids à chacun des 99 couples de stations
par campagne donne 55,1 %.

### Robustesse du résultat de juillet

| Périmètre | Paires | Brute | Gel |
| --- | ---: | ---: | ---: |
| Jusqu’à 100 km | 56 | 50,0 % | 60,7 % |
| Jusqu’à 150 km | 196 | 43,4 % | 59,7 % |
| Jusqu’à 200 km | 392 | 45,9 % | 59,9 % |
| Jusqu’à 150 km dans la même région | 112 | 43,8 % | 57,1 % |

Les départements d’une même région partagent le même ajustement. Cette
vérification limite l’effet des différences de modèle entre régions.
Quand on retire successivement une des cinq campagnes du bilan, sans
réentraîner, le gain à 150 km reste compris entre 10,2 et 22,0 points.
Ce contrôle de sensibilité ne constitue pas un intervalle de confiance.

### Un bon classement ne garantit pas une bonne alerte

Le Brier, moyenne des erreurs de probabilité au carré sur les récoltes
vérifiables, vaut 0,2834 pour la base et 0,2848 pour le modèle Gel en juillet.
Plus il est faible, mieux c’est. À titre d’illustration, appliquer le
[repère de 50 %](WINE_MODELS.md) aux seules probabilités de juillet
`p_frost` du volet `dated` produit 12 alertes, dont deux sans résultat
vérifiable. Les dix autres correspondent à des baisses en 2021 et 2024.
**133 des 143 baisses passent encore sous le seuil.** L’étude ne démontre
pas que le gel cause les pertes observées. Aucune alerte n’est activée.

## Eau du sol et végétation en rétrospective

Les [indicateurs de sol](SIGNALS.md) et les [observations MODIS](TRAINING.md)
sont disponibles en local. Leur version exacte à la date de chaque simulation
n’est pas garantie. Un volet séparé mesure leur apport sur des séries
reconstituées. Il garde les mêmes règles de dates pour la météo et les
rendements. Il utilise, pour le dernier mois admis,

- le stock d’eau du sol modélisé par TerraClimate en mm sur le département
  et la saturation racinaire issue de NASA POWER en % sur un point fixe,
  ainsi que leurs écarts à la moyenne des cinq mêmes mois antérieurs,
- l’écart du NDVI MODIS Aqua et celui de sa variation depuis le mois précédent
  à la moyenne des mêmes mois sur au moins trois années valides parmi cinq.

La mesure de végétation provient des classes de couleur des images NASA GIBS.
Elle couvre les surfaces observables du département et ne cible pas les seuls
vignobles. Le contrôle qualité requiert au moins 70 % de couverture et dix
échantillons pour le NDVI et sa variation. Les 19 abstentions supplémentaires
du volet étendu concernent la Savoie et les Hautes-Alpes. Les valeurs d’eau
disponibles peuvent être consultées même si le modèle s’abstient.

En juillet, sur les mêmes 282 récoltes et 191 paires vérifiables de ce volet,

| Modèle | Classements corrects | Score local | Brier |
| --- | ---: | ---: | ---: |
| Météo brute | 86 | 45,0 % | 0,2828 |
| Météo locale | 120 | 62,8 % | 0,2814 |
| Locale et eau du sol | 109 | 57,1 % | 0,3209 |
| Locale et végétation | 120 | 62,8 % | 0,3054 |
| Locale, eau et végétation | 114 | 59,7 % | 0,3517 |

Ces chiffres ne permettent pas d’écarter l’humidité ou la végétation à
l’échelle d’une vigne. Ils évaluent ces produits, cette couverture et
ce modèle sur cinq campagnes départementales.

## Reproduire et cartographier

Avec le paquet et son option Python `forecast`, exécuter hors ligne les
commandes suivantes depuis le dépôt.

```sh
python -m orbitrisk.catalog.wine_local_build --verify
python scripts/wine_local_benchmark.py --output reports/phase41
```

Ouvrir `reports/phase41/bilan.html`. La carte permet de choisir la prévision,
la récolte observée ou les comparaisons avec le département repère.
Les routes locales authentifiées `GET /v2/wine-local/wine` et
`GET /v2/wine-local/wine/export` servent le bilan et l’archive.

Dans un SIG, conserver les codes en texte et joindre `pairs.csv` à
`neighbors.geojson` sur `edge` après sélection du volet, de l’année et du
mois. Les paires admissibles ont un champ `reason` vide. Les autres fichiers
contiennent les probabilités départementales, les scores, les tests de
sensibilité, les paramètres et les observations permettant de reproduire le
calcul. Le guide `LIRE.txt` décrit les colonnes et les sources.
