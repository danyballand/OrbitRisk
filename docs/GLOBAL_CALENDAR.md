# Phase 78 · Quand commence la campagne agricole ?

Le blé de la maille centrée sur **48,25° N et 1,25° E**, en France, a
un calendrier typique d’octobre à août. La maille de maïs centrée sur
**25,25° S et 51,25° O**, au Brésil, va de novembre à avril. Dans les deux
cas, pour étudier une récolte de 2020, il faut donc prendre en compte
des mois de 2019. La maille de riz à **15,25° N et 101,25° E**, en
Thaïlande, va de juillet à décembre de la même année.

Ces repères fixes servent à caler les séries météo. Ils ne permettent
pas de dater le semis d’une parcelle ou d’affirmer que la même culture
était présente chaque année.

## Sources et échelle

Les six [fichiers NetCDF SAGE à 5 minutes d’arc](https://sage.nelson.wisc.edu/data-and-models/datasets/crop-calendar-dataset/netcdf-5-min/)
proviennent de la série *Unfilled* de
[Sacks, Deryng, Foley et Ramankutty (2010)](https://doi.org/10.1111/j.1466-8238.2010.00551.x).
Les dates proviennent d’observations régionales. Leur précision d’origine
varie du pays entier à des subdivisions de province. La grille de 5′
reproduit une même observation sur les cellules de sa région.

La [documentation du jeu](https://sage-public-files.s3.amazonaws.com/crop-calendar-dataset/crop-readme.txt)
décrit la surface récoltée de [Monfreda, Ramankutty et Foley (2008)](https://doi.org/10.1029/2007GB002947),
représentative des années autour de 2000. Une terre récoltée deux fois
peut contribuer deux fois à cette surface. Les hectares expriment un poids
agricole historique. Les comparer à des hectares plantés aujourd’hui ou
à des surfaces cadastrales serait trompeur.

## Construction de la grille de 0,5°

1. Vérifier l’empreinte des fichiers, les axes, les dimensions, les unités
   et la durée du cycle. Garder les cellules de 5′ réunissant une observation
   de calendrier et une surface récoltée positive. Convertir les km² en hectares.
   Aucun voisin ne fournit de date de remplacement.
2. Transformer les jours moyens de semis et de récolte en mois sur une
   année de 365 jours. Chaque jour fractionnaire est rattaché à l’entier
   supérieur. Un cycle dont les deux dates tombent dans le même mois est
   indéterminé à cette résolution.
3. Utiliser le cycle principal pour le maïs et le riz. Les fichiers de
   deuxième saison ne participent pas au calcul. Pour le blé, les grilles
   d’hiver et de printemps portent la même surface. Quand les deux dates
   existent, retenir le calendrier de l’unité politique la plus locale.
   À niveau égal, conserver les cycles concordants et écarter les désaccords.
   Ce choix évite de doubler le poids du blé sans connaître la répartition
   réelle des deux types.
4. Regrouper les cellules par blocs de 6 × 6, du nord au sud et de l’ouest
   à l’est. Additionner les hectares par **couple de mois**. Un couple doit
   dépasser 50 % des hectares admissibles du bloc. Ce seuil est une règle
   de l’étude. Il évite de combiner les semis d’une région avec la récolte
   d’une autre.
5. Conserver seulement le poids du calendrier retenu, sans facteur de
   latitude supplémentaire puisque la surface est déjà mesurée. Les mois
   et le poids valent zéro en l’absence de cycle retenu. Ce zéro indique
   un manque de données utilisables.

## Couverture avant les filtres climatiques et nationaux

| Culture | Mailles | Surface source (Mha) | Avec calendrier admissible (Mha) | Retenue (Mha) | Part de la surface source |
| --- | ---: | ---: | ---: | ---: | ---: |
| Blé | 18 718 | 209,22 | 144,08 | 142,55 | 68,13 % |
| Maïs | 21 287 | 136,10 | 119,71 | 118,34 | 86,95 % |
| Riz | 16 233 | 152,61 | 123,59 | 120,99 | 79,28 % |
| Soja | 8 821 | 74,63 | 68,96 | 68,09 | 91,24 % |
| Pomme de terre | 7 025 | 19,32 | 2,49 | 2,48 | 12,81 % |

Les calendriers de pomme de terre ne couvrent qu’une faible part des
surfaces mondiales. Les résultats pour cette culture sont particulièrement
sensibles au choix des pays observables. Les surfaces sont fixes sur la
période. Le produit publié en 2010 et les données de surface autour de 2000
introduisent une information rétrospective pour les premières campagnes.

## Reproduire le calcul

La reconstruction télécharge environ 40 Mo de fichiers compressés et
décompresse un fichier temporaire à la fois, soit environ 467 Mo. Le cache
vérifié permet de relancer ce calcul hors ligne. Les tests unitaires sont
indépendants du cache.

```sh
python -m pytest -q tests/unit/test_global_calendar.py
python - <<'PY'
from pathlib import Path
from orbitrisk.catalog import global_calendar

cache = Path("data/cache/global-calendar")
maps, meta = global_calendar.collect(cache)
areas = global_calendar.weights(cache)
plant, harvest = maps["wheat"]
print(plant[83, 362], harvest[83, 362], areas["wheat"][83, 362])
print(meta["stats"])
PY
```

Le premier exemple donne les mois 10 et 8 et un poids de 43 055,37 ha.
Les mois sont stockés en entiers non signés. Les convertir en entiers
signés avant de calculer les écarts entre années civiles.
