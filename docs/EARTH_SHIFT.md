# Phases 58 et 59 — Où le climat évolue-t-il durablement pour une culture ?

Dans **Observatoire → Territoires**, choisir un profil et comparer les
décennies. La couche **Changements persistants** repère les endroits où
l’évolution se maintient sur deux décennies avec trois pondérations
différentes. Une hausse de compatibilité peut partir d’un score très bas.
Regarder aussi le score atteint et les contraintes locales.

## Deux exemples français

[Ouvrir la maille qui contient Bordeaux](http://127.0.0.1:8000/map/?view=observatoire&tab=territoires&profile=pinot&cell=4049&layer=persistent).
Pour le pinot noir, le score chute de **28,28 points**. Même le moins
défavorable des six écarts reste à −11,59 points. Passer au profil
[Vigne · plage large](http://127.0.0.1:8000/map/?view=observatoire&tab=territoires&profile=wine&cell=4049&layer=persistent)
ramène la baisse à 2,20 points.

[Ouvrir la maille qui contient Dinard](http://127.0.0.1:8000/map/?view=observatoire&tab=territoires&profile=carrot&cell=3688&layer=persistent).
Pour la carotte, les six écarts sont compris entre +11,76 et +28,74 points.
Pour la [pomme de terre](http://127.0.0.1:8000/map/?view=observatoire&tab=territoires&profile=potato&cell=3688&layer=persistent),
l’écart final de +15,88 points masque une comparaison à −1,28 point.
La règle de persistance distingue ces deux situations.

Les scores ci-dessous vont de 0 à 100 et donnent 70 % du poids à la
température. Les écarts comparent la dernière décennie à la première avant
arrondi. Chaque maille de 2° de côté couvre un territoire plus large que
la ville qui sert de repère.

| Centre de maille | Profil | 1982–1991 | 2006–2015 | 2016–2025 | Écart | Persistance |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| 45° N, 1° O | Pinot noir | 77,05 | 62,82 | 48,77 | −28,28 | Recul |
| 45° N, 1° O | Vigne, plage large | 93,68 | 92,18 | 91,48 | −2,20 | Autre |
| 49° N, 3° O | Carotte | 72,72 | 89,18 | 95,07 | +22,35 | Progrès |
| 49° N, 3° O | Pomme de terre | 63,77 | 72,41 | 79,65 | +15,88 | Autre |

## Phase 58 — Mesurer l’évolution

La [grille de la phase 57](EARTH_GRID.md) agrège les températures de saison
et les pluies de l’année civile à partir de CRU TS v4.10. Les conditions
moyennes d’une maille peuvent masquer des écarts locaux, notamment sur le
littoral et en montagne. L’[étude des 28 points](CLIMATE_SHIFT.md) utilise
une autre source et une autre échelle spatiale. Les valeurs sont donc
susceptibles de différer au même endroit.

Pour une année et un profil, on mesure la distance à la plage de
température visée (dT, en °C) et à celle des précipitations (dP, en mm).
La distance vaut zéro à l’intérieur de la plage. Les calendriers et
les seuils sont partagés avec les [profils de la phase 56](CLIMATE_SHIFT.md).

```text
score = w × max(0, 1 − dT / 4) + (100 − w) × max(0, 1 − dP / 400)
```

Le calcul applique ce barème chaque saison aux conditions moyennes de la
maille, puis moyenne dix scores annuels. Appliquer le barème à une
température moyenne décennale masquerait les années qui sortent de la
plage visée. Les 44 saisons de 1982 à 2025 donnent 35 fenêtres. Deux
fenêtres successives ont neuf saisons en commun. Le premier intervalle
sans année commune avec la référence couvre 1992–2001.

La pente affichée, en points par décennie, vient d’une droite ajustée aux
44 scores annuels par moindres carrés. Elle décrit la série observée.
La règle de persistance ci-dessous reste indépendante de cette pente.

## Phase 59 — Regrouper les changements persistants

Pour chaque poids de température (50, 70 et 90 %), on compare séparément
2006–2015 et 2016–2025 à 1982–1991, en gardant le même poids des deux
côtés de la comparaison. Les intervalles ne se chevauchent pas.

- **Progrès** si le plus petit des six écarts atteint au moins +5 points.
- **Recul** si le plus grand des six écarts est au plus égal à −5 points.
- **Autre** si au moins un écart est compris strictement entre −5 et +5
  points ou si les écarts changent de signe.
- **Exclue** si la surface retenue est nulle ou si une des mesures requises
  manque au cours de l’historique. Une valeur manquante ne vaut jamais zéro.

Le seuil de cinq points est un choix exploratoire. Les six comparaisons
partagent les mêmes mesures et la même référence. Elles ne constituent pas
six observations indépendantes. La règle ne garantit ni une hausse chaque
année, ni sa poursuite à l’avenir. Une conclusion sur les récoltes demanderait
aussi des mesures agronomiques, des informations sur les pratiques et des
rendements observés.

Deux mailles de même sens appartiennent à la même zone si elles partagent
un côté ou sont reliées par une suite de telles mailles. Les diagonales
restent séparées. La grille se rejoint à 180° de longitude. Une maille isolée
forme une zone. Cette continuité concerne les cases de la grille. Les
fractions utilisables de deux cases voisines peuvent être séparées par de
l’eau ou par des lacunes de couverture.

Les zones sont classées par surface retenue. Le centre choisi pour
la navigation est le centre de maille le plus proche du barycentre des
centres sur la sphère, pondéré par leurs surfaces. Un nom de pays aide à
se repérer. Une zone peut traverser plusieurs frontières. La moyenne de ses
scores utilise les mêmes surfaces à toutes les dates.

## Couverture et bilan

**2 598 des 5 219 mailles terrestres** ont une surface utilisable.
Les fractions conservées représentent 64,39 millions de km² sur 146,38
millions dans le masque terrestre de cette édition, soit environ 44 %.
Le décompte des 2 621 mailles exclues concerne les cases entièrement
écartées. Les surfaces écartées comprennent aussi les portions manquantes
des cases retenues. Le filtrage privilégie les secteurs suivis par les
stations sur toute la période. Les pourcentages ci-dessous portent seulement
sur la surface retenue.

| Profil | Mailles en progrès | Part de surface | Zones en progrès | Mailles en recul | Part de surface | Zones en recul |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Pinot noir | 282 | 11,32 % | 29 | 226 | 10,08 % | 29 |
| Vigne, plage large | 281 | 10,80 % | 28 | 162 | 7,56 % | 44 |
| Pomme de terre | 274 | 11,40 % | 39 | 182 | 8,41 % | 41 |
| Carotte | 274 | 11,59 % | 34 | 212 | 10,30 % | 41 |

Ces surfaces décrivent un signal climatique sur la grille. Elles peuvent
inclure des villes, des forêts et des terrains impropres à la culture.
Les quatre profils couvrent les mêmes terres et leurs surfaces ne
s’additionnent pas.

## Vérification locale

Depuis la racine du dépôt, exécuter
`python -m pytest -q tests/unit/test_earth_shift.py`.
Les tests comparent les calculs au barème ponctuel, contrôlent les valeurs
manquantes, les surfaces partielles et le passage de l’antiméridien. Ils
rejouent les quatre exemples et vérifient que chaque maille classée en
progrès ou en recul appartient à exactement une zone de même sens.
