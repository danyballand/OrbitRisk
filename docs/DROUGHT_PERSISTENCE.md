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
