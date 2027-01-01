# Phases 47 et 48 — Corriger et comparer les probabilités de baisse

La question posée au **1er juillet** est la suivante. Quelle est la probabilité
que le rendement à l’hectare d’une culture dans un département baisse d’au moins
10 % par rapport à la moyenne des cinq campagnes précédentes ?

Le [réseau viticole de la phase 46](WINE_NETWORK.md) avait sous-estimé la part
des baisses en 2024 et en 2025. Deux pistes sont testées ici. La première ajuste
le niveau de risque et la confiance accordée aux écarts locaux. La seconde
permet à la température, à la pluie et aux autres mesures d’interagir dans
des arbres de décision.

## Six estimations sur les mêmes récoltes

| Clé | Estimation | Données utilisées |
| --- | --- | --- |
| `frequency` | Fréquence historique des baisses | Résultats d’apprentissage |
| `weather` | Régression logistique météo | Météo seule |
| `logistic` | Régression logistique enrichie | Toutes les variables du volet |
| `calibrated` | Régression enrichie recalibrée, avec repli documenté | Mêmes variables et simulations sur le passé |
| `trees` | Arbres à seuils aléatoires, ExtraTrees | Toutes les variables du volet |
| `boosting` | Arbres ajustés successivement, Gradient Boosting | Toutes les variables du volet |

Pour chaque culture, campagne N et région à évaluer, la région entière est
retirée de l’apprentissage. Les campagnes d’apprentissage s’arrêtent au plus
tard à N−2. Il faut au moins dix lignes, deux campagnes et des cas avec et
sans baisse. Les six estimations partagent les mêmes lignes d’apprentissage
et de test, y compris pour la météo seule. Une ligne représente un département
et une année, sans pondération par la surface. Les résultats des récoltes à
vérifier interviennent après le calcul des probabilités.

## Phase 47 — Mesurer et corriger la sous-estimation

Les deux régressions logistiques standardisent les données sur les seules lignes
d’apprentissage. Elles reprennent la régularisation L2 de la phase 46 avec
`C = 0,1`. Une nouvelle échelle et de nouveaux coefficients sont calculés
à chaque ajustement. La calibration s’applique à la régression enrichie.

Pour évaluer, par exemple, une région en **2025**, on constitue un historique
hors de cette région jusqu’en **2023** au plus tard. Dans cet historique, pour
simuler chaque ancienne campagne t, le modèle et la fréquence de référence
sont recalculés jusqu’à t−2. Ainsi la simulation de 2023 utilise au plus les
résultats de 2021. Une simulation interne exige elle aussi dix lignes, deux
campagnes et les deux classes. Les années manquantes ne raccourcissent pas
le délai de deux ans.

On rapproche ensuite ces probabilités internes des baisses connues pour t.
Cette validation reste temporelle au sein des territoires d’apprentissage.
Un département peut donc participer à une validation après avoir fourni des
observations antérieures. La région réservée au test final demeure exclue
de tous les calculs internes. Les éditions des données sont celles du jeu
d’apprentissage externe. Cette procédure ne reconstitue pas les éditions
disponibles à chacune des anciennes échéances internes.

**Si la validation fournit moins de 30 cas, moins de deux campagnes ou une
seule classe, la colonne recalibrée reprend exactement la fréquence historique.**
Le champ `calibrated` de la ligne vaut alors faux. Le nombre de cas et le motif
figurent dans `calibration_n` et `calibration_reason`. Ce repli maintient une
comparaison à effectif constant. Pour mesurer l’effet propre de la correction,
consulter aussi les seules lignes où elle a effectivement été ajustée.

### Comment la correction est calculée

On note p la probabilité logistique, f la fréquence des baisses dans
l’apprentissage correspondant et q la probabilité corrigée. Le logit est
le logarithme du rapport entre la probabilité d’un événement et celle de
son contraire. La correction suit la formule

```text
logit(q) = logit(f) + b + w × (logit(p) − logit(f))
```

Le décalage b agit sur le niveau général du risque. Le poids w, compris entre
0 et 1, permet d’atténuer les écarts à la fréquence. À poids nul, tous les
départements d’un même ajustement reçoivent la même fréquence corrigée.
Avec w égal à 1 et b nul, on retrouve la régression enrichie.

Les deux paramètres minimisent la somme des pertes logarithmiques des
simulations internes augmentée de `4 × (b² + w²) / 2`. Cette pénalisation
favorise les corrections prudentes autour de la fréquence quand l’historique
est court. Le calcul utilise directement les scores de la régression avant
conversion en probabilités. L’audit conserve `offset`, `weight` et, dans
`calibration_folds`, les années d’apprentissage, les effectifs, la fréquence
et la probabilité moyenne de chaque simulation interne.

## Phase 48 — Tester des relations non linéaires

- **ExtraTrees** construit 48 arbres de profondeur maximale 5, avec au moins
  quatre observations par feuille. Les seuils de coupure sont aléatoires.
  Le nombre initial de variables candidates à chaque séparation est la
  partie entière de la racine carrée du nombre de variables. Les probabilités
  des feuilles sont moyennées entre arbres.
- **Gradient Boosting** ajoute 32 arbres de profondeur maximale 2 pour
  améliorer progressivement la perte logarithmique. Le taux d’apprentissage
  est de 0,05 avec au moins quatre observations par feuille.

Les arbres utilisent les mesures dans leurs unités d’origine. La graine
aléatoire est fixée à 48 pour les deux méthodes. L’audit conserve les paramètres
et la version de scikit-learn. Aucun réglage automatique sur les résultats
de la campagne à évaluer n’est effectué.

## Interpréter le bilan

Le score de Brier est la moyenne des erreurs de probabilité au carré. Un
score plus faible indique une erreur plus faible. Comparer les méthodes sur
les mêmes campagnes et départements. Une meilleure moyenne peut cacher une
sous-estimation lors d’une campagne difficile. Vérifier aussi, année par
année, la probabilité moyenne et la proportion observée de baisses.

Les départements peuvent subir des chocs communs. Les années de test déjà
examinées en phase 46 restent exploratoires. Une amélioration sur ces années
demande confirmation sur des récoltes ultérieures avant toute alerte.

Les contrôles du [module de calcul](../src/orbitrisk/timeseries/crop_models.py)
se lancent depuis le dépôt avec les options Python `forecast` et `dev`.

```sh
python -m pytest -q tests/unit/test_crop_models.py
```
