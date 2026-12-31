# Une alerte reste-t-elle utile dans une région jamais vue ?

Dans **Entraînement → Fiabilité**, la carte montre les résultats d’une
campagne simulée. Chaque département est évalué par un modèle qui n’a
jamais appris sur sa région. L’onglet [Alertes](ALERTS.md) conserve le
modèle national pour comparaison.

La vue [Signaux](SIGNALS.md) mesure l’apport de nouvelles variables
en comparant deux algorithmes sur les mêmes départements et échéances.

## Deux exemples à rejouer

Choisir le blé tendre au 1er juin 2024. Une baisse désigne un rendement
par hectare inférieur ou égal à 90 % de la moyenne départementale des
cinq campagnes précédentes.

| Département | Région retirée | Risque recalibré | Seuil à 20 % | Seuil à 10 % | Écart observé |
| --- | --- | ---: | ---: | ---: | ---: |
| [Eure-et-Loir](http://127.0.0.1:8000/map/?view=fiabilite&crop=wheat&zone=28&year=2024&month=6) | Centre-Val de Loire | 31,1 % | 25 % | 28 % | −15,5 % |
| [Gironde](http://127.0.0.1:8000/map/?view=fiabilite&crop=wheat&zone=33&year=2024&month=6) | Nouvelle-Aquitaine | 21,9 % | 21 % | 23 % | −13,4 % |

En Eure-et-Loir, les deux réglages déclenchent une alerte. En Gironde,
choisir le plafond de 20 % dans « Règle d’alerte » permet de voir une
baisse que la règle à 10 % laisse passer. Le plafond limite la part de
fausses alertes parmi les cas sans baisse **pendant le réglage**. Le seuil
de décision, lui, s’applique au risque recalibré du département.

## Blé tendre au 1er juin, campagnes 2022 à 2025

Sur 369 observations communes aux quatre dates, 100 présentent une
baisse et 269 n’en présentent pas.

| Apprentissage et plafond | Baisses détectées | Baisses manquées | Fausses alertes | Abstentions | Taux de faux positifs | Alertes justifiées |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| National, 20 % | 64 | 36 | 98 | 0 | 36,4 % | 39,5 % |
| Région retirée, 20 % | 61 | 39 | 89 | 0 | 33,1 % | 40,7 % |
| Région retirée, 10 % | 35 | 65 | 52 | 45 | 19,3 % | 40,2 % |

Avec les mêmes modèles hors région, le réglage strict évite 37 fausses
alertes et manque 26 baisses supplémentaires. Sur ces 37 fausses alertes
évitées, 29 deviennent des décisions sans alerte et 8 des abstentions.
La proportion d’alertes justifiées reste proche de 40 %. Le taux de faux
positifs de 19,3 % dépasse encore le plafond de réglage de 10 %.

**Le résultat dépend de 2024.** Pour le vérifier, choisir « Sans la
campagne 2024 » dans le bilan. Les modèles et seuils demeurent inchangés.

| Campagne | Baisses | Détections à 10 % | Fausses alertes à 10 % | Abstentions à 10 % |
| --- | ---: | ---: | ---: | ---: |
| 2022 | 30 | 0 | 1 | 23 |
| 2023 | 9 | 1 | 28 | 11 |
| 2024 | 60 | 34 | 12 | 0 |
| 2025 | 1 | 0 | 11 | 11 |
| Ensemble sans 2024 | 40 | 1 | 40 | 45 |

## Comparaison des cinq cultures

Les bilans du 1er juin couvrent 1 802 cas sur 94 départements. Un cas
correspond à une culture, un département et une année. La vigne couvre
2021 à 2025, les autres cultures 2022 à 2025. Les valeurs suivantes
portent sur les tests hors région.

| Culture | Cas | Baisses | Détections à 20 % | Fausses alertes à 20 % | Détections à 10 % | Fausses alertes à 10 % | Abstentions à 10 % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Blé tendre | 369 | 100 | 61 | 89 | 35 | 52 | 45 |
| Vigne | 354 | 166 | 4 | 15 | 1 | 10 | 233 |
| Maïs grain | 358 | 97 | 4 | 45 | 2 | 10 | 110 |
| Pomme de terre de consommation | 367 | 72 | 18 | 94 | 8 | 57 | 0 |
| Carotte | 354 | 28 | 0 | 0 | 0 | 0 | 354 |

Une abstention n’émet aucun signal. Une baisse réelle sans signal compte
comme manquée, même pendant une abstention. Pour la carotte, aucune
décision n’a pu être prise en juin. Une carte sans fausse alerte peut
donc masquer une absence complète de couverture. Les départements voisins
et plusieurs cultures sont exposés aux mêmes conditions météo. Le nombre
de cas surestime le nombre d’expériences indépendantes.

## Protocole reproductible

1. **Réserver une région entière.** Reprendre les 13 régions et les limites
   départementales de [Backtests](BACKTEST.md). Pour chaque culture et
   chaque mois de mai à août, retirer à tour de rôle tous les départements
   d’une région. Aucune valeur de cette région ne sert à apprendre la forêt,
   la fonction de calibrage ou les deux seuils. Ses mesures entrent dans le
   calcul du score local. Ses rendements servent à vérifier les alertes.
2. **Avancer dans le temps.** À chaque campagne N, les huit mesures de
   [météo et végétation](TRAINING.md) s’arrêtent à la fin de M−2. En juin,
   la météo va de janvier à avril, le NDVI départemental MODIS Aqua vient
   d’avril et sa variation compare mars et avril. Les images de visualisation
   GIBS couvrent aussi des surfaces sans la culture étudiée. La forêt de 96
   arbres pondérée par classe s’entraîne sur les campagnes au plus égales à
   N−2. Les dates de publication connues des six rendements nécessaires à
   chaque cible sont contrôlées. Les dates inconnues restent admises et
   comptées. Des révisions historiques restent possibles.
3. **Reconstruire les scores de réglage.** Pour chaque région retirée,
   calculer de nouvelles prévisions sur les autres régions, chacune avec
   les seules campagnes admissibles à sa date. Réutiliser les anciens scores
   nationaux introduirait la région exclue dans les modèles du passé.
   Le calibrage logistique ne voit que ces scores antérieurs hors échantillon,
   pour la même échéance, jusqu’à N−2. Il exige trois campagnes, dix baisses
   et dix non-baisses. Les critères de disponibilité s’appliquent à nouveau.
4. **Comparer les règles.** Sur les mêmes scores calibrés, maximiser F2
   parmi les seuils entiers de 1 à 99 %, avec au moins une détection et
   un plafond de 20 % ou de 10 % de faux positifs. À égalité, préférer
   moins de fausses alertes puis le seuil le plus haut. Une pente non
   positive, un score constant, un historique insuffisant ou l’absence de
   seuil admissible entraînent une abstention. La décision compare le risque
   au seuil sans arrondi, égalité incluse.
5. **Comparer après émission.** Rattacher les décisions au bilan national
   sur les mêmes départements, dates, cultures et récoltes. La carte montre
   tous les cas disponibles pour le mois. Le tableau reprend exactement
   les cas communs aux quatre dates de la phase 28, y compris les nouvelles
   abstentions. Il permet de filtrer par région, par campagne ou en retirant
   une campagne du décompte. Le test national conserve la région dans ses
   données historiques. Pour mesurer l’effet du seul plafond, comparer
   les deux lignes hors région.

### Lire les contributions

À la racine de chaque arbre, relever la proportion pondérée de baisses.
Suivre le chemin de l’observation. À chaque embranchement, affecter à la
variable utilisée la différence de proportion entre les deux nœuds.
Additionner les variations par variable et en prendre la moyenne sur les
96 arbres. Le niveau de départ et les huit contributions reconstituent
le score brut à une tolérance de 10⁻¹⁰.

En Eure-et-Loir, la forêt passe de 50 % à 67,8 % avant recalibrage.
Le déficit hydrique cumulé mesuré à 0,25 mm contribue pour +11,22 points
et la température d’avril pour −6,76 points. Un signe positif indique que
le chemin suivi augmente le score. Il ne prouve ni sécheresse ni causalité.
L’ordre des divisions et les corrélations entre mesures influencent cette
répartition. Le recalibrage transforme ensuite le score brut en 31,1 %.

### Portée du test

Les paramètres et les campagnes ont déjà servi à explorer plusieurs
modèles. La séparation temporelle et régionale s’applique aux calculs de
chaque test. Une évaluation prospective reste nécessaire avant tout usage
opérationnel. Les dates simulées d’été peuvent tomber après la récolte.
Il faudrait figer en amont les règles et les sources réellement disponibles,
puis enregistrer les prévisions avant de connaître une nouvelle campagne.

## Fichiers et vérification

Sur le serveur local authentifié, utiliser `GET /v2/reliability/{crop}`
et `GET /v2/reliability/{crop}/export` avec `wheat`, `wine`, `maize`,
`potato` ou `carrot`. La consultation et l’export fonctionnent hors ligne.

- `predictions.csv` conserve les mesures, contributions, seuils et décisions
  par département et par date. Les taux sont des fractions. Les codes
  départementaux et régionaux sont à lire comme du texte.
- `scores.csv` fournit les résultats des méthodes `national`, `alert` et
  `strict`. Les périmètres sont `paired`, `annual`, `regional` et `without_year`.
- `folds.json` expose les départements et périodes d’apprentissage, les
  exclusions et les empreintes des modèles. `history.csv` conserve les scores
  hors échantillon avec le code de la région retirée dans `held_out`.
  `calibration.json` détaille les deux réglages et leurs effectifs.
- `manifest.json` référence les sources, les empreintes et la version du
  bilan national. Les références d’origine figurent dans `sources.json`.

Pour extraire les résultats, puis vérifier par réentraînement les fichiers
de l’archive embarquée dans un environnement Python 3.11, exécuter depuis
la racine du dépôt les commandes suivantes.

```sh
python scripts/reliability_benchmark.py --output reports/phase29
python -m pip install -e ".[forecast]" "scikit-learn==1.8.0" "numpy==2.4.6" "scipy==1.17.1"
python -m orbitrisk.catalog.reliability_build --verify --workers 4
```

La commande sans `--verify` remplace l’archive locale après reconstruction.
Les requêtes de l’interface ne relancent aucun apprentissage.
