# Phase 33 — Voir uniquement les parcelles d’une culture aide-t-il à prévoir les baisses de rendement ?

**Au 1er juillet, pour le maïs grain, le modèle centré sur les parcelles
repère 7 baisses sur 13, contre 5 pour la zone entière, avec 3 fausses
alertes dans les deux cas.** Les 7 détections concernent toutes 2022.
En 2025, les deux modèles manquent les 5 baisses observées. Ce pilote
ne justifie donc pas encore de déclencher des alertes opérationnelles.

La [phase 34](DATED.md) vérifie les dates des versions, passe à trois
zones par département et rejoue le 1er juillet. Elle mesure aussi la
part des anciennes parcelles qui portent encore la même culture deux ans après.

Dans **Entraînement → Cultures**, ouvrir [le blé à Villars en mai 2025](http://127.0.0.1:8000/map/?view=cultures&crop=wheat&zone=28&year=2025&month=5).
Changer de quinzaine pour comparer deux images ou choisir NDMI pour examiner
l’indice d’humidité. Le menu du bilan permet d’isoler une région, une
campagne ou toutes les campagnes sauf celle sélectionnée.

Le 9 mai, l’indice de végétation NDVI vaut **0,663** sur le carré de
2,56 km de côté et **0,886** sur les seules parcelles de blé tendre.
Le masque couvre 4 361 cellules, soit 174,44 ha après retrait des bords
de 16 parcelles. Parmi elles, 4 091 cellules sont exploitables.
Les 9 et 16 mai ont le même poids dans la moyenne mensuelle, qui vaut
0,663 sur la zone et 0,871 sur le blé. Au 1er juillet, l’écart entre les
estimations de risque est bien plus modeste, 5,3 % contre 5,5 %.
En Eure-et-Loir, le rendement observé dépasse de 1,3 % la moyenne des cinq
campagnes précédentes.

## Comparer les modèles à date et récolte identiques

On cherche à repérer une baisse du rendement départemental par hectare
d’au moins 10 % par rapport à la moyenne des cinq récoltes précédentes.
Les quatre modèles partagent les mêmes cas d’apprentissage et d’évaluation.
Le score de Brier est la moyenne des carrés des écarts entre la probabilité
et le résultat observé (0 ou 1). Plus il est bas, plus les prévisions sont
précises. La fréquence des baisses dans l’échantillon d’apprentissage
sert de référence supplémentaire.

### Prévisions simulées au 1er juillet, de 2022 à 2025

Les trois dernières colonnes ajoutent chacune des mesures satellitaires
à la météo. Les indices Sentinel-2 proviennent uniquement des images de mai.

| Culture | Récoltes | Baisses | Fréquence | Météo | + MODIS | + Zone entière | + Parcelles |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Blé tendre | 79 | 15 | 0,1575 | 0,1523 | 0,1443 | 0,1488 | 0,1476 |
| Vigne | 37 | 11 | 0,2078 | 0,2331 | 0,2355 | 0,2383 | 0,2369 |
| Maïs grain | 69 | 13 | 0,1603 | 0,1387 | 0,1630 | 0,1417 | 0,1386 |
| Pomme de terre | 15 | 1 | 0,0619 | 0,0570 | 0,0574 | 0,0570 | 0,0594 |
| Carotte | 9 | 1 | 0,1184 | 0,0867 | 0,1258 | 0,0845 | 0,0727 |

Pour le blé, le modèle météo avec MODIS fait mieux que les deux modèles
Sentinel-2 à cette date. Pour la vigne, la fréquence historique donne la
plus faible erreur. Pour le maïs, la météo seule est presque à égalité
avec les parcelles. Une seule baisse observée par culture en juillet rend
les conclusions particulièrement fragiles pour les deux légumes.

### Effet du découpage à chaque échéance

Le gain vaut le Brier de la zone entière moins celui des parcelles.
Une valeur positive favorise les parcelles. Le calcul précède l’arrondi.
Les effectifs entre parenthèses varient avec les nuages, les cultures
présentes et l’historique disponible.

| Culture | 1er mai | 1er juin | 1er juillet | 1er août |
| --- | ---: | ---: | ---: | ---: |
| Blé tendre | −0,0045 (81) | −0,0067 (77) | +0,0012 (79) | +0,0145 (88) |
| Vigne | −0,0133 (36) | −0,0026 (33) | +0,0015 (37) | −0,0005 (36) |
| Maïs grain | +0,0121 (70) | −0,0058 (69) | +0,0031 (69) | +0,0064 (74) |
| Pomme de terre | +0,0009 (15) | +0,0004 (17) | −0,0024 (15) | −0,0061 (17) |
| Carotte | +0,0723 (7) | +0,0263 (8) | +0,0118 (9) | −0,0024 (9) |

Le découpage réduit l’erreur dans 11 comparaisons sur 20. Les 846 cas
datés portent sur **243 récoltes distinctes** (culture, département,
campagne), dont 54 baisses. Une récolte peut intervenir à quatre dates.
Les résultats des 20 comparaisons ne sont donc pas indépendants.

Pour mesurer la dépendance à une année, on recalcule les scores sur trois
campagnes sur quatre, sans réentraîner. En juillet, le gain pour le maïs
passe de +0,0031 à −0,0022 si on retire 2025. En août, celui du blé reste
positif quel que soit le retrait (+0,0084 à +0,0185), mais au seuil fixé
à 50 %, les deux modèles Sentinel-2 manquent les 20 baisses. Améliorer des
probabilités et déclencher des alertes utiles sont deux objectifs distincts.

## Des images aux prévisions

Le pilote étend de 23 à 30 sites la collecte de [Saison](SEASON.md)
pour les mois de mars à juin 2018–2025. Les 1 920 créneaux donnent
**1 898 fenêtres d’image** issues de 1 443 scènes Sentinel-2 distinctes.
Une scène peut couvrir plusieurs sites. Il reste 22 créneaux sans image
et 1 397 fenêtres permettent une comparaison pour au moins une culture.

| Culture | Codes RPG | Sites suivis | Sites avec au moins une paire | Dates appariées | Récoltes évaluées au moins une fois |
| --- | --- | ---: | ---: | ---: | ---: |
| Blé tendre | BTH, BTP | 28 | 28 | 1 097 | 95 |
| Vigne | VRC | 10 | 10 | 464 | 38 |
| Maïs | MIS | 23 | 23 | 851 | 82 |
| Pomme de terre | PTC | 15 | 11 | 421 | 18 |
| Carotte | CAR | 8 | 8 | 166 | 10 |

Un même site peut porter plusieurs cultures. Le tableau conserve les sites
où la culture apparaît au moins une fois dans les masques de 10 m sur les
huit campagnes. Les années où la culture est absente restent consultables.

1. On choisit une scène [Sentinel-2 L2A sur Earth Search](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a)
   couvrant entièrement le site entre le 1er et le 15, puis du 16 à la
   fin du mois. La tuile la moins nuageuse l’emporte. En cas d’égalité,
   on privilégie la date la plus proche du 8 ou du 23, puis l’identifiant.
2. On aligne les [parcelles de la campagne](PARCEL_SCENES.md) issues du
   [RPG IGN / ASP](https://www.data.gouv.fr/datasets/rpg) sur la même grille
   UTM que l’image. Après retrait d’une bordure de 10 m, les quatre centres
   de 10 m de chaque cellule de 20 m doivent appartenir à la culture.
3. Chaque cellule exploitable requiert quatre échantillons valides
   (classes SCL 4, 5 ou 6 et réflectances utilisables). On moyenne les
   réflectances rouge B04 et proche infrarouge B08 avant les rapports.
   B11 est à 20 m. Le NDVI vaut `(B08 − B04) / (B08 + B04)` et le NDMI
   `(B08 − B11) / (B08 + B11)`. Ces indices décrivent la végétation et
   l’humidité du couvert sans mesurer directement le rendement ou l’eau du sol.
4. Chaque surface doit avoir au moins 25 cellules claires et 60 % de couverture
   **le même jour**. On conserve les dates écartées et les causes d’exclusion.
   Une ou deux dates admissibles donnent une moyenne mensuelle à poids égaux.
   Aucune paire signifie que les quatre modèles s’abstiennent.
5. Les [variables météo](TRAINING.md) incluent température, précipitations,
   déficit hydrique, rayonnement, température et pluie du dernier mois.
   Le modèle MODIS ajoute le NDVI départemental et sa variation mensuelle.
   Les deux modèles Sentinel-2 ajoutent chacun le NDVI et le NDMI du dernier
   mois observé, sur la zone entière ou sur la culture. Une échéance au
   1er juillet utilise les observations jusqu’au 31 mai.
6. Chaque culture et chaque échéance ont leurs propres régressions logistiques
   (C = 0,1). On ajuste la standardisation sur les données d’apprentissage.
   Pour une prévision en année N, on retire toute la région testée et on
   limite les [récoltes](HARVESTS.md) d’apprentissage à N−2. Il faut au
   moins dix cas, deux campagnes et les deux classes. Les dates de publication
   connues trop tardives excluent le cas et sa référence. Les dates inconnues
   sont acceptées et comptées dans `folds.json`.

**Limites.** La culture déclarée de l’année est connue rétrospectivement.
Le [RPG 2025 a été publié en 2026](https://cartes.gouv.fr/aide/fr/partenaires/ign/generalites-ign/actualites/2026-10-rpg2025/).
Les données peuvent aussi avoir été révisées. Le choix des sites sur huit
ans et la disponibilité d’images claires conditionnent l’échantillon.
Une seule fenêtre par département ne représente pas nécessairement ses
surfaces cultivées. Les codes MIS et PTC ne garantissent pas la destination
maïs grain ou pomme de terre de consommation. Le résultat porte sur le
département, sans estimation du rendement de chaque parcelle.

## Reproduire et examiner les résultats

Avec l’environnement Python du projet, le premier appel lit l’archive
embarquée et fonctionne hors ligne.

```sh
python scripts/fields_benchmark.py --output reports/phase33
```

Ouvrir `bilan.html` dans un navigateur. Pour chaque culture, campagne et
mois, l’illustration retient la date appariée comptant le plus de cellules
claires de la culture, indépendamment des rendements. Le site peut changer.
Les tableaux consolidés `observations.csv`, `months.csv`, `predictions.csv`
et `scores.csv` incluent aussi les exclusions et les bilans par périmètre.

Chaque ZIP par culture contient les quatre tables, les sources et empreintes,
le manifeste, les coefficients, les bilans d’apprentissage et un GeoTIFF par
site et campagne. Les bandes 1 à 16 alternent NDVI et NDMI par quinzaine dès
mars. Appliquer `valeur brute × 0,01 − 1` et exclure le code 255. La bande 17
est le masque binaire de la culture. Les statistiques utilisent les indices
avant arrondi des cartes. Les images contiennent des données Copernicus
Sentinel modifiées (2018–2025) et le RPG IGN / ASP sous Licence Ouverte.

L’API locale expose `GET /v2/fields/{crop}`, son suffixe `/export` et
`/image/{code}/{year}/{month}/{half}/{index}/{scope}.png`. Par exemple,
`/v2/fields/wheat/image/28/2025/5/1/ndvi/crop.png` présente la première
quinzaine de mai. Remplacer `crop` par `zone` en fin de chemin pour
afficher toute la fenêtre.

Pour contrôler les mesures à partir des bandes brutes, installer l’option
`forecast`. L’édition a été calculée avec Python 3.11, scikit-learn 1.8.0,
NumPy 2.4.6 et SciPy 1.17.1. La collecte réseau complète le cache indiqué par
`ORBITRISK_SERIES_CACHE` (par défaut `data/cache/parcel-series`).

```sh
python -m orbitrisk.catalog.season_collect --fields --workers 4
python -m orbitrisk.catalog.fields_build --verify
```

La vérification reconstruit les fichiers et compare leur contenu à
`src/orbitrisk/catalog/fields.zip`. Pour produire une nouvelle édition,
exécuter la dernière commande sans `--verify`.
