# Deux périodes de rang bas dans un épisode V2

## Comparaison fixée avant le calcul

Test rétrospectif de la dernière règle de l’étape 3 de #27. Les résultats
de la [première analyse](DROUGHT_REPLAY.md) sont connus. On réutilise
uniquement les 30 couples parcelle–été de [cases.csv](drought/cases.csv)
et leurs [périodes](drought/periods.csv) au commit `3e84274`. Chaque
couple conserve sa référence principale. La variante de 2023 sans 2022
ne fait pas partie de cette comparaison.

On conserve les déclenchements V2, le traitement des images, les rangs
non arrondis et la classification pluviométrique du [protocole](DROUGHT_PROTOCOL.md).
Seule la durée du critère relatif change. Au lieu d’un rang ≤ 0,25,
il faut deux rangs ≤ 0,25 sur deux créneaux P10D adjacents du même épisode.
On regarde la grille du moteur, indépendamment de l’écart entre les dates
de prise de vue. Une lacune, un rejet, une EMA ou un rang manquant,
un rang supérieur au seuil ou la fin de l’épisode interrompt la suite.
Une image de qualité faible retenue par V2 reste utilisable.

Compter chaque couple une seule fois. Sans épisode, aucune des deux règles
combinées ne signale le cas. Un déclenchement indéterminé reste indéterminé.
Si un épisode ne permet pas de comparer deux rangs adjacents, conserver
l’incertitude quand les données manquantes pourraient changer le résultat.
Comparer les deux règles à dénominateur commun, séparément pour les étés
non secs et secs, et nommer les cas qui changent. Garder les cas sans météo
dans le bilan satellite uniquement. Ne modifier ni le moteur ni ses seuils.

## Résultat sur les mêmes parcelles

Exiger deux rangs bas consécutifs écarte **un cas non sec et deux cas secs**
selon le témoin de pluie. Les 23 déclenchements absolus restent identiques.
Les deux dernières colonnes comptent les déclenchements accompagnés du
critère de rang, sur le même nombre de cas évaluables dans chaque ligne.

| Pluie en juillet–août | Cas | Évaluables | Déclenchement V2 | Un rang bas | Deux consécutifs |
|---|---:|---:|---:|---:|---:|
| Non sec | 15 | 13 | 10/13 | 4/13 (30,8 %) | 3/13 (23,1 %) |
| Sec | 12 | 12 | 12/12 | 9/12 (75,0 %) | 7/12 (58,3 %) |
| Station indisponible | 3 | 2 | 1/2 | 1/2 | 1/2 |
| **Ensemble** | **30** | **27** | **23/27** | **14/27** | **11/27** |

Trois cas changent. Au **Pic Saint-Loup 01 en 2022** (non sec), les deux
rangs bas, 0,111 et 0,100, sont séparés par un rang de 0,400. Au
**Minervois 01 en 2021 et en 2022** (secs), seul le dernier créneau
atteint 0,250. Les rangs précédents sont respectivement 0,273 et 0,400.
Les valeurs affichées ici sont arrondies après le calcul.

La comparaison avec la pluie porte sur **25 cas**. En 2023, deux cas non secs
et un cas sans station manquent de données satellite. Le petit nombre de
parcelles, les étés répétés et les stations partagées limitent l’interprétation.
Le cumul en station ne mesure pas directement le stress hydrique de la vigne.
On ne peut donc pas conclure à une réduction des faux positifs ni recommander
de remplacer la règle V2 sur cette base.

## Vérification hors ligne

Le [tableau des 30 cas](drought/persistence.csv) conserve la pluie catégorisée
(`dry`), le déclenchement absolu (`trigger`) et les deux combinaisons
(`one_period`, `two_periods`). Une case vide dans ces colonnes indique un
résultat indéterminé. Les deux dernières colonnes donnent les créneaux de la
première paire admissible, si elle existe. Les dates, les rangs et la qualité
des images restent dans [periods.csv](drought/periods.csv).

```sh
python scripts/check_drought_persistence.py | diff -u docs/drought/persistence.csv -
python -m pytest -q tests/unit/test_drought_persistence.py tests/unit/test_drought_replay.py
```
