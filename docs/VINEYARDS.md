# Phase 37 — Que voit-on sur les vignes au printemps ?

**Sur les 13 récoltes vérifiables avec images, le modèle limité aux vignes
déclarées en 2018 manque les cinq baisses de rendement.** Le modèle qui
regarde tout le carré en repère une. Dans une seconde comparaison, sur
285 récoltes avec météo, les écarts aux printemps précédents ne font
pas mieux que les relevés bruts. Ces essais ne justifient pas une alerte
automatique.

La [phase 38](WINE_CALENDAR.md) élargit la surface étudiée, actualise le découpage et compare quatre dates de prévision, de mai à août.

Dans **Entraînement → Vignes**, choisir un département et une année.
L’onglet Météo fonctionne pour les 96 départements métropolitains.
Dix sites offrent aussi des images appariées. La prévision porte toujours
sur le rendement viticole départemental par hectare. L’utilisateur peut
changer la prise de vue affichée sans modifier les observations utilisées
pour calculer la prévision du 1er juillet.

## Deux exemples en Gironde

- [Campagne 2024](http://127.0.0.1:8000/map/?view=vignes&crop=wine&zone=33&year=2024).
  Le modèle qui utilise les images du carré de Saint-Magne-de-Castillon
  estime le risque à 50,6 %. En limitant l’image aux cellules de vigne de
  2018, le risque passe à 42,8 %. Le seuil d’alerte est de 50 %. Le rendement
  départemental baisse de 11,7 % par rapport à la moyenne des cinq campagnes
  précédentes. C’est la seule détection du modèle sur le carré entier.
- [Campagne 2025](http://127.0.0.1:8000/map/?view=vignes&crop=wine&zone=33&year=2025).
  La station de Bordeaux-Mérignac se trouve à 47,7 km du site. La moyenne
  de mai dépasse de 0,8 °C la médiane des quatre printemps de référence
  exploitables, de 2021 à 2024. Le cumul de pluie de mars à mai dépasse
  sa médiane de 14,7 mm. Le modèle national utilisant les écarts seuls
  donne 20,7 %. Dans le petit groupe satellite, le carré entier donne
  37,8 % et les vignes de 2018 donnent 37,6 %. Tous manquent la baisse de
  10,5 %. Les groupes ont des apprentissages différents.

### Le périmètre des vignes change

Sous les images, déplier la comparaison des déclarations. En Gironde en
2025, sur ce carré de 2,56 km de côté, on compte 1 197 cellules
déclarées en vigne aux deux dates, 1 760 en 2018 seulement et 281 en 2025
seulement. Une cellule de 20 m de côté vaut 0,04 ha sur la grille UTM.
Cela représente respectivement **47,88 ha, 70,40 ha et 11,24 ha** de
cellules intérieures. Ce calcul exclut les bordures mixtes et ne mesure
pas la surface cadastrale exacte.

| Campagne comparée à 2018 | Cellules communes sur 23 095 | Part du masque initial retrouvée |
| --- | ---: | ---: |
| 2021 | 19 466 | 84,3 % |
| 2022 | 18 366 | 79,5 % |
| 2023 | 18 153 | 78,6 % |
| 2024 | 17 337 | 75,1 % |
| 2025 | 15 859 | 68,7 % |

Le tableau regroupe les cellules des dix sites. À Saint-Magne-de-Castillon
seul, cette part vaut 40,5 % en 2025. Un changement de déclaration peut
tenir à la couverture du registre ou au tracé d’une parcelle. La carte ne
prouve ni une plantation ni un arrachage. Les déclarations de la campagne
étudiée servent uniquement à ce contrôle après récolte. La comparaison
reste possible même en l’absence d’images disponibles à temps.

## Test météo avec éditions datées

On reprend le [réseau de la phase 36](COVERAGE.md). Pour chaque station,
chaque année et chaque date simulée, on calcule la médiane de chaque
variable sur les cinq printemps **strictement antérieurs**. Au moins trois
printemps doivent satisfaire les mêmes critères pour les cinq variables.
On soustrait chaque médiane à la valeur de l’année. Ces écarts s’expriment
en unités physiques. Cette référence récente est trop courte pour décrire
une tendance climatique à long terme.

Les variables sont la température moyenne de mai, la pluie cumulée de
mars à mai, le nombre de jours avec un relevé sous 0 °C, le nombre de jours
atteignant 25 °C et la plus longue série de ces derniers. Les seuils de
qualité, le traitement des lacunes, le calendrier UTC et les dates de
publication suivent la [méthode du printemps](SPRING.md). L’historique
commence en 2014. Les exemples d’apprentissage avec trois années de
référence commencent au plus tôt en 2017.

Sur 480 cas possibles de 2021 à 2025, on émet 360 prévisions. Les
conditions de présence viticole et de qualité météo de la phase 36 en
écartent 116. Le minimum de trois printemps passés en écarte quatre de
plus. Les six rendements nécessaires à la vérification manquent pour
75 prévisions. Les 285 restantes concernent 74 départements et 128 couples
station et campagne. Parmi elles, 169 ont cinq printemps de référence,
93 en ont quatre et 23 en ont trois.

| Modèle météo national | Brier | Baisses détectées sur 143 | Fausses alertes vérifiées |
| --- | ---: | ---: | ---: |
| Fréquence dans l’apprentissage | 0,2793 | 0 | 0 |
| Mesures brutes | 0,2834 | 2 | 1 |
| Écarts locaux | 0,2965 | 2 | 3 |
| Mesures brutes et écarts | 0,3027 | 2 | 1 |

Les deux détections concernent l’Aveyron et la Lozère en 2024, avec la
même station de Millau. Une autre alerte du modèle brut reste invérifiable.
Le score de Brier est l’erreur quadratique moyenne des probabilités.
Plus il est bas, mieux c’est. En retirant une campagne à la fois, sans
réentraînement, les écarts locaux restent moins précis que la fréquence.
La plage du gain de Brier va de −0,0201 à −0,0120.

## Comparaison rétrospective des images

Le masque est celui des cellules intérieures de vigne, code VRC, dans
le [RPG IGN / ASP de 2018](https://www.data.gouv.fr/datasets/rpg).
Sa date de version exacte reste inconnue. **Le test satellite est donc
rétrospectif.** On conserve le même découpage pour toutes les campagnes.
Une cellule de 20 m doit contenir quatre centres de pixels de 10 m classés
en vigne. À Tuffalun, le masque compte 23 cellules. Ce site reste visible
et ne satisfait jamais le minimum de 25 cellules exploitables.

Les dix centres représentent 480 créneaux entre mars et mai 2018–2025.
Les 470 fenêtres disponibles proviennent de 399 scènes distinctes
[Sentinel-2 L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a).
On vérifie les quatre bandes, les indices et les grilles de référence de la
[phase 33](FIELDS.md). La version de la notice STAC et les quatre objets
doivent précéder le 1er juillet simulé, y compris pour les observations
historiques d’apprentissage. Les versions retrouvées ne garantissent pas
la reconstitution exhaustive du catalogue disponible à l’époque.

Sur les 300 créneaux de test, 165 éditions ont une date admissible. Parmi
ces 165 images, 115 offrent simultanément sur les deux surfaces au moins
25 cellules valides et 60 % de couverture. Les deux modèles satellite
ajoutent aux mesures météo et à leurs écarts la moyenne de mai et la pente
sur 30 jours de deux indices, végétation (NDVI) et humidité (NDMI).
Les moyennes sont calculées sur les mêmes quinzaines. La régression
linéaire utilise les jours moyens d’acquisition et donne le même poids à
chaque mois. Il faut mai et au moins un autre mois parmi mars et avril.

| Année | Images datées à temps | Paires retenues | Récoltes évaluées | Baisses |
| --- | ---: | ---: | ---: | ---: |
| 2021 | 0 | 0 | 0 | — |
| 2022 | 0 | 0 | 0 | — |
| 2023 | 50 | 36 | 3 | 0 |
| 2024 | 55 | 36 | 6 | 4 |
| 2025 | 60 | 43 | 4 | 1 |

Les 13 récoltes restantes concernent huit départements. Les modèles
météo sont réentraînés sur les mêmes observations que les modèles satellite
dans ce groupe. Le score de Brier atteint 0,2146 pour la météo brute,
0,2267 pour la fréquence, 0,2211 pour le carré entier et 0,2415 pour les
cellules de vigne. La comparaison manque de recul. La sélection d’un petit
carré et l’évolution des déclarations limitent son interprétation.

## Protocole commun et reproduction

Le seuil est une baisse du rendement départemental par hectare d’au moins
10 % par rapport à la moyenne des cinq récoltes précédentes. Le modèle
déclenche une alerte à partir de 50 % de probabilité. À chaque 1er juillet,
l’apprentissage exclut toute la région cible, s’arrête au plus tard en N−2
et exige que les six [rendements des Douanes](https://www.douane.gouv.fr/la-douane/opendata/mots-cles/recolte)
de chaque étiquette soient déjà publiés. Les régressions logistiques
utilisent C = 0,1. Les moyennes et écarts types de standardisation sont
calculés uniquement sur les exemples d’apprentissage. On exige au moins
dix exemples, deux campagnes et les deux classes.

Depuis l’environnement Python du projet, exporter le bilan sans réseau.

```sh
python scripts/vineyards_benchmark.py --output reports/phase37
```

- `bilan.html` contient toutes les vues NDVI disponibles et les cartes
  de recouvrement. L’application permet aussi d’examiner l’indice NDMI.
- `weather.geojson` associe les résultats météo aux 96 départements.
  `vineyard.geojson` localise les dix centres avec leurs résultats.
  Filtrer les deux couches sur `year` pour choisir une campagne.
- `declarations.geojson` décrit les cellules de 20 m regroupées en
  polygones, en longitude et latitude WGS 84. Filtrer par `department`
  et `year`. La colonne `category` distingue `both`, `2018_only` et
  `year_only`. `declarations.csv` donne aussi les surfaces par site. On
  reconvertit chaque couche en grille pour vérifier les cellules exportées.
- `vineyards-wine.zip` contient les mesures, les motifs d’abstention,
  les versions et deux journaux d’apprentissage distincts. Dans ses
  50 GeoTIFF, les bandes 1 à 12 alternent NDVI et NDMI par quinzaine.
  Appliquer `code × 0,01 − 1` hors valeur 255. La bande 13 contient le
  masque de 2018. La bande 14 sert uniquement au contrôle après récolte.

L’API locale authentifiée expose `GET /v2/vineyards/wine` et les suffixes
`/export`, `/image/{code}/{year}/{month}/{half}/{index}/{scope}.png`
et `/overlap/{code}/{year}.png`. Les valeurs d’indice sont `ndvi` et
`ndmi`, les périmètres `zone` et `vineyard`. Une édition satellite absente
ou tardive renvoie HTTP 404.

Pour revérifier tous les résultats depuis les caches de bandes et de
versions de la [phase 35](SPRING.md) avec l’option Python `forecast`,
exécuter la commande suivante. Elle utilise aussi les fichiers du réseau
météo et du registre intégrés au paquet et laisse l’archive intacte.

```sh
python -m orbitrisk.catalog.vineyards_build --verify
```
