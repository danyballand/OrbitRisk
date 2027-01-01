# Phase 31 — Quand émettre une prévision de baisse du rendement ?

Dans **Entraînement → Sélection**, choisir une culture, une campagne, une
échéance et un département. Le modèle vise une baisse du rendement par
hectare d’au moins 10 % par rapport à la moyenne des cinq récoltes
précédentes. La carte distingue les alertes, les prévisions sous le seuil
de 50 %, les abstentions et les départements sans données comparables.

**Le bilan 2022–2025 reste insuffisant pour un usage opérationnel.** Sur
417 baisses distinctes en France métropolitaine, 31 déclenchent au moins
une alerte entre mai et août. Seules 4 sont signalées dès le 1er juin.
Les candidats retenus font en moyenne moins bien que la fréquence
historique de baisse calculée hors région.

[Calendrier](PHENOLOGY.md) élargit la comparaison à sept campagnes et
mesure les détections à nombre de départements surveillés égal.

## Un exemple en Eure-et-Loir

Ouvrir [le blé au 1er juin 2024](http://127.0.0.1:8000/map/?view=selection&crop=wheat&zone=28&year=2024&month=6).
Dans « Classement et contrôle hors région », la régression logistique
avec anomalies de végétation arrive en tête sur 344 cas de 2018 à 2021.
Son erreur de 0,1463 dépasse celle de la fréquence historique, à 0,1460.
OrbitRisk s’abstient. Le tiret dans la case du risque signifie qu’aucune
probabilité n’est émise.

Passer au [1er août](http://127.0.0.1:8000/map/?view=selection&crop=wheat&zone=28&year=2024&month=8).
La forêt aléatoire avec les 18 variables départementales fait mieux que
la fréquence sur les 349 cas du classement, puis sur les 88 cas du
contrôle de 2022. Son score brut atteint 91,9 % dans le département.
Le rendement observé a reculé de 15,5 %. Le calendrier montre aussi
les trois abstentions précédentes. Une alerte en août peut arriver après
la récolte. Le lien « Signaux » permet de revenir aux mesures utilisées.

## Quand survient la première alerte ?

Le fichier `campaigns.csv` regroupe les échéances par culture, département,
année et échantillon. Le tableau suivant porte sur 1 767 récoltes distinctes
dans 95 départements, toutes les cultures confondues, hors sites pilotes.
Chaque ligne cumule les résultats depuis le 1er mai. Les effectifs
augmentent quand des départements deviennent évaluables plus tard.

| Au plus tard le | Récoltes évaluables | Au moins une prévision | Baisses réelles | Baisses signalées | Fausses alertes distinctes | Baisses sans aucune prévision |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1er juin | 1 742 | 279 | 413 | 4 | 14 | 332 |
| 1er juillet | 1 747 | 357 | 414 | 16 | 20 | 316 |
| 1er août | 1 767 | 581 | 417 | 31 | 48 | 276 |

Au total, 31 des 79 récoltes signalées ont subi la baisse visée, soit
39,2 % de précision. Le rappel atteint 7,4 %. Parmi les 386 baisses
manquées, 276 n’ont reçu aucune prévision et 110 ont reçu au moins une
prévision, toujours inférieure au seuil. Ces dates ne donnent pas le
nombre de jours disponibles pour agir avant la récolte.

## Comparer la qualité des probabilités

On compte ici chaque date séparément, soit 6 983 simulations de mai à
août. Une même récolte peut apparaître quatre fois. Le score de Brier
est la moyenne des carrés de l’écart entre la probabilité et la baisse
observée, codée 0 ou 1. Une valeur plus basse indique une erreur plus
faible. Les deux premières colonnes de scores comparent les mêmes cas
avec prévision. Pour les deux dernières, la fréquence d’apprentissage
remplace chaque abstention uniquement dans le calcul de l’erreur.

| Culture | Prévisions / cas | Couverture | Sélection sur prévisions | Fréquence sur prévisions | Avec repli sur tous | Fréquence sur tous |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Blé tendre | 259 / 1 487 | 17,4 % | 0,0987 | 0,1232 | 0,1938 | 0,1980 |
| Vigne | 154 / 1 147 | 13,4 % | 0,2915 | 0,2575 | 0,2558 | 0,2512 |
| Maïs grain | 66 / 1 443 | 4,6 % | 0,1962 | 0,1405 | 0,2019 | 0,1993 |
| Pomme de terre | 667 / 1 479 | 45,1 % | 0,2559 | 0,2335 | 0,1746 | 0,1645 |
| Carotte | 0 / 1 427 | 0 % | — | — | 0,0774 | 0,0774 |
| **Ensemble** | **1 146 / 6 983** | **16,4 %** | **0,2217** | **0,2064** | **0,1778** | **0,1753** |

Sur tous les cas, émettre systématiquement le premier candidat du
classement aurait donné 0,1948. La forêt de référence obtient 0,1905.
Le contrôle améliore donc le bilan global avec repli par rapport au
choix systématique du premier candidat. La fréquence seule conserve
l’avantage. Même sur le blé, où le choix avec repli devance la fréquence,
la forêt de référence utilisée à toutes les dates fait mieux avec 0,1609.

La règle rejette 3 905 simulations pour gain trop faible ou irrégulier,
puis 1 932 faute de confirmation. Le pilote Sentinel-2 compte à part
329 simulations du blé et de la vigne sur 23 sites. Son historique est
insuffisant dans tous les cas. Ce résultat ne permet pas de mesurer le
bénéfice prédictif de l’imagerie à la parcelle.

## Comment OrbitRisk choisit le modèle

1. **Séparer le territoire et les dates.** Pour chaque culture, région,
   échéance et campagne N, toute la région cible reste exclue de
   l’apprentissage, du classement et du contrôle. Les prévisions finales
   proviennent de [Signaux](SIGNALS.md). Les mesures s’arrêtent à la fin
   du mois M−2. Les récoltes utilisables s’arrêtent en N−2.
2. **Rejouer les campagnes antérieures.** Pour chaque année admissible
   depuis 2017, chaque modèle apprend sur les campagnes terminées au
   moins deux ans plus tôt. Il est évalué sur les autres départements,
   à la même échéance. Une validation peut réutiliser un département
   d’apprentissage sur une année ultérieure. Les dates de publication
   connues de la récolte et des cinq références sont contrôlées avant
   l’apprentissage et avant l’utilisation du résultat historique.
3. **Réserver la dernière campagne de validation.** Les campagnes plus
   anciennes classent la forêt aléatoire et la régression logistique
   avec cinq groupes de variables. La base associe météo et végétation
   MODIS. Les autres variantes ajoutent les anomalies MODIS, l’eau du
   sol, les extrêmes météo ou les trois ensemble. Le pilote compare
   séparément les deux algorithmes avec et sans indices Sentinel-2
   sur les mêmes cas, soit quatre candidats.
4. **Classer puis confirmer.** Chaque cas a le même poids. À égalité de
   Brier, on privilégie le modèle avec le moins de variables, puis
   la régression logistique. Il faut au moins deux années de classement et vingt cas,
   dont trois baisses et trois autres récoltes au minimum. Le premier
   doit battre la fréquence sur l’ensemble et au moins la moitié des
   années. Lui seul passe le contrôle sur la dernière campagne, avec au
   moins cinq cas et une erreur strictement inférieure à la fréquence.
   En cas d’échec, la règle s’abstient sans essayer le suivant.
5. **Évaluer les décisions.** La baisse de l’année N sert à mesurer le
   résultat après le choix du modèle. La carte permet de filtrer le bilan
   par campagne, par région ou en retirant une campagne. Ces filtres ne
   relancent aucun entraînement.

Les seuils sont des choix expérimentaux. Quatre campagnes déjà étudiées
dans le projet et des départements voisins ne constituent pas des essais
indépendants. Les probabilités sont brutes. Les publications sans date
connue sont admises et comptabilisées. Les mesures révisées et les
masques de cultures du RPG disponibles rétrospectivement empêchent de
garantir la disponibilité exacte des données à l’époque. Les indices
des parcelles pilotes servent toujours à prévoir une cible départementale.

## Consulter les données et reproduire le bilan

L’API locale authentifiée expose `GET /v2/selection/{crop}` et
`GET /v2/selection/{crop}/export` pour `wheat`, `wine`, `maize`,
`potato` et `carrot`. L’archive de chaque culture contient une notice,
les décisions, classements, prévisions, campagnes, scores, sources et
empreintes des calculs. Conserver les codes géographiques au format texte.

Depuis la racine du dépôt avec le projet installé, exporter les cinq ZIP
et les trois CSV consolidés. Ouvrir `reports/phase31/bilan.html` hors ligne.
La deuxième commande reconstitue les décisions à partir des erreurs
historiques archivées et vérifie les fichiers sans réentraînement.

```sh
python scripts/selection_benchmark.py --output reports/phase31
python -m orbitrisk.catalog.selection_build --replay
```

Pour reconstruire aussi les validations historiques, utiliser Python 3.11
et les versions de [Signaux](SIGNALS.md). Le calcul reste local. La
commande sans `--verify` ni `--replay` remplace l’archive à la fin.

```sh
python -m pip install -e ".[forecast]" "scikit-learn==1.8.0" "numpy==2.4.6" "scipy==1.17.1"
python -m orbitrisk.catalog.selection_build --workers 4 --verify
```

Les entrées, les licences et la reconstruction des prévisions finales
sont décrites dans [Signaux](SIGNALS.md), [Entraînement](TRAINING.md)
et [Récoltes](HARVESTS.md).
