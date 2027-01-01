# Phase 44 — Quatre risques météo et une prévision de rendement viticole

[Explorer la Gironde en 2021](http://127.0.0.1:8000/map/?view=multirisque&crop=wine&zone=33&year=2021&month=8)
dans **Entraînement → Multirisque**. Cliquer sur un aléa pour le cartographier,
déplacer le curseur du calendrier pour lire les relevés et choisir une case
dans le tableau pour changer de campagne et de date de prévision.

OrbitRisk estime la probabilité d’une baisse du **rendement viticole
départemental par hectare d’au moins 10 %** par rapport à la moyenne des
cinq récoltes précédentes. Les simulations vont de 2021 à 2025. Les quatre
prévisions d’une campagne visent le même événement. Il n’y a pas de
prévision pour une campagne future dans ce rapport.

La [phase 45](WINE_FUSION.md) reprend les quatre risques pour mesurer l’apport
des images Sentinel‑2, des anomalies de végétation et des estimations d’eau du sol.

## Ce que montrent les tests

[Comparer les mêmes récoltes aux quatre dates](http://127.0.0.1:8000/map/?view=multirisque&crop=wine&zone=33&year=2021&month=7&scope=common).
Les 209 récoltes vérifiables communes aux quatre dates comprennent
108 baisses d’au moins 10 %. Elles couvrent 71 départements et 93 couples
station et année. Le tableau indique le score de Brier, la moyenne de
l’erreur au carré entre probabilité et résultat binaire. Plus il est bas,
plus les probabilités sont proches des résultats observés.

| Prévision au | Fréquence historique | Météo de référence | Gel seul | Quatre risques | Quatre risques sans chaleur |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1er mai | 0,3225 | 0,3240 | 0,3236 | 0,3274 | 0,3274 |
| 1er juin | 0,3101 | 0,3209 | 0,2964 | 0,3043 | 0,3043 |
| 1er juillet | 0,3099 | 0,3052 | 0,2951 | 0,2921 | 0,2861 |
| 1er août | 0,3116 | 0,3031 | 0,2996 | 0,3034 | 0,2926 |

- En juin, le multirisque améliore le score de la météo de référence.
  L’écart garde le même signe lorsqu’on retire chaque année à tour de rôle.
  Le modèle gel seul obtient un score encore plus bas.
- En juillet, le multirisque fait mieux que la météo de référence trois
  années sur cinq. L’avantage de 0,0132 point de Brier devient un désavantage
  de 0,0005 sur les 164 récoltes qui restent quand on exclut 2021 du bilan.
  En donnant le même poids à chaque couple station et année, le gain sur
  les cinq ans est de 0,0135.
- En août, les scores de la météo de référence et du modèle complet sont
  proches. En juillet et août, retirer les variables de chaleur améliore le
  score sur ces données. Ce constat est exploratoire. Choisir la variante
  après lecture de ces cinq années exigerait un nouveau test indépendant.

Le retrait d’une année change uniquement le calcul de l’erreur, sans
réentraînement. Les effectifs et les groupes de stations restent corrélés.
Un avantage sur cet échantillon ne garantit pas une amélioration future.

### Couverture par date

Sur 96 départements, cinq années et quatre dates, les 1 920 demandes
donnent 1 359 prévisions, dont 1 071 avec rendement vérifiable. Ces dernières
portent sur **317 récoltes départementales distinctes**. Les autres cas
restent visibles avec le motif de l’abstention ou l’absence de rendement.
Les données disponibles à une seule date donnent des effectifs différents
du tableau précédent.

| Prévision au | Dernier mois météo | Prévisions | Vérifiables | Baisses réelles | Brier météo | Brier multirisque |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1er mai | Mars | 333 | 268 | 127 | 0,3028 | 0,3060 |
| 1er juin | Avril | 369 | 292 | 141 | 0,3034 | 0,2868 |
| 1er juillet | Mai | 332 | 258 | 130 | 0,2992 | 0,2882 |
| 1er août | Juin | 325 | 253 | 123 | 0,2869 | 0,2908 |

Les filtres du bilan servent à examiner après coup une année, les récoltes
communes aux quatre dates, les départements dont la dernière surface
viticole connue atteint 1 000 ha ou les séries de test à au moins 98 % de
couverture. Ils ne changent ni les prévisions émises ni leur apprentissage.

## Un exemple où le modèle sous-estime le risque

En Gironde le 1er août 2021, l’estimation de la probabilité de baisse
est de **24,9 %**. Le rendement a finalement reculé de **20,4 %**.
Une alerte déclenchée à partir de 50 % serait donc passée à côté de
cette récolte. Le premier chiffre est une probabilité d’événement,
le second une variation du rendement mesuré.

Du 1er mars à fin juin, Bordeaux-Mérignac enregistre trois jours de
gel dont un depuis avril, 14 jours secs consécutifs du 27 mars au 9 avril,
cinq jours consécutifs de forte chaleur et un maximum de 101,7 mm de pluie
du 16 au 20 juin. La station se situe à 47,7 km du point de référence.
La [comparaison avec Saint-Émilion](WINE_STATIONS.md) montre pourquoi on
ne peut pas en déduire le temps sur chaque parcelle.

## Les indices journaliers

Les 48 éditions [SYNOP de Météo-France](https://www.data.gouv.fr/datasets/archive-synop-omm)
du [calendrier viticole](WINE_CALENDAR.md) couvrent mars à juin de 2014
à 2025. Les 42 postes candidats fournissent 504 séries et 61 488 journées.
Les 96 départements utilisent 41 de ces postes, parfois le même de part
et d’autre d’une limite géographique. Chaque département conserve le
point de référence du [réseau de la phase 36](COVERAGE.md). Les données
quotidiennes locales révisées de la phase 43 et les images satellites ne
sont pas utilisées dans cette comparaison météo datée.

| Groupe | Indicateurs du modèle |
| --- | --- |
| Gel | Nombre de jours sous 0 °C et nombre de ces jours depuis le 1er avril |
| Sécheresse météorologique | Nombre de jours sous 1 mm de pluie et durée de la plus longue séquence |
| Forte chaleur | Nombre de jours à 30 °C ou plus et durée de la plus longue séquence |
| Pluie intense | Nombre de jours à 20 mm ou plus et maximum sur cinq jours consécutifs renseignés |
| Chaleur en période sèche | Nombre de jours chauds dans les séquences sèches d’au moins cinq jours, y compris les quatre premiers jours |

Ce sont des seuils exploratoires. Les jours secs décrivent un manque
de pluie. La teneur en eau du sol, les pratiques culturales, le cépage
et les dégâts subis restent inconnus. Le modèle ne cherche pas à
attribuer une perte à un aléa particulier.

- Le 1er du mois M, les dernières températures utilisables sont celles
  du dernier jour de M−2 à 21 h UTC. Un jour complet comporte huit relevés
  espacés de trois heures. Le minimum et le maximum sont ceux de ces relevés.
- Les cumuls de pluie couvrent des journées de minuit à minuit en UTC.
  Un cumul sur 6, 12 ou 24 heures peut remplacer les observations sur
  3 heures lorsqu’il couvre exactement les créneaux nécessaires, sans
  chevauchement ni interpolation. Une trace de −0,1 est comptée comme
  une quantité non mesurable. La clôture du dernier jour étant au mois
  suivant, ce jour est écarté pour la pluie.
- Un jour incomplet interrompt la séquence correspondante et ne reçoit
  aucune valeur de remplacement. Seuls les intervalles complets de cinq
  jours participent au maximum de pluie. En cas d’égalité on conserve
  le premier intervalle. Température et pluie doivent chacune couvrir
  au moins 95 % des journées attendues, en plus des contrôles de la phase 38.

## Apprentissage et contrôles

Pour chaque région, année et date d’émission, les prévisions réutilisent
les listes d’apprentissage et de test datées de la phase 38. On retire
en plus les stations de la région cible, y compris si un département
extérieur utilise l’une d’elles. Les 247 groupes régionaux conservent
la séparation temporelle et spatiale. L’apprentissage s’arrête à N−2.
Les six rendements nécessaires à une étiquette doivent être publiés avant
l’échéance. Le test exige une surface viticole positive documentée entre
N−6 et N−2. Les données de résultat de l’année visée sont jointes une
fois toutes les prévisions calculées.

Les huit variantes utilisent les mêmes exemples à une date donnée.
La fréquence observée dans l’apprentissage est une référence simple.
Les sept régressions logistiques standardisent leurs variables dans
l’apprentissage, avec C = 0,1. Il faut au moins dix exemples, deux années
et les deux classes. La météo de référence reprend la température moyenne
du dernier mois, le cumul de pluie jusqu’à 21 h du dernier jour, le nombre
de jours sous 0 °C, le nombre de jours atteignant 25 °C et leur plus longue
série. Elle conserve les règles de mesure de la phase 38. Le modèle gel
seul utilise les deux indicateurs du premier groupe.

Les quatre autres variantes retirent chacune un groupe de la régression
complète puis réentraînent le modèle. Le compteur de chaleur en période
sèche est retiré avec la chaleur ou avec la sécheresse. Un écart affiché
en points compare la probabilité complète à celle de la variante réduite.
Ces écarts peuvent se recouvrir et ne sont pas des parts de perte à sommer.

## Reproduire et exporter

Avec le paquet installé et l’option Python `forecast`, exécuter hors ligne
depuis le dépôt les commandes suivantes.

```sh
python -m orbitrisk.catalog.wine_risks_build --verify
python scripts/wine_risks_benchmark.py --output reports/phase44
```

La commande séparée ci-dessous vérifie les valeurs journalières à partir
des archives météo brutes présentes sur ce Mac.

```sh
ORBITRISK_WEATHER_CACHE="$HOME/Library/Caches/OrbitRisk/dated-weather" python -m orbitrisk.catalog.risk_weather_build --verify
```

Ouvrir `reports/phase44/bilan.html` sans connexion. L’API locale authentifiée
sert le bilan sur `GET /v2/wine-risks/wine` et les données sur
`GET /v2/wine-risks/wine/export`. Le guide de `wine-risks.zip` détaille
les fichiers, les clés de jointure, les observations datées et les coefficients.
Filtrer le GeoJSON par `as_of` pour voir une seule date à la fois.
