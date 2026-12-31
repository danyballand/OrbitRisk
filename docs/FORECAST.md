# Phase 24 — Premiers modèles de récolte

[Ouvrir les estimations de baisse du blé tendre pour 2024](http://127.0.0.1:8000/map/?view=modeles&crop=wheat&target=drop_10&zone=33&year=2024)
dans **Évolutions → Entraînement → Modèles**. Sélectionne une campagne et un
département, puis passe de **Estimation** à **Observation** et **Erreur**.
Clique sur une méthode dans le tableau pour changer de modèle. Le lien
**Récoltes** affiche l’historique des surfaces et des volumes. La vue
**Données** permet de vérifier les observations utilisées.

## Ce que montrent les premiers essais

Ces chiffres ont été calculés sur l’archive de la [phase 23](TRAINING.md)
avec les 16 variables, une date simulée au 1er juillet et les observations
mensuelles arrêtées en mai. L’apprentissage se termine en 2021, la validation
porte sur 2022 et le test sur 2023–2025. Les modèles sont figés pour toute
la période d’évaluation. Chaque ligne compte une fois, quelle que soit la
surface cultivée.

### Rendement

Erreur absolue moyenne sur le test. La valeur la plus faible dans chaque
ligne est en gras. Le nombre de cas compte les couples département et année.

| Culture | Unité | Cas | Référence | Régression Ridge | Forêt aléatoire |
| --- | --- | ---: | ---: | ---: | ---: |
| Vins et moûts | hl/ha | 269 | **11,78** | 15,26 | 12,84 |
| Blé tendre | t/ha | 274 | 0,61 | 0,67 | **0,46** |
| Maïs grain | t/ha | 269 | **1,16** | 1,36 | 1,25 |
| Pomme de terre de consommation | t/ha | 274 | **3,24** | 5,58 | 3,61 |
| Carotte | t/ha | 268 | 5,95 | 7,82 | **4,74** |

La forêt réduit l’erreur de 25,0 % sur le blé et de 20,3 % sur la carotte.
Les pourcentages utilisent les scores avant arrondi. Pour la vigne, la
forêt fait mieux que la référence en validation mais moins bien en test.

### Risque d’une baisse de rendement d’au moins 10 %

La cible compare le rendement observé à la moyenne du même département
sur les cinq campagnes précédentes. Le score de Brier est la moyenne des
écarts au carré entre probabilité estimée et résultat binaire. Zéro indique
une prédiction parfaite. Les deux dernières colonnes décrivent les alertes
de la forêt au seuil de 50 %.

| Culture | Cas | Référence | Logistique | Forêt | Baisses détectées / observées | Fausses alertes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Vins et moûts | 216 | **0,282** | 0,285 | 0,294 | 18 / 105 | 9 |
| Blé tendre | 274 | 0,191 | 0,128 | **0,089** | 46 / 69 | 8 |
| Maïs grain | 268 | **0,150** | 0,208 | 0,278 | 4 / 31 | 76 |
| Pomme de terre de consommation | 274 | **0,086** | 0,109 | 0,132 | 4 / 25 | 24 |
| Carotte | 266 | **0,062** | 0,069 | 0,083 | 0 / 15 | 5 |

Sur le blé, le score agrégé masque de fortes différences par campagne.
En 2023, la forêt manque les 10 baisses et produit 2 fausses alertes.
En 2024, elle en détecte 46 sur 58 avec 6 fausses alertes. En 2025, elle
manque l’unique baisse. **Ces résultats ne suffisent pas à établir une
capacité d’alerte régulière.** Les probabilités restent à calibrer.

### Écart à la moyenne des cinq campagnes précédentes

L’erreur s’exprime en points de pourcentage. Sur le blé tendre, la régression
atteint 9,32 points et la forêt 10,14 points, contre 11,32 pour la référence.
Sur les quatre autres cultures, la référence donne la plus petite erreur.
Sur l’ensemble des quinze expériences, au moins un modèle entraîné améliore
la référence dans quatre cas. Tous les résultats sont consultables dans
le fichier de synthèse généré par le script ci-dessous.

## Protocole

- Une expérience porte sur une culture, une cible, une date, un ensemble
  de variables et un découpage. Les trois méthodes sont comparées sur les
  mêmes observations admissibles. Les départements gris n’ont pas de ligne
  publiée ou ne satisfont pas les [conditions de couverture](TRAINING.md).
- Pour le rendement, la référence est la médiane des cinq dernières lignes
  admissibles du département dans l’apprentissage. Avec trois ou quatre
  lignes, elle les utilise toutes. En dessous de trois, elle utilise la
  médiane de toutes les lignes d’apprentissage de la culture. Pour l’écart,
  la référence vaut zéro. Pour la baisse, elle vaut la fréquence des
  baisses dans l’apprentissage. Ces références restent fixes en test.
- Les régressions utilisent une standardisation ajustée sur les seules
  observations d’apprentissage. Les deux cibles continues utilisent Ridge
  avec `alpha=10`. La classe binaire utilise une régression logistique
  pénalisée L2 avec `C=0.1` et au maximum 1 000 itérations.
- La forêt utilise 96 arbres, une profondeur maximale de 7, au moins 6
  observations par feuille et 75 % des variables candidates par séparation.
  La graine vaut 24. Le classifieur moyenne les probabilités des feuilles.
  Les estimations de rendement sont bornées à zéro et les écarts à −100 %.
- Aucune méthode n’est choisie automatiquement sur le test. La forêt est
  affichée à l’ouverture pour faciliter la comparaison. Les scores par
  période sont recalculés sur toutes les lignes, sans faire la moyenne
  des scores annuels. Une métrique mathématiquement indéfinie reste vide.
- Une récolte d’apprentissage dont la notice est postérieure à la première
  date de validation est écartée. Pour une cible relative, cette exclusion
  se propage aux cinq références ultérieures concernées. Les notices
  manquantes restent inconnues. L’année, le code départemental et les
  résultats de récolte restent hors des entrées des deux modèles appris.
- Le passage d’une sélection de variables à une autre peut changer les
  départements admissibles. Pour mesurer l’apport du satellite ou du sol,
  refaire les apprentissages et les évaluations sur des identifiants communs.

## Carte et simulation météo

Les couleurs de rendement sont recalculées par quantiles pour chaque carte.
Les cartes d’écart, de probabilité et d’erreur utilisent des seuils fixes.
L’erreur signée correspond à l’estimation moins l’observation. Pour le risque,
une baisse observée vaut 100 % et une absence de baisse vaut 0 %. L’erreur
est exprimée en points. Une valeur négative indique une sous-estimation.

Dans **Simuler une autre météo**, change le cumul de pluie ou la température
moyenne. Les autres entrées restent fixes, y compris les mesures du dernier
mois. Le cumul doit donc au moins couvrir la pluie de ce dernier mois. Les
résultats sont calculés séparément de la carte et des scores. Un avertissement
signale les variables hors de l’intervalle observé lors de l’apprentissage.
Cette expérience de sensibilité ne permet pas de déduire une relation causale.

**Portée.** Les variables représentent l’ensemble du département. Le NDVI
est une estimation issue d’images de visualisation, sans masque de culture.
Les sols et le relief sont fixes et peuvent identifier indirectement un
territoire. Les campagnes d’un même département et les départements voisins
sont liés. Les 274 observations de blé couvrent seulement trois années de
test. Les archives révisées ne certifient pas les dates de disponibilité
historiques. Selon la culture, une partie de la récolte peut avoir commencé
avant la date simulée. La [phase 25](BACKTEST.md) rejoue chaque campagne à
cinq dates, avec exclusion géographique facultative, contrôle des notices
et comparaison des probabilités aux fréquences observées.
Les résultats de ce premier test sont désormais connus. Une nouvelle
optimisation demandera une évaluation indépendante.

## Reproduire et réutiliser

Depuis la racine du dépôt, l’option `forecast` installe scikit-learn.
L’expérience de référence utilise la version 1.8.0. Les données sont
embarquées dans le paquet. Le script produit quinze archives et une table
`scores.csv` de validation et de test.

```sh
python -m pip install -e ".[forecast]"
python scripts/forecast_benchmark.py --output reports/phase24
```

Dans la synthèse, `improvement_pct` vaut 100 × (référence − score) / référence.
Une valeur positive indique une réduction de l’erreur. Les CSV utilisent
la virgule comme séparateur et le point décimal. Conserver les codes INSEE
sous forme de texte.

Chaque ZIP fournit les modèles en JSON, les paramètres et versions dans
`manifest.json`, la provenance dans `sources.json`, les lignes effectivement
utilisées dans `train.csv`, les estimations et rejets dans `predictions.csv`,
les scores par période et par année dans `scores.csv` et un exemple d’entrée.
Le fichier `model.json` suffit pour recalculer une estimation avec OrbitRisk
sans réentraînement et sans charger scikit-learn.

```python
import json
from zipfile import ZipFile
from orbitrisk.timeseries.forecast import predict

with ZipFile("reports/phase24/wheat-drop_10.zip") as archive:
    model = json.loads(archive.read("model.json"))
    values = json.loads(archive.read("example.json"))

print(predict(model, department=values["department"], x=values["x"]))
```

Remplacer les valeurs de `x` par les mesures complètes du département visé,
dans les unités et fenêtres de `manifest.json`. Le résultat contient les
clés `baseline`, `linear` et `forest`. Pour `drop_10`, les valeurs sont des
probabilités entre 0 et 1. L’exemple décrit une observation historique.

Les trois routes locales nécessitent la clé `X-API-Key`, le mode
`ORBITRISK_LOCAL_WORLD=1` et les mêmes [paramètres que la base](TRAINING.md).

- `GET /v2/atlas/forecast` entraîne ou réutilise l’expérience et retourne
  les lignes de validation et de test avec les scores et diagnostics.
- `GET /v2/atlas/forecast.zip` retourne l’archive de l’expérience.
- `POST /v2/atlas/forecast/scenario` attend les mêmes paramètres d’URL
  et un corps JSON contenant `department`, `x` et la `version` retournée
  par le premier appel. Aucun résultat de récolte n’est requis. Une version
  périmée provoque une réponse 409.
