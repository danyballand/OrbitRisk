# Phase 38 — À partir de quand voit-on venir une baisse de rendement viticole ?

**Aucune des quatre dates ne permet de donner l’alerte de façon fiable.**
En examinant les quatre prévisions de 269 récoltes, la météo signale au
moins une fois 9 des 135 baisses, avec 2 fausses alertes. Dans un second
essai sur 12 récoltes disposant aussi d’images, la météo enrichie par
Sentinel-2 en signale 2 sur 7. Sur ces deux échantillons, aucune récolte ne déclenche deux alertes
consécutives. Les deux essais couvrent des récoltes différentes.

La [comparaison des modèles et des seuils](WINE_MODELS.md) reprend ces
mêmes prévisions pour mesurer le coût des détections supplémentaires
en fausses alertes.

Ouvrir **Entraînement → Échéances**. Choisir une campagne, un département
et un modèle. Chaque bouton représente le premier jour du mois. La sélection
indique les mesures admises, les dates des illustrations et le résultat connu
après récolte. L’onglet « Mêmes récoltes » compare chaque date sur les cas
vérifiables aux quatre échéances. « Toutes par date » inclut aussi les séries
incomplètes. Une abstention signifie que la prévision manque.

- [Gironde en 2025](http://127.0.0.1:8000/map/?view=echeances&crop=wine&zone=33&year=2025&month=8&panel=satellite).
  Le risque estimé passe de 51,2 % en mai à 32,4 % en juin, 30,8 % en
  juillet puis 20,3 % en août. Le rendement baisse de 10,5 %. Le risque
  franchit le seuil uniquement en mai.
- [Côte-d’Or en 2024](http://127.0.0.1:8000/map/?view=echeances&crop=wine&zone=21&year=2024&month=6&panel=satellite).
  La seule autre détection du modèle satellite intervient en juin à
  51,6 %. La baisse atteint 35,2 %. Le modèle météo réentraîné sur ces
  mêmes cas la détecte aussi.
- [Gers en 2021](http://127.0.0.1:8000/map/?view=echeances&crop=wine&zone=32&year=2021&month=5&panel=weather).
  Le réseau météo signale le risque en mai à 71,7 %, puis le ramène à
  13,7 % en juin. Le rendement perd 30,2 %. Les éditions satellite
  retrouvées sont trop tardives cette année-là.

## Ce que les quatre simulations pouvaient utiliser

La cible est une perte d’au moins 10 % du rendement départemental par
hectare par rapport à la moyenne des cinq campagnes précédentes. Le seuil
de décision reste fixé à 50 %. L’historique des rendements provient des
[Douanes](https://www.douane.gouv.fr/la-douane/opendata/mots-cles/recolte).
Un cas d’apprentissage exige six rendements datés avant l’échéance
et ne peut dépasser l’année N−2. La région testée est entièrement exclue.
Chaque régression logistique standardise ses variables dans son propre
apprentissage. Elle conserve C = 0,1, au moins 10 exemples, deux années
et les deux classes. Les résultats définitifs servent à la vérification
une fois les prévisions calculées.

| Prévision simulée | Mois d’observation | Météo émise sur 480 | Météo vérifiable | Satellite vérifiable sur 50 |
| --- | --- | ---: | ---: | ---: |
| 1er mai | Mars | 406 | 335 | 23 |
| 1er juin | Mars et avril | 405 | 326 | 21 |
| 1er juillet | Mars à mai | 364 | 289 | 16 |
| 1er août | Mars à juin | 341 | 269 | 16 |

Le décalage d’un mois entier laisse du temps pour la publication.
Les données sont contrôlées à chaque échéance, y compris les exemples
historiques utilisés pour l’ajustement. Une édition disponible le jour
de la simulation est exclue. Les pronostics portent sur des départements,
même si l’image affichée représente une petite partie d’un vignoble.

### Météo sur les mêmes 269 récoltes

Le score de Brier est l’erreur quadratique moyenne des probabilités.
Un score plus faible est préférable. La fréquence de référence est la
part de baisses parmi les exemples d’apprentissage.

| Échéance | Fréquence | Météo | Détections sur 135 | Fausses alertes | Météo à apprentissage commun |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mai | 0,3094 | 0,2959 | 3 | 0 | 0,3025 |
| Juin | 0,2983 | 0,3087 | 1 | 0 | 0,3132 |
| Juillet | 0,3023 | 0,2975 | 4 | 0 | 0,3101 |
| Août | 0,3007 | 0,2904 | 1 | 2 | 0,3033 |

Ces 269 récoltes concernent 75 départements et 122 couples station et
année. Six des neuf détections portent sur des surfaces historiques
inférieures à 1 000 ha. Les alertes invérifiables dans l’ensemble complet,
respectivement 0, 5, 1 et 2, restent exclues des décomptes de succès.

**Pourquoi le mois le plus précis change-t-il ?** Le 10 mai 2024, les
éditions utilisées pour 2021 et 2022 deviennent disponibles. Les exigences
de qualité météo écartent aussi des observations à mesure que la période
s’allonge. En dernière colonne on conserve, pour chaque région et campagne,
les mêmes exemples d’apprentissage aux quatre dates. La météo de mai donne
alors le score le plus bas et les quatre détections de juillet disparaissent.
Cette analyse de sensibilité exige de connaître la disponibilité aux
quatre dates. Elle se fait après coup et n’intervient dans aucune prévision.

Les 48 [archives SYNOP de Météo-France](https://www.data.gouv.fr/datasets/archive-synop-omm)
couvrent mars à juin 2014–2025. Les 42 stations candidates, les distances,
les conditions de qualité et le contrôle de surface viticole reprennent le
[réseau de la phase 36](COVERAGE.md). Les mesures vont jusqu’à 21 h UTC
le dernier jour du dernier mois. La clôture à minuit d’un mois intérieur
ne sert que si le mois suivant est déjà intégré. Le modèle prend la moyenne
des températures du dernier mois, la pluie cumulée, les jours sous 0 °C,
les jours atteignant 25 °C et la plus longue série de ces jours depuis mars.
Il s’agit de relevés toutes les trois heures. Le test de juillet reproduit
les probabilités du réseau élargi de la phase 36.

### Images sur les mêmes 12 récoltes

| Échéance | Fréquence | Météo réentraînée | Météo et vignes | Détections sur 7 | Fausses alertes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mai | 0,3311 | 0,3763 | 0,3466 | 1 | 0 |
| Juin | 0,2838 | 0,3699 | 0,3408 | 1 | 0 |
| Juillet | 0,3036 | 0,3292 | 0,3315 | 0 | 0 |
| Août | 0,3076 | 0,3176 | 0,3302 | 0 | 0 |

Les 12 récoltes communes couvrent neuf départements, avec une seule récolte
en 2023, six en 2024 et cinq en 2025. En autorisant une seule échéance
vérifiable, on atteint 26 récoltes distinctes, dont 10 baisses. Les images
améliorent le score par rapport à la météo appariée en mai et juin. À
chacune des quatre dates, la fréquence d’apprentissage reste plus précise.
Ces résultats sont trop fragiles pour sélectionner un mois ou régler le seuil.

## Les vignes observées

On a examiné les 30 centres et leurs 60 voisins fixes du
[pilote à trois fenêtres](DATED.md). Pour chaque campagne de 2018 à 2025,
on érode les parcelles VRC du [registre IGN / ASP](https://www.data.gouv.fr/datasets/rpg)
de deux ans auparavant, donc de 2016 à 2023, sur les mêmes grilles UTM.
Le retrait de bordure vaut 10 m. Le nombre de parcelles compte les
identifiants avec au moins un centre de pixel intérieur à 10 m. Les
indices exigent quatre centres par cellule de 20 m. Les identifiants
sont annuels. Additionner les huit campagnes compterait plusieurs fois
les mêmes terres.

En 2025, sur les 90 carrés de 2,56 km de côté, 24 contiennent au moins
25 cellules de vigne. Cela représente **2 250 parcelles déclarées en
2023, dont 1 022 dans les dix carrés centraux et 1 228 chez les voisins**.
Les départements viticoles suivis restent les mêmes. Une zone suffisamment
grande peut encore manquer d’images claires.

Les 1 472 fenêtres datées proviennent de 539 scènes distinctes
[Sentinel-2 L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a).
On exige des dates de version antérieures à l’échéance pour la notice STAC
et les quatre bandes B04, B08, B11 et SCL. Les copies retrouvées ne
reconstituent pas tout le catalogue visible à l’époque. Les éditions des
images de 2021 et 2022 sont trop récentes pour leurs propres échéances.
Pour 2023 à 2025, au 1er août de chaque campagne, 534 fenêtres sont
datées à temps. Il en reste 416 avec 25 cellules claires et 60 % de
couverture sur la vigne. La date de publication de la copie exacte du
registre parcellaire reste inconnue. **Le volet satellite est rétrospectif.**

Le NDVI suit la végétation et le NDMI l’humidité de la végétation. Chaque
couple fenêtre et date exploitable pèse autant dans le mois. L’image
d’illustration maximise le nombre de cellules claires parmi les prises
retenues. Le modèle utilise les deux indices du dernier mois, obligatoires,
et dès juin leurs moyennes sur les mois disponibles depuis mars, à poids
mensuels égaux. Un mois absent reste vide. Ces mesures décrivent une
évolution de la végétation sans établir la date de floraison ou de maturité.

### Que change le découpage seul ?

Sur les dix carrés centraux de la [phase 37](VINEYARDS.md), les déclarations
de 2023 retrouvent 18 518 des 21 071 cellules déclarées en vigne en 2025,
soit 87,9 %. Le découpage fixe de 2018 en retrouve 15 859, soit 75,3 %.
Dans l’autre sens, 79,3 % des cellules de 2023 et 68,7 % de celles de
2018 se retrouvent en 2025. Ces différences de recouvrement ne prouvent
ni une plantation ni un arrachage. Les déclarations de l’année étudiée
ne servent qu’à ce diagnostic après récolte.

Pour isoler l’effet du découpage, le second contrôle conserve les mêmes
images centrales exploitables sur les deux emprises et les mêmes cas d’apprentissage et d’évaluation par échéance.

| Échéance | Récoltes du contrôle | Brier fixe 2018 | Brier N−2 |
| --- | ---: | ---: | ---: |
| Mai | 21 | 0,26905 | 0,26898 |
| Juin | 18 | 0,28919 | 0,28925 |
| Juillet | 14 | 0,26094 | 0,26135 |
| Août | 13 | 0,26963 | 0,27419 |

Les deux découpages détectent la même baisse en juin et aucune aux trois
autres dates. Le gain de recouvrement ne se traduit donc pas ici par une
meilleure détection.

## Utilisation hors ligne

Avec l’environnement Python du projet, exporter les résultats sans réseau.

```sh
python scripts/wine_calendar_benchmark.py --output reports/phase38
```

- `bilan.html` permet de changer de département, d’année, d’échéance et
  d’indice sans serveur. Les 226 aperçus sont intégrés au fichier.
- `forecasts.geojson` contient une géométrie par département et campagne.
  Les colonnes `p_weather_05` à `p_weather_08` et `p_vines_05` à
  `p_vines_08` permettent de cartographier chaque échéance.
- `wine-calendar.zip` regroupe le manifeste, les sources et empreintes,
  les observations, les quatre journaux d’apprentissage, les tables CSV,
  les 90 centres pour chacun des huit millésimes dans `windows.geojson` et les 118 GeoTIFF
  des fenêtres de test. Lire `LIRE.txt` pour les bandes et les échelles.
  La valeur 255 représente l’absence de mesure. Les rasters sont arrêtés
  au 1er août. Les tables précisent les limites aux dates précédentes.

L’API locale authentifiée expose `GET /v2/wine-calendar/wine`, le suffixe
`/export` et `/image/{code}/{year}/{horizon}/{month}/{index}.png`.
Le mois de prévision va de 5 à 8 et le mois observé de 3 à 6. Une
illustration indisponible à cette date donne HTTP 404.

Pour reconstruire depuis les caches, utiliser l’option Python `forecast`.
Après la [collecte des centres](FIELDS.md), les trois premières commandes
complètent les caches de météo, de parcelles et d’images. La dernière
commande recalcule et compare tous les fichiers hors ligne.

```sh
python -m orbitrisk.catalog.season_weather
python -m orbitrisk.catalog.vine_masks
python -m orbitrisk.catalog.vine_collect --workers 4
python -m orbitrisk.catalog.wine_calendar_build --verify
```

Les emplacements se configurent avec `ORBITRISK_SERIES_CACHE`,
`ORBITRISK_DATED_CACHE`, `ORBITRISK_ASSETS_CACHE`, `ORBITRISK_WEATHER_CACHE`
et `ORBITRISK_VINE_MASKS_CACHE`. Les réponses WFS peuvent contenir un
horodatage variable. Un nouveau téléchargement peut changer l’empreinte
des sources, même si les masques sont identiques. La vérification
repose sur les copies locales conservées.
