# Phase 73 · Comparer le printemps aux années précédentes

Le **1er juillet 2025 en Gironde**, la station 07510 indique un printemps
plus chaud de **0,71 °C**, avec **18,25 mm de pluie en moins** et **7,09 jours
secs de plus** en moyenne que les onze printemps précédents. Ces écarts portent
sur la météo de la station. On ne peut en déduire à eux seuls ni l’état du sol
d’une parcelle, ni le volume de la récolte.

## Comparer à dates identiques

Le module réutilise les observations SYNOP de Météo-France et le découpage
d’[Avant récolte](PREHARVEST.md). Chaque année, la fenêtre commence le 1er mars.

| Date d’émission à 00 h UTC | Dernière température | Dernier cumul de pluie |
| --- | --- | --- |
| 1er mai | 31 mars | 30 mars |
| 1er juin | 30 avril | 29 avril |
| 1er juillet | 31 mai | 30 mai |

Le cumul du dernier jour demanderait un relevé du mois suivant. Il est donc
exclu. Chaque série doit contenir au moins 95 % de journées complètes pour
la température et pour la pluie, avec huit observations par journée complète.
Les règles détaillées figurent dans [Multirisque](WINE_RISKS.md).

Pour une campagne donnée, on recherche **au même poste** tous les printemps
antérieurs utilisables depuis 2014. Les éditions des observations et des
coordonnées du poste doivent avoir été publiées strictement avant l’échéance
d’émission ou d’apprentissage. Les coordonnées archivées datent du 5 décembre
2020. L’apprentissage en 2021 peut donc reconstruire un écart pour 2017
si 2014, 2015 et 2016 sont utilisables. Il n’aurait pas pu le publier en 2017
avec cette édition des coordonnées. Les observations des années 2018 et
suivantes ne participent jamais à la référence de 2017.

Il faut **au moins trois printemps antérieurs**. Chaque paire d’années
retient séparément les jours où les températures existent des deux côtés
et ceux où la pluie existe des deux côtés. Lorsqu’il manque la pluie du
15 mars dans une année, on retire le 15 mars des deux cumuls de la paire.
On conserve les températures disponibles de cette journée. Le nombre de
jours en commun peut donc varier selon la paire.

| Variable | Écart de la campagne par rapport au printemps antérieur |
| --- | --- |
| `temp_anomaly_c` | Moyenne des écarts entre les demi-sommes des températures minimale et maximale, en °C |
| `rain_anomaly_mm` | Différence des cumuls sur jours communs, en mm |
| `frost_anomaly_days` | Différence des nombres de jours avec une température minimale sous 0 °C |
| `dry_anomaly_days` | Différence des nombres de jours avec moins de 1 mm de pluie |

Pour chaque variable, on prend ensuite la moyenne des écarts en donnant
le même poids à chaque printemps antérieur. Un écart positif indique une
valeur supérieure à la référence locale. La longueur de cette référence varie
entre les campagnes. Elle ne constitue pas une normale climatique de 30 ans.

## Couverture et reproduction

Sur 96 départements et cinq campagnes de 2021 à 2025, **1 161 des 1 440**
combinaisons département, année et date disposent d’un écart météo calculable.
On en compte 369 en mai, 407 en juin et 385 en juillet. Plusieurs départements
peuvent partager un poste. La disponibilité des récoltes et des autres données
peut encore réduire les effectifs du backtest.

```python
from datetime import date

from orbitrisk.catalog.preharvest import Archive
from orbitrisk.timeseries.season_climate import Climate

climat = Climate(Archive())
mesure = climat.features("33", 2025, date(2025, 7, 1))
if mesure:
    print(mesure["years"], mesure["x"])
```

La sortie contient les écarts dans `x` et les neuf indicateurs météo
d’origine dans `water`. Le champ `comparisons` donne les années, les dates de
disponibilité, les nombres de jours comparés et les écarts avant agrégation.
Le champ `available` indique l’édition la plus récente utilisée. La fonction
renvoie `None` si la campagne ou son historique manque de données.
