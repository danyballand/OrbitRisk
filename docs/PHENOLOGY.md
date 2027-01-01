# Phase 32 — Le calendrier agricole aide-t-il à repérer les baisses de rendement ?

**Au 1er juin, le calendrier enrichi des observations de végétation repère
51 des 701 baisses de rendement. La référence météo et MODIS en repère
76, pour 320 mises sous surveillance dans les deux cas.** Sur ces sept
campagnes, aucune des quatre méthodes ne démontre un avantage fiable pour
décider quels départements surveiller en priorité en juin.

Ouvrir [le blé en Eure-et-Loir au 1er juin 2024](http://127.0.0.1:8000/map/?view=calendrier&crop=wheat&zone=28&year=2024&month=6)
dans **Entraînement → Calendrier**. La carte montre les baisses repérées,
les fausses alertes et les baisses manquées. Les couches « Risque » et
« Observation » séparent le score du modèle et la récolte constatée.
Choisir un département, une date ou une ligne du tableau pour changer de
modèle. Le bilan permet d’isoler une campagne, une région ou les quatre
campagnes 2022–2025 étudiées dans [Sélection](SELECTION.md).

## Ce que montre la carte

En avril 2024, l’indice de végétation NDVI en Eure-et-Loir atteint
0,707, contre 0,680 en moyenne en avril de 2009 à 2023. En mars et avril,
le cumul thermique dépasse sa référence de 54,9 °C·j et les précipitations
la dépassent de 55,6 mm. Le modèle « Calendrier + MODIS » donne un score
de 29,6 % au 1er juin. Le département reste hors des dix premiers sur les
92 évaluables pour le blé. Le rendement recule finalement de 15,5 % par
rapport aux cinq récoltes précédentes.

Cette erreur illustre une limite de l’échelle géographique. Le satellite
observe aussi les forêts et les autres cultures. Le cumul de chaleur décrit
un point du département. Ces observations ne permettent pas d’attribuer
la variation du rendement du blé à une cause précise.

## Un même nombre de départements à surveiller

La cible est une perte de rendement par hectare d’au moins 10 % par rapport
à la moyenne des cinq campagnes précédentes. Pour chaque culture, année et
date, chaque méthode désigne les 10 % de départements évaluables ayant les
scores les plus élevés, avec arrondi du nombre de places à l’entier
supérieur. Les codes départementaux tranchent les égalités. Deux modèles
peuvent retenir des territoires différents. Les bilans régionaux conservent
la sélection nationale. Une alerte décrit ici une priorité de surveillance.
Cette règle diffère du seuil absolu et des abstentions de la phase 31.

Les cinq cultures couvrent 95 départements, 3 088 combinaisons distinctes
de culture, département et campagne et 12 222 simulations de 2019 à 2025.
La même récolte peut être évaluée à quatre dates. Au 1er juin, le passage
de quatre à sept campagnes ajoute 1 306 observations aux 1 742 cas récents.

| Date prise isolément | Cas | Baisses réelles | Places | Météo + MODIS | Calendrier météo | Calendrier + MODIS | Mixte | Hasard, moyenne et intervalle central |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1er mai | 3 023 | 696 | 318 | 60 | 55 | 52 | 50 | 73,4 [62–85] |
| 1er juin | 3 048 | 701 | 320 | 76 | 60 | 51 | 51 | 73,9 [62–86] |
| 1er juillet | 3 063 | 702 | 322 | 77 | 55 | 55 | 51 | 74,0 [62–86] |
| 1er août | 3 088 | 708 | 330 | 89 | 63 | 79 | 72 | 76,1 [64–88] |

Les colonnes des modèles comptent les baisses repérées à cette date.
En juin, la trajectoire produit 269 fausses alertes et manque 650 baisses.
**En cumulant mai et juin**, elle a placé au moins une fois sous
surveillance 512 récoltes distinctes, dont 88 baisses, contre 535 récoltes
dont 114 baisses pour la référence. Une alerte en août peut survenir
après la récolte. Sans date réelle de récolte par département, on ne peut
pas traduire ce décompte en nombre de jours disponibles pour agir.

### Effet de la part surveillée au 1er juin

| Part nominale | Places | Météo + MODIS | Calendrier météo | Calendrier + MODIS | Mixte | Hasard |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 % | 168 | 40 | 27 | 27 | 28 | 38,7 [30–48] |
| 10 % | 320 | 76 | 60 | 51 | 51 | 73,9 [62–86] |
| 20 % | 621 | 144 | 114 | 111 | 105 | 143,0 [127–159] |

Pour chaque couple culture et campagne, le tirage aléatoire sélectionne
uniformément le même nombre de départements sans remise. Le nombre de
baisses suit alors une loi hypergéométrique. On combine les distributions
des tirages indépendants et on retient les quantiles 2,5 % et 97,5 %.
Ces intervalles décrivent les tirages sur les récoltes observées. Ils ne
mesurent pas l’incertitude d’une prévision future. Les comparaisons entre
dates et modèles réutilisent les mêmes observations.

### Qualité des scores de risque au 1er juin

Le score de Brier est la moyenne des carrés de l’écart entre le score et
l’événement observé, codé 0 ou 1. Une valeur plus faible indique une erreur
plus faible. Il porte sur tous les cas évaluables de la date, quelle que
soit la part surveillée.

| Culture | Cas | Fréquence historique | Météo + MODIS | Calendrier météo | Calendrier + MODIS | Mixte |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Blé tendre | 648 | 0,1732 | 0,1824 | 0,1771 | 0,1818 | 0,1682 |
| Vigne | 499 | 0,2578 | 0,2748 | 0,2781 | 0,2900 | 0,2604 |
| Maïs grain | 629 | 0,2101 | 0,2364 | 0,2977 | 0,3442 | 0,2342 |
| Pomme de terre | 648 | 0,1357 | 0,1457 | 0,1471 | 0,1505 | 0,1372 |
| Carotte | 624 | 0,0941 | 0,1070 | 0,0965 | 0,0971 | 0,0942 |
| **Ensemble** | **3 048** | **0,1705** | **0,1854** | **0,1957** | **0,2090** | **0,1752** |

La combinaison mixte réduit l’erreur moyenne du blé face à sa fréquence
historique. Sur les 70 places du blé, elle identifie pourtant seulement
12 baisses, contre 19 pour la référence météo et MODIS. La précision des
probabilités et la qualité du classement répondent à deux questions différentes.

## Mesures et hypothèses de calendrier

Les températures minimales et maximales journalières proviennent des mêmes
[relevés NASA POWER](https://power.larc.nasa.gov/docs/services/api/temporal/daily/)
que [Signaux](SIGNALS.md). Les empreintes des séries de 96 points
départementaux sont contrôlées avant le calcul des degrés-jours. Pour
chaque jour UTC, on prend la partie positive de la moyenne des deux
températures moins la température de base. On additionne les valeurs
quotidiennes sans plafond. La fenêtre débute le premier jour du mois
indiqué et s’arrête à la fin du dernier mois observable.

| Culture | Début et base expérimentale | Repère ayant guidé le choix |
| --- | --- | --- |
| Blé tendre | Mars, 0 °C | [Reprise et stade épi 1 cm en Auvergne, ARVALIS](https://www.arvalis.fr/infos-techniques/ble-tendre-le-stade-epi-1-cm-approche) |
| Vigne | Avril, 10 °C | [Début du cumul de Winkler, IFV, p. 9](https://www.vignevin.com/wp-content/uploads/2019/03/Actes-colloque-Entretiens-du-beaujolais-2019.pdf#page=9). Le cumul observé ici est partiel. |
| Maïs grain | Avril, 6 °C | [Exemple de semis et de cumul en Bretagne, ARVALIS](https://www.arvalis.fr/infos-techniques/mais-quels-impacts-des-fortes-temperatures-et-du-manque-deau) |
| Pomme de terre | Avril, 5 °C | [Période de plantation, ARVALIS](https://www.arvalis.fr/infos-techniques/les-cles-dune-bonne-plantation) |
| Carotte | Février, 5 °C | [Scénario de carotte primeur, Chambres d’agriculture, p. 29](https://opera-connaissances.chambres-agriculture.fr/doc_num.php?explnum_id=199580#page=29) |

Ces fenêtres nationales représentent des hypothèses de travail. Les
repères régionaux ne fournissent pas de dates par parcelle. La base de
5 °C pour les deux légumes est un choix de simulation. Le scénario de
carotte précoce représente mal les semis tardifs. Aucun stade biologique
réel n’est déduit automatiquement de ces cumuls.

## Comment les prévisions sont rejouées

- Chaque échéance du 1er du mois M utilise les mesures jusqu’à la fin de
  M−2. Les données d’environnement remontent à 2009. Le climat de
  référence utilise les années complètes du département avant l’année N
  pour les mêmes mois, au moins cinq. La végétation utilise les relevés
  valides du même mois depuis 2009 jusqu’à N−1, au moins trois.
- Les trois régressions logistiques standardisent leurs variables sur
  l’apprentissage uniquement, avec C = 0,1. Chaque année et chaque région
  font l’objet d’un entraînement distinct. La région testée est entièrement
  exclue. Les récoltes utilisables s’arrêtent en N−2, avec au moins trois
  campagnes d’apprentissage. Les publications connues tardives d’une
  récolte ou de ses cinq références sont exclues. Les dates inconnues sont
  comptées et admises. Les premières cibles datent de 2014 pour la vigne et
  de 2015 pour les autres cultures. Les sources de rendements restent
  celles de [Récoltes](HARVESTS.md).
- **Météo + MODIS** reprend les huit variables de référence de Signaux.
  **Calendrier météo** mesure les écarts de température, pluie et stock
  d’eau du sol avant la fenêtre puis les écarts de chaleur cumulée, de
  pluie, de gel, de déficit et de stock d’eau moyen pendant la fenêtre.
  Avant son ouverture, les variables de cette deuxième partie sont absentes
  du modèle. La pluie et le déficit sont cumulés, les stocks moyennés.
- **Calendrier + MODIS** ajoute le dernier écart de NDVI, sa moyenne, sa
  pente mensuelle et son minimum. La trajectoire commence jusqu’à deux
  mois avant la fenêtre ou utilise les mois d’hiver déjà disponibles.
  Elle requiert le dernier mois et au moins un autre mois valide. Les
  lacunes restent visibles et les écarts de temps sont conservés.
  **Mixte** combine 25 % de ce score et 75 % de la fréquence des baisses
  dans l’apprentissage du même modèle. Les poids sont fixes.
- Les quatre variantes partagent les mêmes cas à chaque date. Pour
  2022–2025, la référence historique élargie rend dix cas de plus
  évaluables que dans Signaux et Sélection, en mai et juillet. La
  comparaison de juin porte exactement sur les mêmes 1 742 cas.

Ces simulations portent sur les départements disposant d’une récolte
vérifiable a posteriori et de mesures suffisantes. La disponibilité des
éditions révisées au jour considéré reste incertaine. Les observations
satellites issues de la visualisation mensuelle MODIS sont des estimations
sur le département entier. Les niveaux de risque sont expérimentaux.

## Reproduire et exporter

L’API locale authentifiée expose `GET /v2/phenology/{crop}` et
`GET /v2/phenology/{crop}/export` pour `wheat`, `wine`, `maize`,
`potato` et `carrot`. Les ZIP contiennent les séries, les variables, les
probabilités, les dates de première alerte, les bilans et les coefficients
par entraînement. Les codes géographiques se lisent comme du texte.

```sh
python scripts/phenology_benchmark.py --output reports/phase32
```

Ouvrir `reports/phase32/bilan.html` hors ligne pour faire varier la part
surveillée, le modèle, la campagne et la date. Les fichiers `scores.csv` et
`campaigns.csv` reprennent la règle de 10 % de la carte. `budgets.csv`
compare les trois parts, avec les bornes du tirage aléatoire.

Pour vérifier les modèles à partir des archives embarquées avec Python
3.11, réutiliser les versions de [Signaux](SIGNALS.md).

```sh
python -m pip install -e ".[forecast]" "scikit-learn==1.8.0" "numpy==2.4.6" "scipy==1.17.1"
python -m orbitrisk.catalog.phenology_build --workers 4 --verify
```

La commande sans `--verify` remplace l’archive locale après calcul.
Pour contrôler aussi les degrés-jours depuis les relevés bruts, utiliser
`python -m orbitrisk.catalog.degree_days --verify`. Cette étape utilise
le cache de Signaux ou contacte NASA POWER si les réponses manquent.
Une révision de la source empêche la reproduction de l’édition archivée.
Les sources, attributions et limites des autres mesures sont détaillées
dans [Entraînement](TRAINING.md) et [Signaux](SIGNALS.md).
