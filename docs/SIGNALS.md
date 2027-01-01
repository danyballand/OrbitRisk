# Phase 30 — Quelles observations améliorent la prévision des rendements ?

Dans **Entraînement → Signaux**, ouvrir [le blé et l’eau du sol au 1er juin 2024](http://127.0.0.1:8000/map/?view=signaux&crop=wheat&zone=28&year=2024&month=6&variant=water).
La carte montre où les données ajoutées rapprochent le score du résultat
réel. La couleur décrit l’erreur d’une simulation passée. Utiliser
« Risque » pour lire le score brut et « Observation » pour retrouver
les baisses constatées. Une baisse correspond à une perte d’au moins
10 % du rendement par hectare par rapport aux cinq campagnes précédentes.

Pour examiner toute la France, choisir la culture, le mois de simulation,
l’algorithme et les signaux ajoutés. Le tableau compare les deux modèles
sur les mêmes observations. Le périmètre permet de sélectionner une
campagne ou une région, ou de retirer une année du bilan. La carte porte
sur l’année sélectionnée. Le graphique montre les quatre campagnes.

[Sélection](SELECTION.md) prolonge cette comparaison en choisissant le modèle
sur les campagnes antérieures et en mesurant le coût des abstentions.

## Bilan sur les cinq cultures

L’expérience couvre 95 départements et 1 767 cas distincts, chacun défini
par une culture, un département et une année. En comptant les dates
successives, cela représente 6 983 simulations départementales. Les
329 simulations sur 23 sites pilotes forment un bilan distinct.

| Échantillon au 1er juin | Cas | Fréquence historique | Forêt de référence | Forêt enrichie |
| --- | ---: | ---: | ---: | ---: |
| Blé tendre | 371 | 0,1990 | 0,1983 | 0,1950 |
| Vigne | 286 | 0,2508 | 0,3096 | 0,2988 |
| Maïs grain | 360 | 0,1995 | 0,2613 | 0,2705 |
| Pomme de terre de consommation | 369 | 0,1639 | 0,1879 | 0,1974 |
| Carotte | 356 | 0,0774 | 0,0837 | 0,0959 |
| Blé sur sites pilotes | 51 | 0,1926 | 0,1801 | 0,1789 |
| Vigne sur sites pilotes | 30 | 0,2301 | 0,3024 | 0,2995 |

Ce tableau donne les scores de Brier. Plus ils sont faibles, mieux c’est.
Dans les cinq premières lignes, la forêt enrichie utilise 18 observations
au lieu de 8. Sur les deux lignes du pilote, on passe de 18 à 20 en
ajoutant les indices Sentinel-2. Les données d’apprentissage diffèrent
entre les deux échantillons. Sur la vigne au 1er juin, les deux ajouts
réduisent l’erreur de leur référence respective. La fréquence historique
reste plus précise sur chaque échantillon.

Les quatre ajouts départementaux sont testés pour cinq cultures,
quatre dates et deux algorithmes, soit 160 comparaisons. Les gains sont
calculés avant arrondi.

| Ajout | Comparaisons | Meilleur que la base | Meilleur que la base et la fréquence | Parmi celles-ci, gain sur la base positif après retrait de chaque année à tour de rôle |
| --- | ---: | ---: | ---: | ---: |
| Anomalies MODIS | 40 | 14 | 4 | 3 |
| Eau du sol | 40 | 17 | 7 | 4 |
| Extrêmes météo | 40 | 19 | 3 | 2 |
| Tous les ajouts départementaux | 40 | 17 | 5 | 1 |
| **Total départemental** | **160** | **67** | **19** | **10** |
| Parcelles Sentinel-2, séparément | 16 | 12 | 4 | 3 |

Ces comptes décrivent des comparaisons qui partagent les mêmes campagnes.
Ils ne mesurent pas une probabilité de réussite sur une nouvelle saison.
La dernière colonne concerne le gain par rapport à la base après chaque
retrait. Le contrôle par rapport à la fréquence porte sur les quatre
années ensemble.

## Le blé au 1er juin

Sur les 371 cas départementaux comparables de 2022 à 2025, 101 présentent
une baisse. L’ajout de l’eau du sol à la forêt aléatoire réduit l’erreur
quadratique moyenne des probabilités de 4,6 %. Au seuil fixe de 50 %, il
réduit les fausses alertes de 32 à 24 et les détections de 13 à 8.
L’amélioration du score moyen ne suffit donc pas à valider une règle
d’alerte.

| Signaux | Brier de la forêt | Brier de la régression logistique |
| --- | ---: | ---: |
| Fréquence dans l’apprentissage | 0,1990 | 0,1990 |
| Météo et MODIS | 0,1983 | 0,2064 |
| Base et anomalies MODIS | 0,1969 | 0,2047 |
| Base et eau du sol | 0,1892 | 0,1973 |
| Base et extrêmes météo | 0,1965 | 0,2152 |
| Tous les signaux départementaux | 0,1950 | 0,2049 |

Pour la forêt, le gain de l’eau du sol est positif en 2022 et 2025,
négatif en 2023 et 2024. Il reste positif dans 8 régions sur 13 et dans
chacun des quatre bilans qui omettent une campagne. Sans 2024, il atteint
+0,0164 pour la forêt et −0,0033 pour la régression logistique. Ce contrôle
retire les observations du décompte, sans réentraîner les modèles.

En Eure-et-Loir, en avril 2024, le modèle de bilan hydrique estime le
stock départemental à 93,86 mm, soit 26,78 mm au-dessus de la référence
locale. Au point NASA, la saturation racinaire atteint 74,87 %, soit
+9,05 points. L’ajout de ces mesures fait passer le score brut de la
forêt de 46,4 % à 38,5 %. Le rendement observé diminue de 15,5 %.
L’erreur augmente donc sur ce cas malgré l’amélioration moyenne.

## Mesures et sources

La simulation du premier jour du mois M s’arrête à la fin de M−2. En
juin, avril est le dernier mois disponible pour le calcul. Les mesures
satellites peuvent chevaucher les fins de mois. Le délai d’un mois entier
est une marge de travail. Les éditions disponibles au jour historique
ne sont pas garanties.

| Groupe | Mesures ajoutées | Support |
| --- | --- | --- |
| Référence | Les six mesures de météo et les deux mesures de végétation de la [phase 23](TRAINING.md) | Département |
| Anomalies MODIS | Écart du NDVI et de sa variation mensuelle à leur moyenne pour le même mois des cinq années précédentes | Département |
| Eau du sol | Stock modélisé en mm, saturation racinaire en % et écarts aux moyennes locales sur cinq ans | Département et point NASA |
| Extrêmes météo | Jours de gel depuis mars, jours chauds, plus longue série de jours chauds et jours de fortes pluies depuis janvier | Point NASA |
| Parcelles pilotes | NDVI et NDMI du dernier mois mesuré sur la culture étudiée | Fenêtre Sentinel-2 de 2,56 km de côté |

### Végétation et parcelles

Les [images MODIS Aqua de NASA GIBS](https://gibs.earthdata.nasa.gov/layer-metadata/v1.0/MODIS_Aqua_L3_NDVI_Monthly.json)
fournissent des estimations départementales de NDVI. L’anomalie compare
des mois identiques, sans inclure la campagne en cours. Un mois historique
exige une couverture valide d’au moins 70 % et dix centres de pixels pour
la mesure et sa paire avec le mois précédent. Au moins trois des cinq
années doivent satisfaire ces critères. Les années effectivement utilisées
figurent dans `ndvi_years`. Il s’agit d’une référence courte, sensible aux
campagnes atypiques.

Le [test sur parcelles](http://127.0.0.1:8000/map/?view=signaux&crop=wheat&zone=28&year=2024&month=6&panel=pilot)
reprend les 15 sites de blé et 8 de vigne du [pilote saisonnier](SEASON.md).
Le dernier mois retenu doit comporter les deux indices sur les parcelles
de la culture. Une mesure manquante exclut le cas des deux variantes.
Les deux modèles sont réentraînés sur les mêmes sites admissibles. La
référence est ici le jeu complet des 18 variables départementales.
La cible reste le rendement départemental. Les sites ont été choisis
selon la présence de la culture sur l’ensemble de la période. Les masques
annuels du RPG sont connus rétrospectivement. Ce test ne permet pas de
prédire un rendement à la parcelle.

### Eau et météo quotidienne

Le stock du sol provient de la variable `soil` de
[TerraClimate v1.1](https://www.climatologylab.org/terraclimate.html),
[Abatzoglou et al., CC BY 4.0](https://doi.org/10.5281/zenodo.23961197).
Le bilan hydrique est modélisé. Chaque maille contribue au prorata de
la surface qu’elle couvre dans le département, calculée en EPSG:6933 sur
les contours Etalab 2025 à 1 km. Les 19 584 mois départementaux de
2009 à 2025 disposent d’au moins 99,45 % de couverture. Le seuil requis
est de 70 % pour le mois courant et chacun des cinq mois homologues.

L’[API journalière NASA POWER](https://power.larc.nasa.gov/docs/services/api/temporal/daily/)
fournit les séries MERRA-2 en jours UTC. Un point intérieur fixe est
utilisé par département. Les 96 points donnent 91 séries distinctes.
Les valeurs coïncident pour les départements 54 et 57, ainsi que pour
75, 92, 93, 94 et 95. Elles ne décrivent pas la variabilité au sein
d’un département. Les 9 792 mois de janvier à juin conservés pour
2009 à 2025 n’ont nécessité aucune imputation journalière.

- La moyenne mensuelle de [GWETROOT](https://gmao.gsfc.nasa.gov/gmao-products/merra-2/faq_merra-2/)
  mesure la saturation relative de la couche de 0 à 100 cm. Son écart
  à la moyenne des cinq années précédentes est exprimé en points.
- Le gel est compté à partir du 1er mars lorsque la température minimale
  à 2 m descend sous 0 °C. Un jour chaud atteint au moins 30 °C à 2 m.
  La plus longue séquence peut traverser deux mois. Elle repart à zéro
  en janvier. Elle ne constitue pas un indicateur officiel de canicule.
- Une forte pluie correspond ici à au moins 20 mm en un jour. Ces
  seuils exploratoires sont communs aux cinq cultures.

## Expérience et interprétation

Pour chaque culture, campagne de 2022 à 2025 et date du 1er mai au
1er août, les 13 régions sont écartées tour à tour. Le modèle ne voit
aucune récolte de la région évaluée. Les anomalies utilisent seulement
l’historique environnemental local. Le dernier millésime de récolte
admissible est N−2. Les dates de publication connues des six rendements
nécessaires à chaque étiquette sont contrôlées. Les dates inconnues
restent admises et comptées. Il faut deux campagnes, dix cas et les
deux classes dans l’apprentissage.

Dans un même panel et pour une même date, toutes les colonnes du tableau
utilisent les mêmes lignes d’apprentissage et d’évaluation. La disponibilité
d’une observation en août ne conditionne jamais la sélection en juin.
Les effectifs peuvent donc différer entre mois et avec [Fiabilité](RELIABILITY.md),
qui utilise un bilan commun aux quatre échéances. Les calendriers agricoles
varient et une simulation d’août peut suivre la récolte.

La régression logistique standardise les variables sur l’apprentissage
uniquement et utilise C = 0,1. La forêt aléatoire comporte 96 arbres,
une profondeur maximale de 7, un minimum de 6 observations par feuille,
75 % des variables candidates et la graine 24. Ces deux algorithmes
reprennent les réglages de [Modèles](FORECAST.md). Les scores sont bruts,
sans pondération des classes ni recalibrage. Une prévision constante
égale à la fréquence des baisses dans l’échantillon d’apprentissage de
chaque test fournit un repère supplémentaire.

Le score de Brier est la moyenne des carrés de l’écart entre le score
et l’événement observé, codé 0 ou 1. Le gain soustrait au Brier de
référence celui de la variante enrichie du même algorithme. Un gain
positif indique une erreur plus faible. Les détections et les fausses
alertes utilisent un seuil fixe de 50 % sur les valeurs non arrondies.
Ces comparaisons exploratoires portent sur quatre campagnes corrélées
spatialement, déjà étudiées dans le projet. Un gain observé ne suffit
pas à établir une relation causale ou une capacité prédictive future.

## Télécharger et reproduire

L’API locale authentifiée expose `GET /v2/signals/{crop}` et
`GET /v2/signals/{crop}/export` pour `wheat`, `wine`, `maize`,
`potato` et `carrot`. Les fichiers sont consultables sans réseau
ni réentraînement. Les archives conservent les codes géographiques
sous forme de texte.

- `manifest.json` décrit les méthodes, les versions et les unités.
- `predictions.csv` aligne les variables, les prévisions et les événements
  observés. Les colonnes `x_` contiennent les mesures et les colonnes
  `p_` les scores bruts. Une cellule vide peut signaler une méthode
  étrangère au panel.
- `scores.csv` compare les variantes par mois, par région et par campagne.
  Les champs `years_better`, `regions_better` et `min_without_year`
  décrivent la stabilité de l’écart à la référence.
- `folds.json` fournit les exclusions, les contrôles de publication,
  les effectifs et les empreintes des modèles. `sources.json` conserve
  la provenance des relevés et la référence du pilote saisonnier.

Depuis la racine du dépôt, après installation du projet, exporter les cinq
archives et ouvrir le fichier autonome `reports/phase30/bilan.html`.
Les filtres fonctionnent hors ligne. Le tableau complet des cinq cultures
est enregistré dans `reports/phase30/scores.csv`.

```sh
python scripts/signals_benchmark.py --output reports/phase30
```

Pour vérifier les simulations sans remplacer les fichiers embarqués,
utiliser Python 3.11 et les versions du pilote. Le nombre de processus
peut être réduit jusqu’à 1.

```sh
python -m pip install -e ".[forecast]" "scikit-learn==1.8.0" "numpy==2.4.6" "scipy==1.17.1"
python -m orbitrisk.catalog.signals_build --workers 4 --verify
```

La commande sans `--verify` remplace le jeu de simulations local une fois
le calcul terminé. Pour actualiser les observations en amont, les modules
`orbitrisk.catalog.daily_signals` et `orbitrisk.catalog.soil_water`
reconstruisent leurs instantanés à partir des caches ou des services
distants. L’option `--verify` de `daily_signals` compare les observations
agrégées et les métadonnées à l’édition embarquée. Les fournisseurs peuvent
réviser les données. Conserver les instantanés et les caches pour comparer
les éditions.

Les archives incluent des produits Copernicus Sentinel modifiés de 2018 à
2025, le RPG IGN / ASP sous Licence Ouverte 2.0, les contours Etalab sous
ODbL et les sources de [récoltes](HARVESTS.md). La météo et la végétation
d’origine sont décrites dans [Entraînement](TRAINING.md).
