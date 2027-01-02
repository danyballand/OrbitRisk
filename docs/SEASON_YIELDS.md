# Phases 72 à 76 · Prévoir les rendements de cinq cultures

[Ouvrir le blé tendre en Eure-et-Loir au 1er juillet 2024](http://127.0.0.1:8000/map/?view=observatoire&tab=rendements&crop=wheat&zone=28&year=2024&month=7&panel=microwave&method=nonlinear).

La moyenne des cinq récoltes antérieures retenues est de **8,05 t/ha**.
Le modèle non linéaire estime **7,47 t/ha**. Le rendement observé atteint
**6,80 t/ha**. Dans cette simulation, le modèle indique le bon sens de
variation et sous-estime l’ampleur de la baisse.

Choisir **Humidité de surface** sur la carte pour examiner les mesures
satellites. Changer d’année pour comparer les printemps. Pour isoler
l’effet d’une source sur l’erreur de prévision, cliquer sur deux lignes
successives du tableau national en gardant la même sélection.

## Ce que l’on peut vérifier

| Volet | Période visée | Données utilisées |
| --- | --- | --- |
| Éditions datées · vigne | 2021–2025 | Météo, anomalies et récoltes antérieures publiées à temps |
| Sol · rétrospectif | 2021–2025 | Météo, anomalies, stock TerraClimate et récoltes révisées |
| Sol + satellite · rétrospectif | 2021–2024 | Sur les mêmes cas, comparaison des modèles avec et sans humidité de surface ESA CCI |

Les [observations de surface](SEASON_SOIL.md) sont indépendantes des indices
optiques Sentinel-2 de l’onglet [Avant récolte](PREHARVEST.md). Leur édition
s’arrête en 2024. En 2025, la carte de l’humidité satellite reste grise.
L’option **Étudier 2025 sans satellite** passe au volet avec TerraClimate.
Le bilan national porte par défaut sur toutes les campagnes vérifiables.
Choisir **Campagne sélectionnée** pour le limiter à l’année de la carte.

La [série Agreste](HARVESTS.md) des quatre cultures autres que la vigne a été
arrêtée en octobre 2026. Ses éditions d’époque manquent. La réserve
TerraClimate et l’humidité ESA CCI présentent aussi des limites de datation.
Ces analyses mesurent ce que les variables révisées expliquent a posteriori.
Elles ne démontrent pas ce qu’un bulletin en temps réel aurait prévu.

## Phase 75 · Calculer séparément pour chaque culture

Le protocole couvre les 96 départements métropolitains, trois dates et cinq
campagnes. Le rendement correspond au volume divisé par la surface. Les
résultats sont en tonnes par hectare, sauf pour la vigne en hectolitres par
hectare. Les vins et moûts proviennent des Douanes françaises.
La zone de référence est le département entier, à limites fixes.

1. Au 1er mai, juin ou juillet à 00 h UTC, arrêter la météo à la fin de mars,
   avril ou mai. Les [anomalies](SEASON_CLIMATE.md) utilisent les jours
   comparables du même poste. La pluie du dernier jour est exclue.
2. Pour le sol, conserver le dernier mois de la fenêtre. La réserve en mm
   doit couvrir au moins 80 % du département. Son écart est calculé par
   rapport au même mois des années précédentes depuis 2014, avec au moins
   trois années utilisables. Le volet satellite exige en plus une observation
   volumique de surface validée pour ce mois.
3. Calculer une référence locale positive à partir des cinq récoltes
   utilisables les plus récentes parmi les huit campagnes précédentes.
   Au moins une doit dater des trois dernières campagnes. Dans le volet daté,
   contrôler également les dates de publication de chaque exemple et de
   chaque référence à la date d’émission. Un résultat manquant reste inconnu.
4. Ajuster les [modèles de rendement](SEASON_MODELS.md) sur les écarts
   relatifs à la référence. Dans chaque volet, toutes les méthodes partagent
   les mêmes observations. L’apprentissage commence au plus tôt en 2017,
   car il faut trois printemps antérieurs. Les cibles s’arrêtent en N−2.
   La région évaluée et toutes ses stations sont retirées. Exiger au moins
   dix exemples sur deux campagnes. Sans ces conditions, indiquer le motif
   d’abstention.
5. Figer les estimations de toutes les dates avant de joindre les résultats
   définitifs. Une récolte manquante exclut le cas du calcul de l’erreur.

La méthode météo reprend les variables et la pénalité de la phase 70.
L’échantillon d’apprentissage est ici restreint aux exemples avec anomalies
et, selon le volet, aux observations du sol. Les estimations peuvent donc
différer même pour une méthode de même nom.

## Phase 76 · Mesurer la stabilité

Sur les cinq cultures, le volet sol couvre **2 018** combinaisons distinctes
de culture, département et campagne vérifiées à au moins une échéance.
Le volet avec satellite en couvre **1 525**. Les deux ensembles se recouvrent.
Le volet daté couvre 339 récoltes viticoles. Ces effectifs ne s’additionnent pas.

### Erreur absolue moyenne au 1er juillet avec données satellite disponibles

| Culture | Récoltes | Moyenne locale | Météo | + Anomalies | + Réserve | + Humidité ESA | Non linéaire |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Vigne · hl/ha | 224 | **10,820** | 12,256 | 12,631 | 12,470 | 12,589 | 15,140 |
| Blé tendre · t/ha | 280 | 0,605 | 0,689 | 0,682 | 0,676 | 0,654 | **0,596** |
| Maïs grain · t/ha | 273 | **1,401** | 1,702 | 2,065 | 2,019 | 2,066 | 1,945 |
| Pomme de terre · t/ha | 279 | **2,955** | 3,324 | 3,603 | 3,704 | 3,715 | 3,503 |
| Carotte · t/ha | 264 | **3,533** | 4,393 | 4,636 | 4,694 | 4,682 | 4,698 |

Les chiffres affichés sont arrondis après calcul. Chaque département et
campagne a le même poids. Le gain correspond à l’erreur absolue moyenne
de la référence moins celle de la méthode. Le biais est la moyenne des
estimations moins les rendements observés. La sélection **Mêmes récoltes
aux trois dates** restreint chaque échéance aux cas vérifiables à toutes
les dates pour cette culture et ce volet.

Sur le blé tendre, le gain de 0,0084 t/ha devient **−0,0846 t/ha** sans
2024 et **−0,0058 t/ha** sans le Centre-Val de Loire. L’amélioration
apparente est donc fragile. Le terme non linéaire modifie aussi la forme
du modèle. Pour isoler l’apport du satellite seul, comparer 0,676 à 0,654.

[Examiner le maïs au 1er mai](http://127.0.0.1:8000/map/?view=observatoire&tab=rendements&crop=maize&year=2024&month=5&panel=microwave&method=water).
Sur les 253 récoltes disposant de mesures satellite, la météo seule donne
une erreur de 1,306 t/ha contre 1,444 pour la moyenne locale. Le gain minimal
reste positif après retrait d’une campagne ou d’une région. Sur les 353 cas
du volet sans condition satellite, le gain météo tombe à 0,030 t/ha et
devient négatif dans certains retraits. Cette différence montre l’importance
de la sélection géographique et temporelle.

Les retraits portent sur le bilan et ne réentraînent aucun modèle. Ce sont
des analyses de sensibilité. Les départements exposés au même événement
peuvent évoluer ensemble et le recul est limité à quatre ou cinq campagnes.
Le logiciel ne choisit pas de modèle pour la saison suivante sur ces scores.

## Vérification et exports

Les routes locales authentifiées sont
`GET /v2/observatory/yields/{crop}` et
`GET /v2/observatory/yields/{crop}/export`. Les valeurs de `crop` sont
`wine`, `wheat`, `maize`, `potato` et `carrot`.

- `manifest.json` conserve les résultats, les indicateurs, les raisons
  d’abstention et les scores. `seasons_sha256` est calculé sur les lignes
  avant ajout du champ `actual`.
- `predictions.csv` conserve également les situations sans estimation.
  Importer le code département comme texte pour conserver les zéros.
- `audit.json` donne les séries, les éditions, les exemples et les paramètres.
  Chaque ajustement référence ses exemples dans `train` par indices à partir
  de zéro. Dans les volets rétrospectifs, les dates de disponibilité des
  exemples concernent seulement la météo.
- `soil.json` contient les agrégats mensuels, leur couverture et les sources.
  `sha256.json` permet de vérifier chaque fichier du ZIP.

```sh
python -m pytest -q tests/unit/test_season_*.py tests/unit/test_observatory.py
python scripts/observatory_benchmark.py --output reports/phases72-76
```
