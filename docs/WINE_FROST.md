# Phase 42 — Que voit-on dans les vignes avant et après un gel en station ?

Sur 80 campagnes départementales, **21 disposent d’images comparables et
quatre d’une paire dont les éditions météo et satellite étaient disponibles
avant le 1er août**. Le NDVI diminue dans 43 des 55 paires de prises de vue.
La plupart des images retrouvées ont été publiées ou rééditées trop tard
pour rejouer la prévision de leur campagne. Une seule prévision passe toutes
les conditions du test daté. Cet historique ne permet pas de conclure à un
gain prédictif.

La [phase 43](WINE_STATIONS.md) compare ces résultats à ceux de stations
plus proches et d’une série Sentinel‑2 enrichie.

[Explorer la Gironde en avril 2021](http://127.0.0.1:8000/map/?view=gel&crop=wine&zone=33&year=2021&month=8&index=ndvi&episode=2021-04-07&position=0)
dans **Entraînement → Gel**. Cliquer sur une cellule de vigne ou choisir
une parcelle dans la liste pour agrandir les trois cartes. Basculer entre
le NDVI, qui décrit la verdure du couvert, et le NDMI, lié à son humidité.
Les couleurs représentent des indices calculés sur les bandes Sentinel‑2.
Le NDMI ne mesure pas directement l’eau du sol.

## La Gironde du 3 au 23 avril 2021

La station de Bordeaux-Mérignac a enregistré du gel le 7 avril, à **47,7 km**
du centre de la fenêtre étudiée près de Saint-Magne-de-Castillon. Les deux
images couvrent les mêmes 2 922 cellules de vigne de 20 m, soit 116,88 ha.
Le sélecteur propose 69 parcelles déclarées en 2019 disposant de suffisamment
de cellules valides. Une fenêtre peut ne couvrir qu’une partie d’une parcelle.

| Mesure sur la fenêtre centrale | 3 avril | 23 avril | Variation | Cellules en recul d’au moins 0,05 |
| --- | ---: | ---: | ---: | ---: |
| NDVI | 0,52769 | 0,47322 | −0,05447 | 45,79 % |
| NDMI | 0,13800 | 0,09143 | −0,04657 | 43,22 % |

Le rendement viticole par hectare de la **Gironde** a baissé de 20,4 %
par rapport aux cinq campagnes précédentes. Ce chiffre concerne tout le
département. On ignore la température au niveau de chaque pied de vigne et
la récolte propre aux parcelles affichées. Le changement de végétation
peut aussi refléter la croissance saisonnière, le sol, l’enherbement ou
des interventions agricoles. Le recul de 0,05 est un repère de lecture.

Cette paire est rétrospective. La dernière version nécessaire parmi les
archives retrouvées est datée du 18 août 2026. La date de prise de vue et
la date à laquelle cette copie pouvait être utilisée sont deux informations
différentes.

## Que se passe-t-il à la même période sans gel observé ?

Sur la fenêtre centrale en Gironde, quatre autres millésimes remplissent les
critères. Les calculs sont refaits pour chaque comparaison sur les cellules
de vigne claires dans les **quatre images**. Le périmètre commun varie donc
selon l’année témoin, ce qui explique que les variations de 2021 diffèrent
légèrement de celle de la fenêtre entière.

| Année témoin | Variation du NDVI en 2021 | Variation du NDVI témoin | Écart 2021 moins témoin |
| --- | ---: | ---: | ---: |
| 2018 | −0,0442 | −0,0041 | −0,0401 |
| 2019 | −0,0450 | −0,1000 | +0,0549 |
| 2020 | −0,0531 | −0,0066 | −0,0466 |
| 2023 | −0,0514 | −0,0214 | −0,0300 |

En 2019, la baisse est plus marquée sans gel relevé pendant l’intervalle.
Les témoins aident à interpréter l’évolution. Ils ne permettent pas
d’attribuer un dommage au gel. La comparaison suit les mêmes emplacements
géographiques, avec les masques de chaque année. Un identifiant de parcelle
RPG est propre à son millésime.

Pour chaque autre année, les deux dates doivent être à sept jours au plus
des dates initiales dans le calendrier. Tous les mois couvrant les deux
intervalles superposés dans le calendrier doivent avoir des températures
suffisamment renseignées. Aucun jour de gel observé n’est admis entre la
plus ancienne des deux dates de début et la plus récente des deux dates
de fin, bornes incluses. On minimise la somme des deux décalages de dates,
puis on maximise la surface commune. Le minimum est de 25 cellules et 60 %
du masque initial. Sur les 55 paires, 34 disposent d’au moins un témoin,
pour 59 comparaisons. Les témoins peuvent être postérieurs à l’événement.
Leur calcul intervient après celui des prévisions.

Sur ces 34 paires, la variation du NDVI est plus faible pendant la période
du gel que pendant **toutes les périodes témoins dans 18 cas**. Elle est
plus forte que chez tous les témoins dans 11 cas. Dans les 5 autres cas,
le sens de l’écart dépend du témoin choisi. Pour reproduire ce décompte,
regrouper les lignes de `controls.csv` par `pair` et regarder si les valeurs
de `ndvi_contrast` sont toutes négatives, toutes positives ou de signes
différents. Une progression plus lente peut donner un écart négatif même si
le NDVI augmente. Plusieurs fenêtres peuvent décrire le même épisode de
gel et ne constituent donc pas des observations indépendantes.

## Comment les images sont retenues

La phase 42 reprend les [images et dates de la phase 38](WINE_CALENDAR.md)
et prolonge la [comparaison du gel entre voisins](WINE_LOCAL.md). La zone
pilote couvre dix départements de 2018 à 2025, avec jusqu’à trois carrés de
2,56 km de côté par site. Ces carrés décrivent une partie des vignobles.

1. Les relevés SYNOP toutes les trois heures sont regroupés par jour UTC de
   mars à juin. Un relevé sous 0 °C suffit pour signaler un jour de gel. Les
   jours consécutifs forment un épisode, même à cheval sur deux mois. Les
   mois de température insuffisante sont signalés et écartés. Le décompte
   est départemental. Plusieurs sites peuvent utiliser la même station.
2. Chaque année N utilise les déclarations de vigne VRC du registre
   parcellaire graphique N−2. Après retrait de 10 m en bordure, une cellule
   de 20 m est attribuée à une parcelle si ses quatre centres de pixels de
   10 m ont le même identifiant. Les géométries d’origine reproduisent les
   328 332 cellules des 187 fenêtres annuelles avec images. Cela ne représente
   pas 328 332 emplacements distincts sur huit ans.
3. Les prises de vue Sentinel‑2 L2A doivent précéder strictement le début de
   l’épisode et suivre strictement sa fin, à 21 jours maximum de chaque côté.
   Les cellules doivent être exploitables aux deux dates pour les deux indices.
   On conserve au moins 25 cellules et 60 % du masque par fenêtre. Parmi les
   paires admissibles, le tri minimise d’abord la durée, puis la plus grande
   des deux distances temporelles au gel, puis maximise les cellules communes.
   La variation observée ne participe pas au choix.
4. Les bandes rouge B04, proche infrarouge B08 et infrarouge B11, filtrées
   avec la classification SCL, donnent le NDVI et le NDMI. Les calculs
   réutilisent les grilles d’indices de la phase 38 arrondies au centième
   par cellule. Les moyennes et les variations utilisent exactement les
   mêmes cellules. Une parcelle sélectionnable exige au moins cinq cellules
   communes et 60 % de couverture de sa partie intérieure dans la fenêtre.
5. Les 41 campagnes avec gel observé comptent 102 épisodes, dont 38 encadrés
   par au moins une paire. Plusieurs épisodes peuvent partager les mêmes
   images. Chaque paire de prises de vue dans une même fenêtre compte
   une seule fois dans le bilan. Les 1 998 observations de parcelle par
   paire concernent 1 457 couples millésime et identifiant. Une même parcelle
   peut être observée plusieurs fois.

## Test de prévision au 1er août

La cible est une perte d’au moins 10 % du rendement viticole départemental
par hectare par rapport aux cinq campagnes précédentes. Le test porte sur
2021 à 2025. Les observations antérieures à 2021 peuvent alimenter
l’apprentissage. Les six rendements nécessaires à une étiquette doivent
être disponibles avant l’émission. L’apprentissage exclut toute la région
cible et ne dépasse pas N−2. Il exige dix récoltes, deux campagnes et
les deux classes. Les rendements de vérification sont joints après calcul.

On compare deux régressions logistiques avec C = 0,1, standardisées sur les
mêmes exemples d’apprentissage. La première utilise le nombre de jours de
gel de mars à avril, le nombre de jours de gel d’avril et le rang du dernier
gel sur cette période. La seconde ajoute les variations de NDVI et NDMI
des paires de mars à juin. Chaque paire distincte pèse autant au sein d’une
campagne départementale. Une campagne sans paire exploitable ne reçoit
aucune des deux probabilités.

Le volet daté filtre les éditions météo et satellite avant de choisir les
paires. Le volet rétrospectif admet également les versions satellite plus
récentes. Les deux volets gardent le décalage sur les rendements. La date
de diffusion du RPG exact demeure incertaine dans les deux cas.

| Volet | Département | Année | Apprentissage | Météo | Météo et images | Baisse observée d’au moins 10 % |
| --- | --- | --- | ---: | ---: | ---: | --- |
| Daté | Gers | 2025 | 11 | 51,7 % | 52,5 % | Non |
| Rétrospectif | Côte-d’Or | 2024 | 13 | 75,5 % | 62,8 % | Oui |
| Rétrospectif | Gers | 2025 | 13 | 56,4 % | 58,1 % | Non |

Trois des quatre campagnes disposant d’une paire à temps n’ont pas assez
d’exemples hors région. Le Gers 2025 figure dans les deux volets. Il n’y a
donc que **deux récoltes distinctes** avec au moins une simulation.
Les scores de Brier affichés décrivent ces seuls cas. Aucun seuil d’alerte
ne peut être validé avec cet échantillon.

## Reproduire et exporter

Avec le paquet installé et son option Python `forecast`, exécuter hors ligne
depuis le dépôt les commandes suivantes.

```sh
python -m orbitrisk.catalog.wine_frost_build --verify
python scripts/wine_frost_benchmark.py --output reports/phase42
```

La commande séparée `python -m orbitrisk.catalog.frost_parcels --verify`
reconstruit aussi les identifiants à partir des copies locales des géométries
RPG. Elle nécessite les caches initiaux `data/cache/parcel-scenes` pour les
centres de 2018 à 2023 et `ORBITRISK_VINE_MASKS_CACHE` pour le reste.
L’étude et le rapport courants lisent directement l’archive vérifiée fournie.

Ouvrir `reports/phase42/bilan.html` sans connexion. Les routes locales
authentifiées `GET /v2/wine-frost/wine` et `GET /v2/wine-frost/wine/export`
servent l’étude et son archive. Celle-ci contient les tableaux CSV, les
paramètres, les métadonnées et les surfaces de cellules comparées en GeoJSON.
Les contours suivent les cellules de 20 m utilisables, pas les limites
juridiques des parcelles.

Les 55 GeoTIFF du répertoire `rasters` sont dans le fuseau UTM de leur
fenêtre. Les six premières bandes donnent avant, après et variation du NDVI
puis du NDMI, à l’échelle 0,01. La septième est un identifiant numérique
local à relier au CSV sur `pair` et `label`. La valeur absente est −32768.
Le guide de l’archive précise la signification des colonnes et les sources.
