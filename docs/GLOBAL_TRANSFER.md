# Phase 80 · Tester le transfert des modèles entre pays

Le modèle peut-il estimer une variation du rendement en apprenant uniquement
sur des récoltes étrangères ? Pour l’évaluer, on retire **toutes les campagnes
du pays testé** de l’ajustement, puis on refait le calcul en les réintégrant.
Dans les deux cas, on garde le même calendrier, les mêmes anomalies du pays
testé et la même référence locale de rendement.

Cette référence en tonnes par hectare reste nécessaire pour convertir la
variation estimée en rendement. Le test suppose donc un historique local.
Une amélioration moyenne ne garantit pas la fiabilité du modèle dans un pays
particulier, ni la détection des pertes extrêmes.

## Constituer les groupes de comparaison

Pour chaque culture et année de récolte N, chaque observation correspond à
un seul pays et une seule campagne. Les cibles d’apprentissage s’arrêtent à
**N−2**. Une campagne de janvier N a pour échéance le 1er décembre de N−1.
Les mesures météo doivent se terminer strictement avant l’échéance de leur
campagne. Une date incohérente, un doublon ou une cible de test fournie au
modèle interrompt le calcul.

Il faut au moins **15 observations, trois pays étrangers et trois campagnes**
après l’exclusion du pays testé. Sinon les cinq méthodes s’abstiennent
ensemble. Les observations admissibles ont le même poids. Un pays ayant
un historique plus long peut donc contribuer davantage à l’ajustement.

| Méthode | Variables | Pays d’apprentissage |
| --- | --- | --- |
| `baseline` | Référence locale fournie | Aucun ajustement |
| `drift` | Variation moyenne des exemples admissibles, sans météo | Autres pays |
| `weather` | Anomalies de température moyenne et de pluie | Autres pays |
| `specific` | Quatre anomalies et deux interactions propres à la culture | Autres pays |
| `pooled` | Même spécification que `specific` | Tous les pays admissibles, pays testé inclus |

Comparer `drift` aux méthodes météo permet de séparer la variation moyenne
des rendements étrangers des effets des anomalies climatiques. Le terme
constant utilise les mêmes variations écrêtées que les régressions.

Comparer `specific` à `pooled` sur les mêmes récoltes pour étudier le coût
de l’exclusion. Les deux modèles peuvent coïncider quand le pays testé n’a
aucun exemple admissible. La comparaison de `weather` à `specific` mesure
l’effet conjoint de deux variables supplémentaires et de deux interactions.

## Hypothèses fixées avant comparaison

On note T l’anomalie de température moyenne (`temp_c`), P celle de pluie
(`rain_mm`), H celle du maximum des températures mensuelles moyennes
par pixel (`peak_c`) et D celle du cumul des déficits mensuels positifs
entre évapotranspiration potentielle et pluie (`deficit_mm`). Les températures
sont en °C et les quantités d’eau en mm. Le terme T × P permet, par exemple, à la pente associée à la
température de varier selon la pluie.

| Culture | Première interaction | Seconde interaction |
| --- | --- | --- |
| Blé | T × P | H × D |
| Maïs | T × D | P × H |
| Riz | T × H | P × D |
| Soja | T × D | H × D |
| Pomme de terre | T × P | P × H |

Ces paires sont des hypothèses exploratoires. Leur nombre est constant et
aucune n’est choisie à partir de la performance sur les années évaluées.
Des corrélations entre pluie, température et déficit compliquent l’interprétation
des coefficients. Aucun effet causal n’est établi.

## Reproduire une prévision

1. Pour chaque observation d’apprentissage, calculer la variation en pourcentage
   du rendement par rapport à sa référence locale. Une variation sous −100 %
   est invalide. Les hausses de plus de 100 % sont ramenées à 100 % lors de
   l’ajustement pour limiter l’effet de références exceptionnellement faibles.
   Le rendement observé pour la vérification conserve sa valeur d’origine.
2. Centrer chaque variable sur la moyenne d’apprentissage et la diviser par
   son écart type de population, remplacé par 1 sous 10⁻⁸. Limiter le score
   standardisé à l’intervalle [−3, 3]. Calculer les deux produits éventuels
   à partir de ces scores, puis standardiser et borner chaque produit de la
   même manière, avec ses propres paramètres d’apprentissage.
3. Ajuster une régression ridge avec constante libre. Le critère prend la
   somme des carrés des erreurs plus dix fois la somme des carrés des
   coefficients. Le bornage limite les extrapolations et peut atténuer la
   réponse à des événements extrêmes.
4. Dans l’audit d’un pays, prendre les variables dans l’ordre `columns`,
   puis les produits dans l’ordre `interactions`. Utiliser les paramètres
   `center` et `scale` de la méthode. La variation estimée est `intercept`
   plus la somme des produits de chaque coefficient `coef` et de la valeur
   transformée correspondante. Multiplier la référence locale par un plus
   cette variation divisée par cent. Ramener tout rendement négatif à zéro.

Chaque groupe conserve les pays et les années d’apprentissage étrangers,
leur nombre d’exemples `n`, l’effectif du contrôle `pooled_n`, les paramètres
des méthodes et le motif éventuel d’abstention. Les dates décrivent les
périodes observées. Elles ne prouvent pas que les éditions révisées des
données étaient effectivement publiées à l’échéance.

```sh
python -m pytest -q tests/unit/test_global_transfer.py
```
