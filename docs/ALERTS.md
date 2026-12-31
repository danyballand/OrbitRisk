# Alertes de baisse du rendement

Ouvrir [le blé au 1er juin 2024](http://127.0.0.1:8000/map/?view=alertes&crop=wheat&zone=28&year=2024&month=6)
dans **Entraînement → Alertes**. En Eure-et-Loir, le risque recalibré
atteint 30,5 % pour un seuil de 26 %. La baisse observée est de 15,5 %
par rapport au rendement moyen des cinq campagnes précédentes. En juin
2025 dans le même département, le risque descend à 15,6 % pour un seuil
de 22 %. Il n'y a pas d'alerte et le rendement augmente de 1,3 %.

Ces deux exemples sont des **simulations historiques**. Les données ne
permettent pas de garantir une alerte fiable pour la prochaine campagne.
Dans [Fiabilité](RELIABILITY.md), on peut retirer la région entière de
l’apprentissage et du réglage, comparer deux plafonds de fausses alertes
et examiner la contribution de chaque mesure au score brut.

## Résultats sur le blé tendre

Une baisse correspond à un rendement départemental par hectare inférieur
ou égal à 90 % de la moyenne des cinq années précédentes. On dispose de
369 couples département et année communs aux quatre échéances, dont 100
baisses, en 2022–2025. Les simulations mensuelles utilisent les mêmes cas.

| Échéance | Forêt standard à 50 % | Forêt pondérée à 50 % | Risque recalibré à 50 % | Seuil historique | Abstentions au seuil historique |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1er mai | 3 / 5 | 13 / 26 | 0 / 0 | 0 / 0 | 369 |
| 1er juin | 15 / 22 | 37 / 65 | 0 / 0 | 64 / 98 | 0 |
| 1er juillet | 52 / 11 | 58 / 35 | 0 / 0 | 58 / 50 | 185 |
| 1er août | 53 / 11 | 61 / 28 | 29 / 4 | 96 / 98 | 0 |

Chaque paire donne les baisses détectées puis les fausses alertes. Au
1er juin, le seuil historique détecte 49 baisses de plus que la forêt
standard et produit 76 fausses alertes supplémentaires. Sur les 162
alertes émises, 64 sont justifiées, soit 39,5 %. Parmi les 269 cas
sans baisse, 98 déclenchent une alerte, soit 36,4 %.

**Le résultat dépend fortement de 2024.** Cette campagne concentre
59 des 64 détections de juin. Quand on l'écarte du calcul du bilan,
il reste 5 détections sur 40 baisses et 69 fausses alertes.
Les modèles et les seuils restent identiques dans ce contrôle. Il ne
simule pas un monde où 2024 n'aurait jamais été observée.

Pour comparer avec [Saison](SEASON.md), le sous-ensemble commun du blé
compte 57 cas dont 14 baisses. En juin, la nouvelle règle détecte 12 de
ces baisses avec 9 fausses alertes. La forêt standard détecte une baisse
avec une fausse alerte. Le modèle précédent, avec NDVI et NDMI
Sentinel‑2 et seuil fixe à 50 %, ne déclenchait aucune alerte. Les
capteurs, les surfaces mesurées, les populations d'apprentissage et
les modèles changent ensemble. Cette comparaison ne mesure donc pas
l'effet du seul seuil ni celui du seul satellite.

## Étendue du test

Les 1 802 cas du bilan apparié couvrent 94 départements métropolitains
au total. Un cas correspond à une culture, un département et une campagne.
Le nombre de départements diffère selon les données disponibles.
Les résultats de chaque colonne ci-dessous concernent le seuil historique.

| Culture | Départements | Cas | Baisses réelles | Détections / fausses alertes en juin | Détections / fausses alertes en juillet |
| --- | ---: | ---: | ---: | ---: | ---: |
| Blé tendre | 93 | 369 | 100 | 64 / 98 | 58 / 50 |
| Vigne | 75 | 354 | 166 | 2 / 13 | 0 / 0 |
| Maïs grain | 91 | 358 | 97 | 6 / 39 | 4 / 76 |
| Pomme de terre de consommation | 93 | 367 | 72 | 15 / 104 | 13 / 92 |
| Carotte | 90 | 354 | 28 | 0 / 0 | 7 / 78 |

Sur la [vigne](http://127.0.0.1:8000/map/?view=alertes&crop=wine&zone=33&year=2025&month=7),
285 des 354 cas ne permettent aucune décision sur les quatre échéances.
Seul juin 2023 fournit un seuil utilisable. L'absence de signal en juillet
ne permet donc pas de conclure à l'absence de risque. Pour la carotte,
aucun seuil n'est utilisable en juin sur le panel.

Les années testées vont de 2021 à 2025 pour la vigne et de 2022 à 2025
pour les autres cultures. En 2021, l'historique des quatre autres cultures
est trop court pour régler le seuil. Leurs scores bruts restent consultables
sur la carte. Les départements voisins et les cultures d'une même année
peuvent subir les mêmes phénomènes. Ces observations ne constituent pas
1 802 expériences indépendantes.

## Rejouer une campagne sans utiliser sa récolte pour décider

1. **Observer.** Pour une émission le premier jour du mois M, la météo
   s'arrête à la fin de M−2. Il reste un mois de marge. Le signal de
   végétation utilise le NDVI de M−2 et sa variation depuis M−3 sur les
   mêmes centres de pixels. En juin, on utilise donc la météo de janvier
   à avril et les images de mars et avril. Sources et critères de couverture
   dans [Entraînement](TRAINING.md). Les mesures MODIS Aqua sont estimées
   sur les images de visualisation GIBS du département entier. Elles peuvent
   inclure d'autres cultures, des forêts et des villes.
2. **Apprendre.** Deux forêts de 96 arbres utilisent les mêmes huit
   variables et les mêmes lignes, avec les paramètres de [Prévisions](FORECAST.md).
   La seconde ajuste le poids des classes dans l'échantillon de chaque arbre
   avec [balanced_subsample](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.RandomForestClassifier.html).
   Pour une prévision de l'année N, l'apprentissage s'arrête à N−2.
   Il exige au moins deux campagnes, dix cas et les deux classes.
   Les dates connues des six récoltes nécessaires à chaque étiquette sont
   contrôlées à la date d'émission.
3. **Recalibrer.** Pour chaque culture et échéance, on conserve les scores
   antérieurs de la forêt pondérée qui ont été calculés hors échantillon.
   Ils commencent en 2017 pour la vigne et en 2018 pour les autres cultures.
   Un score ne sert au réglage de l'année N que si sa campagne est au plus
   N−2 et si aucune des dates de publication connues ne dépasse le jour
   simulé. Trois campagnes, dix baisses et dix non-baisses au minimum sont
   exigées. La régression logistique non pondérée est ajustée au logit du
   score borné entre 0,000001 et 0,999999. Si la pente est nulle ou négative,
   ou le score constant, la fréquence historique sert de repère et la règle
   s'abstient. Voir [calibration des probabilités](https://scikit-learn.org/stable/modules/calibration.html).
4. **Régler le seuil.** Parmi les seuils de 1 à 99 % par point entier,
   retenir celui qui maximise le [score F2](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.fbeta_score.html)
   sur ces mêmes campagnes passées. Le F2 privilégie le rappel. On impose
   au moins une détection et au plus 20 % de fausses alertes parmi les
   non-baisses. À égalité, on préfère moins de fausses alertes puis le seuil
   le plus élevé. Si aucun seuil ne convient, on s'abstient. Ces critères
   sont des choix exploratoires. Les chiffres de réglage ne sont pas des
   résultats de test et le plafond n'est pas garanti sur l'année suivante.
5. **Évaluer.** Le risque est comparé au seuil sans arrondi, égalité incluse.
   Ce n'est qu'après l'émission simulée que l'on rapproche les échéances et
   que l'on calcule les performances de test. L'onglet permet de comparer
   les scores bruts à 50 %, le risque recalibré à 50 % et la décision au
   seuil historique. Le score de Brier concerne la probabilité et ne change
   pas quand on modifie seulement le seuil. Le rappel mesure la proportion
   de baisses détectées et la précision la part des alertes justifiées.

## Quel dénominateur regarder ?

- **Carte et campagne** — Toutes les observations disponibles à la date
  affichée. Une décision absente est distincte d'une observation manquante.
  Les indicateurs d'une règle ne portent que sur ses décisions effectives.
- **Bilan apparié** — Même ensemble de cas aux quatre dates, disposant
  de suffisamment d'historique pour tenter le calibrage. Les abstentions
  restent visibles et ne produisent aucun signal. Une baisse sans alerte
  compte donc comme manquée. Le fichier des scores donne également le bilan
  des seuls cas avec décision, pour toutes les méthodes sur le même support.
- **Cumul depuis mai** — Chaque cas n'est compté qu'à sa première alerte,
  même si le signal se répète. Les fausses alertes s'accumulent également.
  Le 1er août peut intervenir après la récolte. Le calendrier ne permet
  pas de conclure à un nombre de semaines d'avance garanti.

**Limites de publication.** Les dates inconnues restent admises et
comptabilisées. En août 2025, tous les cas de réglage du blé (561), du maïs
(545), de la pomme de terre (564) et de la carotte (542) ont au moins une
date inconnue. Les 505 cas de la vigne ont des dates complètes. Les
[récoltes](HARVESTS.md) et les réanalyses météo peuvent avoir été révisées.
Les campagnes ont déjà servi à explorer d'autres modèles. Ces résultats
ne constituent ni une validation prospective ni une garantie de performance
sur un nouveau territoire.

## Exports et contrôle

L'API locale authentifiée expose `GET /v2/alerts/{crop}` et
`GET /v2/alerts/{crop}/export` pour `wheat`, `wine`, `maize`, `potato`
et `carrot`. La consultation et les téléchargements fonctionnent hors ligne.

Le ZIP par culture contient les décisions (`predictions.csv`), les
seuils et leurs effectifs (`thresholds.csv`), la première alerte de chaque
cas (`first_alerts.csv`), le cumul mensuel (`cumulative.csv`) et les scores
(`scores.csv`). Le champ `scope` distingue la carte, le panel, les cas
avec décision, le retrait d'une année et la comparaison avec Saison.
`pilot.csv` est fourni pour le blé et la vigne. Les prévisions historiques,
les dates de disponibilité, les exclusions, les empreintes des modèles
et les sources figurent dans `history.csv`, `folds.json`, `manifest.json`
et `sources.json`. Lire les codes départementaux comme du texte.

Pour extraire les cinq archives et trois tables comparatives depuis le
jeu embarqué, lancer la première commande. Les suivantes installent les
versions de calcul du pilote, réentraînent les deux forêts et vérifient
tous les fichiers sans modifier l'archive embarquée.

```sh
python scripts/alert_benchmark.py --output reports/phase28
python -m pip install -e ".[forecast]" "scikit-learn==1.8.0" "numpy==2.4.6" "scipy==1.17.1"
python -m orbitrisk.catalog.alert_build --verify
```

La commande sans `--verify` remplace l'archive locale après une
reconstruction complète.
