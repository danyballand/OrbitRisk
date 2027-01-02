# Phase 74 · Comparer les modèles de rendement avant récolte

Le 1er juillet 2025 en Gironde, le volet viticole avec éditions datées
compte 315 exemples d’apprentissage de 2017 à 2023. La référence locale
vaut **39,07 hl/ha**. Le modèle météo estime **38,30 hl/ha**, celui avec
[anomalies locales](SEASON_CLIMATE.md) **40,27 hl/ha** et le modèle non
linéaire **42,26 hl/ha**. La récolte publiée ensuite atteint **34,95 hl/ha**.
Sur ce cas, le modèle météo reste le plus proche de la valeur observée.

## Comparer sur les mêmes départements et campagnes

Pour chaque culture, échéance et volet, toutes les méthodes partagent les
mêmes exemples d’apprentissage et les mêmes départements à prévoir.
Les différences de couverture entre les volets peuvent modifier les résultats.
Pour isoler l’apport de l’humidité satellite, comparer les étapes `soil`
et `satellite` **dans le volet où les deux mesures existent**.

| Méthode | Variables et ajustement |
| --- | --- |
| `baseline` | Moyenne locale des cinq récoltes retenues |
| `water` | Les neuf indicateurs de température et de pluie d’[Avant récolte](PREHARVEST.md) |
| `anomaly` | Les neuf indicateurs et les quatre écarts au passé de la station |
| `soil` | Les variables précédentes, la réserve d’eau du mois et son écart à la moyenne antérieure |
| `satellite` | Les variables du volet avec sol et l’humidité de surface mesurée par satellite |
| `nonlinear` | Toutes les entrées disponibles dans ce volet, avec deux pentes par indicateur et une interaction météo |

Les étapes `soil` et `satellite` figurent uniquement dans les volets qui
utilisent ces sources. Le volet avec éditions datées s’arrête aux anomalies
pour les entrées du modèle non linéaire. Les volets rétrospectifs utilisent
des éditions dont la disponibilité historique n’est pas établie.
Le champ `latest` porte sur les entrées datées de l’apprentissage. Dans
les volets rétrospectifs, cette date concerne la météo seule.

La campagne prévue N et la campagne N−1 sont exclues des cibles
d’apprentissage. Les exemples de la région évaluée et ceux qui partagent
une de ses stations sont retirés. Il faut au moins dix exemples et deux
années d’apprentissage. Si ce seuil manque, toutes les méthodes s’abstiennent.
La nécessité de connaître les printemps antérieurs réduit l’échantillon
par rapport aux [phases 67 à 71](PREHARVEST.md), même pour `water`.

## Calculer une estimation

La cible est la variation du rendement en pourcentage de la référence
locale. Pour chaque méthode ajustée, les entrées sont centrées sur la moyenne
de l’apprentissage et divisées par leur écart type de population. Un écart
type inférieur à 10⁻⁸ est remplacé par 1. La régression ridge minimise la
somme des carrés des erreurs augmentée de dix fois la somme des carrés des
coefficients. La constante reste libre. La pénalité de 10 et les variables
sont fixées avant l’évaluation.

Pour le modèle non linéaire, on ramène d’abord chaque valeur à l’intervalle
observé pour cet indicateur dans l’apprentissage. Puis on construit, dans
cet ordre, les colonnes suivantes.

1. Les indicateurs dans l’ordre du champ `columns`.
2. Pour chacun, la distance absolue à sa moyenne d’apprentissage. Ces
   distances permettent de donner des pentes différentes aux valeurs
   au-dessus et au-dessous de la moyenne.
3. Le produit des anomalies de température et de pluie, chacune centrée
   sur sa moyenne d’apprentissage. Cette interaction permet de faire
   varier l’effet estimé de la chaleur selon la pluie.

On applique ensuite la même standardisation et la même régression à cette
matrice élargie. Les valeurs extrêmes en dehors du domaine observé donnent
la même réponse que la borne la plus proche pour l’indicateur concerné.
Ce choix limite les extrapolations et peut atténuer la réponse à un épisode
climatique inédit.

Une variation estimée de −12 % donne 0,88 fois la référence locale.
Le rendement final est borné à zéro. Les résultats sont des estimations
ponctuelles dans l’unité de la culture. Une amélioration d’erreur moyenne
ne prouve pas qu’une méthode détecte mieux les fortes baisses.

## Reproduire le calcul

Dans l’audit de chaque zone exclue, les indices désignent les lignes
d’apprentissage retenues. Pour les régressions linéaires, prendre les
`width` premières variables de `columns`. Pour le modèle non linéaire,
les champs `minimum`, `maximum`, `knots` et `interaction` permettent de
reconstruire la matrice ci-dessus. Chaque ajustement conserve les moyennes
`center`, les échelles `scale`, les coefficients `coef` et la constante
`intercept`. Toutes les transformations sont calculées sur les lignes
d’apprentissage, avant la comparaison aux récoltes observées.

```sh
python -m pytest -q tests/unit/test_season_models.py
```
