# Phase 40 — Peut-on mieux prévoir une mauvaise année viticole et la situer ?

**La correction améliore l’estimation de la part de récoltes en baisse.
La localisation de ces baisses reste fragile.** Au 1er juillet, sur les mêmes
124 récoltes départementales de 2024 et 2025, la probabilité moyenne passe
de 27,8 % à 45,3 % après correction. La part observée est de 63,7 %.
Le score de Brier passe de 0,3584 à 0,2626. L’essentiel du gain vient
de la réduction de l’erreur sur le niveau annuel.

La [phase 41](WINE_LOCAL.md) examine la précision du classement entre
départements proches, notamment après ajout des dates et durées du gel.

[Ouvrir Entraînement → Calibration](http://127.0.0.1:8000/map/?view=calibration&crop=wine&zone=33&year=2025&month=7&model=calibrated).
À gauche, le département choisi sert d’exemple. À droite, le bilan utilise
les cas comparables du mois sélectionné. Choisir « 2025 uniquement », puis
« Corrigée », pour consulter les tranches de probabilité et le résultat au
seuil exploratoire de 50 %. Le lien vers Seuils ouvre la prévision brute
de la [phase 39](WINE_MODELS.md), avec ses propres critères de comparaison.

## Deux exemples

- [Gironde, juillet 2025](http://127.0.0.1:8000/map/?view=calibration&crop=wine&zone=33&year=2025&month=7&model=calibrated).
  La probabilité météo de baisse passe de 17,7 % à 29,9 % après calibration
  sur 138 récoltes antérieures. Le repère des 68 autres départements hors
  Nouvelle-Aquitaine vaut 39,3 %. Les exemples passés conduisent à retenir
  0 % de l’écart local. L’estimation mixte vaut donc 39,3 %. La baisse
  constatée atteint 10,5 % du rendement par hectare.
- [Alpes-de-Haute-Provence, juillet 2024](http://127.0.0.1:8000/map/?view=calibration&crop=wine&zone=04&year=2024&month=7&model=blended).
  La correction donne 65,0 %, contre 54,3 % dans le reste du réseau.
  Le modèle conserve 10,6 % de cet écart et aboutit à 55,4 % de risque.
  Le poids local exprime la part de l’écart conservée dans la prévision.
  Il ne mesure pas la part de la baisse causée par un phénomène local.

## Quand la correction devient-elle possible ?

La cible reste une baisse d’au moins **10 %** du rendement départemental par
hectare par rapport à la moyenne des cinq campagnes précédentes. L’étude
reprend les [mesures météo et règles de disponibilité de la phase 38](WINE_CALENDAR.md).
Le volet satellite ne comptait que 12 récoltes vérifiables aux quatre dates.
La calibration est évaluée sur la météo seule.

Les premiers pronostics météo archivés datent de 2021. À chaque 1er du mois M,
les mesures vont de mars à la fin de M−2. Les rendements d’apprentissage de
l’année N s’arrêtent au plus tard à N−2. Chaque donnée utilisée doit en outre
avoir une édition disponible **avant** le jour de la prévision. Les versions
retenues des rendements de 2021 et 2022 datent du 10 mai 2024. Celle de 2023
date du 8 juillet 2024.

| Date d’émission | Campagnes utilisables pour la correction |
| --- | --- |
| De mai 2021 à mai 2024 inclus | Historique insuffisant, conserver la probabilité brute si elle existe |
| Juin, juillet et août 2024 | 2021 et 2022 |
| Mai à août 2025 | 2021, 2022 et 2023 |

Sur 1 920 échéances possibles (96 départements, 5 ans et 4 dates), 1 516
prévisions météo ont pu être reproduites, dont 560 ont pu être corrigées.
Les 432 corrections avec résultat connu concernent **132 récoltes distinctes**
dans 74 départements. Une récolte peut apparaître à plusieurs dates.
Les scores sont donc présentés mois par mois.

## Les cinq estimations

1. **Fréquence** donne la part de baisses dans l’apprentissage du modèle brut.
2. **Brute** reprend la régression logistique de la phase 39. La région
   entière du département étudié est exclue de son apprentissage.
3. **Corrigée** décale le niveau des probabilités à partir des écarts
   passés entre prévisions et résultats connus. La correction est propre
   à la région exclue, au mois et à la campagne simulée.
4. **Réseau** calcule la moyenne simple des risques corrigés des départements
   disposant d’une prévision hors de la région étudiée. Le réseau inclut les
   pronostics dont le résultat sera inconnu. Sa composition et sa moyenne
   peuvent varier selon la région exclue. Cette moyenne donne un repère de
   risque commun. Elle ne représente pas une perte de production française
   en hectolitres.
5. **Mixte** ajoute au réseau une fraction de l’écart local. Cette fraction
   est estimée sur le passé et peut aller de 0 % à 100 %.

### Éviter les fuites temporelles et géographiques

Pour simuler une prévision dans une région R, on recalcule chaque prévision
d’une région de comparaison S en retirant **R et S** de son apprentissage.
On répète cette opération à la date historique de chaque pronostic. Filtrer
les prévisions déjà publiées pour S laisserait des données de R dans leurs
modèles. L’archive contient 247 ajustements régionaux et le détail des
régressions recalculées avec cette double exclusion.

Pour une même échéance, on associe chaque ancien pronostic à son résultat
uniquement si ce résultat figure dans l’historique admissible de R à la
date simulée. Deux campagnes, 30 cas et les deux classes sont requis.
Le calcul des moyennes du réseau utilise tous les pronostics disponibles
pour chaque date. Les rendements finaux à évaluer sont joints après le calcul.

### Calcul des probabilités

Pour une probabilité brute p, la correction donne
`q = sigmoid(logit(p) + b)`. Avant le logarithme, p est bornée entre
0,000001 et 0,999999. Le décalage b résout
`somme(q − résultat) + 4b = 0` sur les anciens pronostics admissibles.
La pénalisation freine les corrections extrêmes sur un historique court.

Pour chaque cas passé, on note g la moyenne du réseau de la campagne et
d l’écart entre le risque corrigé q et g. On choisit
`w = somme(d × (résultat − g)) / somme(d²)`, borné entre 0 et 1.
Si tous les écarts sont nuls, w vaut zéro. On applique ensuite
`g + w × (q − g)` aux prévisions du jour. Parmi les 560 pronostics corrigés,
436 conservent uniquement le réseau, 76 gardent l’intégralité de l’écart
local et 48 en gardent une fraction intermédiaire.

## Résultats sur des récoltes identiques à chaque échéance

Le Brier est l’erreur quadratique moyenne des probabilités. Plus il est
proche de zéro, plus les prévisions sont proches des résultats observés.
Un mois ayant moins de données peut couvrir des départements différents.
Mai porte sur 2025 seulement.

| Mois | Baisses / cas | Fréquence | Brute | Corrigée | Réseau | Mixte |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mai | 30 / 67 | 0,2745 | 0,2903 | 0,2660 | 0,2532 | 0,2633 |
| Juin | 79 / 129 | 0,3424 | 0,3628 | 0,2984 | 0,2820 | 0,2805 |
| Juillet | 79 / 124 | 0,3596 | 0,3584 | 0,2626 | 0,2531 | 0,2534 |
| Août | 72 / 112 | 0,3585 | 0,3440 | 0,2601 | 0,2659 | 0,2656 |

Pour distinguer erreur annuelle et erreur locale, on calcule pour chaque
département l’erreur signée `probabilité − résultat`. Le carré de l’erreur
moyenne de chaque année, pondéré par le nombre de cas, mesure l’erreur
sur le **niveau annuel**. La moyenne des carrés des écarts à cette erreur
annuelle mesure l’**erreur locale**. Leur somme est exactement le Brier.
Les moyennes observées servent à évaluer les prévisions après récolte.

En juillet, la correction ramène la première composante de 0,1449 à
0,0444. La seconde augmente de 0,2135 à 0,2182. En donnant le même poids
à chaque couple station et année, le Brier brut est de 0,3518 et le Brier
corrigé de 0,2671. Des départements partageant une station peuvent avoir
des erreurs corrélées.

L’AUC compare le classement d’une récolte en baisse et d’une récolte
sans baisse **de la même année**. Les égalités valent un demi-point et
chaque paire admissible a le même poids. Pour la prévision corrigée de
juillet, elle passe de 0,620 en 2024 à 0,365 en 2025. Elle vaut 0,480
sur les deux années, pour 0,5 en moyenne avec un classement aléatoire.
Les tranches de 20 points permettent de comparer probabilité moyenne
et fréquence de baisse observée.

| Au 1er juillet, seuil de 50 % | Baisses | Détectées avant → après correction | Fausses alertes avant → après correction |
| --- | ---: | ---: | ---: |
| 2024 | 51 | 4 → 22 | 0 → 5 |
| 2025 | 28 | 0 → 0 | 0 → 5 |

La correction de juillet a donc réduit l’erreur moyenne les deux années,
tout en produisant cinq fausses alertes sur cinq en 2025. Deux campagnes
ne suffisent pas pour choisir une méthode ou un seuil opérationnel.

## Reproduire et exporter

Avec le paquet et son option Python `forecast`, exécuter hors ligne les
deux commandes suivantes depuis le dépôt.

```sh
python -m orbitrisk.catalog.wine_calibration_build --verify
python scripts/wine_calibration_benchmark.py --output reports/phase40
```

Ouvrir `reports/phase40/bilan.html` dans un navigateur. Les six couches
de la carte distinguent l’écart brut au réseau après calibration, l’écart
retenu, les trois probabilités départementales et la récolte observée.

Les routes locales authentifiées `GET /v2/wine-calibration/wine` et
`GET /v2/wine-calibration/wine/export` servent le bilan et l’archive.
Le ZIP contient les prévisions en CSV et GeoJSON, les scores, les tranches
de calibration, les exemples datés, les paramètres d’ajustement, les
empreintes des entrées et un guide de lecture. Conserver les codes
départementaux au format texte.
