# Phase 39 — Combien de baisses repère-t-on en abaissant le seuil d’alerte ?

Sur **269 récoltes départementales** de 2021 à 2025, la régression
logistique météo détecte 9 des 135 baisses au seuil de 50 %. À 35 %,
elle en détecte 73. Les 64 détections supplémentaires s’accompagnent de
36 fausses alertes supplémentaires. En 2025, elle manque encore 20 baisses
sur 23 à ce seuil. **Aucun seuil n’est validé pour déclencher une alerte
en conditions réelles.**

La [phase 40](WINE_CALIBRATION.md) teste la correction de ces probabilités
à partir des seules récoltes déjà publiées. Elle distingue l’erreur sur
le niveau annuel de risque et celle sur les écarts entre départements.

Ouvrir [Entraînement → Seuils](http://127.0.0.1:8000/map/?view=seuils&crop=wine&zone=33&year=2025&month=7&panel=weather&model=logit&threshold=35&period=season)
et sélectionner « Saison » et « Mêmes récoltes ». Le département choisi
sert à examiner un exemple. Le bilan de droite concerne l’ensemble des
départements admissibles pour la période choisie. En Gironde en 2025,
la probabilité météo ne dépasse jamais 26,9 % malgré une baisse de 10,5 %.

## Lire les alertes

Une baisse correspond à une perte d’au moins **10 % du rendement viticole
par hectare** par rapport à la moyenne des cinq campagnes précédentes.
Le curseur règle la probabilité nécessaire pour donner l’alerte, sans
modifier cette définition. Les 15 seuils vont de 10 à 80 % par pas de
5 points. La probabilité avant arrondi doit atteindre ou dépasser le seuil.
Sur une saison, une seule alerte suffit et chaque récolte compte une fois.

| Seuil météo, régression logistique | Baisses détectées | Baisses manquées | Fausses alertes |
| ---: | ---: | ---: | ---: |
| 50 % | 9 | 126 | 2 |
| 45 % | 18 | 117 | 9 |
| 40 % | 33 | 102 | 22 |
| 35 % | 73 | 62 | 38 |
| 30 % | 107 | 28 | 75 |

À 35 %, 73 des 111 alertes sont justes (65,8 % de précision). Elles
repèrent 54,1 % des baisses (rappel). La forêt aléatoire repère 54 baisses
et déclenche 56 fausses alertes à ce même seuil. Le boosting en repère
51 pour 61 fausses alertes. La fréquence historique ne franchit pas 35 %.

| Campagne à 35 %, régression logistique | Récoltes | Baisses détectées sur les baisses observées | Fausses alertes |
| --- | ---: | ---: | ---: |
| 2021 | 55 | 29 / 44 | 4 |
| 2022 | 56 | 4 / 6 | 9 |
| 2023 | 46 | 7 / 13 | 15 |
| 2024 | 62 | 30 / 49 | 5 |
| 2025 | 50 | 3 / 23 | 5 |

Le seuil de 35 % illustre le compromis après examen des résultats.
Choisir un seuil sur ces cinq années puis lui attribuer ces performances
comme prévision future donnerait une évaluation optimiste.

## Comment les prévisions sont comparées

La comparaison reprend les [sources, dates et exclusions de la phase 38](WINE_CALENDAR.md).
Chaque méthode reçoit les mêmes exemples à l’intérieur de chaque volet,
région, année et échéance. Les 305 ajustements admissibles se répartissent
entre 247 pour la météo et 58 pour le volet satellite. La région testée
est exclue en entier. Pour prédire l’année N, les rendements d’apprentissage
ne dépassent jamais N−2. Les données doivent être disponibles avant le
1er du mois simulé. Les mesures vont de mars à la fin du mois M−2.

- La référence est la fréquence des baisses dans l’échantillon d’apprentissage.
- La régression logistique utilise C = 0,1. Les moyennes et écarts types
  sont estimés sur les exemples d’apprentissage.
- La forêt aléatoire comporte 64 arbres de profondeur maximale 4. Chaque
  séparation examine la racine carrée du nombre de variables, arrondie à l’entier inférieur.
- Le gradient boosting ajuste 32 arbres de profondeur maximale 2 au taux
  de 0,05. Les deux ensembles d’arbres ont une taille minimale de feuille
  de 5 % de l’apprentissage et une graine aléatoire fixée à 39.

La météo comprend la température moyenne du dernier mois, la pluie cumulée,
les jours de gel, les jours atteignant 25 °C et la plus longue série de ces
jours chauds. Le volet satellite ajoute les indices de végétation (NDVI)
et d’humidité (NDMI) de Sentinel‑2 sur les vignes du parcellaire N−2,
pour le dernier mois et, dès juin, en moyenne depuis mars. La date de
diffusion de la version exacte du parcellaire reste inconnue. Ce volet
reste rétrospectif.

« Toutes » inclut chaque prévision disponible. Sur 480 couples département
et année, 415 ont au moins une prévision météo, dont 335 ont un résultat
vérifiable. Les alertes invérifiables sont comptées séparément. Une absence
de prévision est une abstention. « Mêmes récoltes » exige quatre prévisions et
un rendement vérifiable. La météo couvre alors 75 départements et 269 récoltes.
Le volet satellite passe de 26 récoltes vérifiables à **12**, dont 7 baisses.
Ces deux populations diffèrent. On ne peut pas déduire la valeur ajoutée
des images en soustrayant leurs scores. La phase 38 compare la météo et
les images sur les mêmes cas.

## Les probabilités et le classement sont-ils fiables ?

Le score de Brier est la moyenne des carrés des écarts entre probabilité
et résultat (0 ou 1). Plus il est bas, mieux c’est. Les quatre colonnes
portent sur les mêmes 269 récoltes météo. On évalue les probabilités à
chaque date, sans traiter le maximum d’une saison comme une probabilité.

| Méthode | 1er mai | 1er juin | 1er juillet | 1er août |
| --- | ---: | ---: | ---: | ---: |
| Fréquence | 0,3094 | **0,2983** | 0,3023 | 0,3007 |
| Régression logistique | **0,2959** | 0,3087 | **0,2975** | **0,2904** |
| Forêt aléatoire | 0,3121 | 0,3123 | 0,3096 | 0,3243 |
| Boosting | 0,3182 | 0,3099 | 0,3044 | 0,3247 |

En juillet, la régression prévoit en moyenne **25,0 %** de risque pour
**50,2 %** de baisses observées. Cette sous-estimation aide à comprendre
pourquoi si peu d’alertes passent le seuil de 50 %. En donnant le même
poids à chacun des 122 couples station et année, le Brier de juillet passe
à 0,2863 contre 0,2873 pour la fréquence. Plusieurs départements partagent
une station et les résultats d’une même campagne peuvent être corrélés.

L’AUC mesure la part des paires où une récolte en baisse est classée
plus risquée qu’une récolte sans baisse, avec un demi-point par égalité.
En juillet, elle atteint 0,676 toutes années confondues et **0,467** en
ne comparant que des départements de la même année. Chaque paire admissible
a le même poids. Un classement aléatoire donne 0,5 en moyenne. La capacité
à distinguer les départements à risque au sein d’une campagne reste incertaine.

## Quelles mesures font varier le risque ?

On remplace un groupe de mesures à la fois par ses médianes d’apprentissage.
L’effet local est la probabilité initiale moins celle recalculée par le même
modèle. Les effets ne s’additionnent pas et n’établissent aucun lien causal.
Le gain de Brier mesure la dégradation du score après substitution. Les
bornes indiquent les extrêmes obtenus en retirant successivement chaque
campagne du bilan, sans réentraîner. Ce contrôle mesure la sensibilité à
une année et ne fournit pas un intervalle de confiance.

En juillet, la température de mai modifie le risque de la régression météo de
7,47 points en moyenne absolue. Son gain de Brier est de 0,0227 et reste
positif en retirant une campagne à la fois (0,0122 à 0,0371). En juin,
la température d’avril déplace davantage le risque (10,51 points), mais
son gain change de signe selon l’année retirée (−0,0147 à 0,0273).

## Reproduire et cartographier

Avec le paquet installé et son option Python `forecast`, ces commandes
rejouent les calculs sur les fichiers locaux puis génèrent le bilan.

```sh
python -m orbitrisk.catalog.wine_models_build --verify
python scripts/wine_models_benchmark.py --output reports/phase39
```

Ouvrir `reports/phase39/bilan.html` hors ligne pour explorer la carte.
Les 96 départements y restent visibles, y compris ceux sans résultat.
L’API locale expose `GET /v2/wine-models/wine` et son suffixe `/export`.
Le ZIP contient les 480 géométries département-année avec leurs probabilités,
les résultats par seuil et campagne, les classes de calibration de 10 points,
les effets locaux, les exemples d’apprentissage et les empreintes des fichiers.
Consulter `LIRE.txt` pour les colonnes, et conserver les codes en texte
lors de l’import dans un SIG.
