# Phase 19 — Croiser les images satellite et la météo

Dans [Satellite et météo](http://127.0.0.1:8000/map/?view=monde), suis un lieu
au fil des années ou compare jusqu’à six sites. Depuis la carte, le chemin
est **Évolutions → Analogues → Satellite + météo**.

Pour étudier toute une région, ouvre [l’atlas agricole](ATLAS.md). Il découpe
le territoire sur une grille climatique et permet de revenir ici pour
examiner une image datée à l’intérieur d’une maille.

## Reproduire le premier essai

1. Si un rapport est déjà ouvert, clique sur **Modifier les sites** puis
   **Exemple**. Le premier calcul demande un accès Internet et peut prendre
   plusieurs minutes. **Arrêter** interrompt le travail après la lecture en cours.
2. Choisis **Lancer l’analyse**. L’exemple examine chaque mois de juillet
   de 2019 à 2023 sur trois sites ponctuels.

   | Site | Latitude | Longitude |
   | --- | ---: | ---: |
   | Bordelais | 44,85 | −0,08 |
   | Pays de Dinard | 48,58 | −2,08 |
   | Serra Gaúcha, Brésil | −29,17 | −51,52 |

3. Choisis **Bordelais** puis **Humidité · NDMI**. Passe de 2021 à 2022
   avec les vignettes ou les points de la courbe. Voici les valeurs obtenues
   lors du premier calcul.

   | Date de l’image | NDVI | NDMI | Température moyenne de juillet | Pluie en juillet | Jours à 30 °C ou plus |
   | --- | ---: | ---: | ---: | ---: | ---: |
   | 19 juillet 2021 | 0,684 | 0,239 | 20,78 °C | 33,35 mm | 5 |
   | 9 juillet 2022 | 0,552 | 0,056 | 25,31 °C | 5,54 mm | 27 |

   Le passage de 2022 précède de dix jours celui de 2021 dans le calendrier
   cultural. Les conditions météo du mois incluent les jours après le passage.
   Ces deux points suffisent pour formuler une question sur le stress hydrique.
   Pour tester cette hypothèse, il faut aussi connaître les cultures présentes,
   leur stade, le sol, l’irrigation et la météo précédant chaque image.

4. Choisis **Pays de Dinard** et 2023. Sur les quinze observations demandées,
   quatorze scènes ont passé le contrôle. À Dinard, les indices de juillet
   2023 restent vides et la pluie reste lisible. Le catalogue et les traitements
   des fournisseurs peuvent évoluer lors d’une nouvelle collecte.
5. Avec **Comparer dans Analogues**, examine les six critères sur 2019–2022,
   fenêtre complète pour les trois sites. Change de site et d’année pour
   comparer les images datées. Si l’année inspectée est hors de la période
   de référence, l’image de référence correspond à sa dernière année.
   Le score utilise les moyennes des périodes entières. **Météo annuelle**
   donne accès aux cinq années 2019–2023 avec les quatre critères météo.

Pour une série plus longue, conserve uniquement le site du Bordelais, choisis
**Météo annuelle seule**, puis 1981–2025. Avec au moins vingt années complètes,
le graphique compare les moyennes des dix premières et des dix dernières
années. Dans cet exemple, les températures annuelles moyennes atteignent
12,53 °C sur 1981–1990 et 13,97 °C sur 2016–2025. La différence dépend des
périodes choisies et de la maille. Elle ne mesure pas à elle seule une tendance
statistiquement significative.

## Étudier d’autres lieux

Utilise **Vider la liste** pour partir d’une carte vierge. Clique sur la carte,
donne un nom au point, puis choisis **Ajouter**. La saisie directe accepte les
coordonnées en degrés décimaux, arrondies à quatre décimales. La carte repose
sur les contours simplifiés de [Natural Earth](https://www.naturalearthdata.com/).
**Plan en ligne** charge les tuiles [OpenStreetMap](https://www.openstreetmap.org/copyright)
de la zone affichée pour faciliter le placement. Au-delà de 85,05° de latitude
en valeur absolue, utilise les champs de coordonnées.

Les points servent à explorer des contrastes locaux. Le carré autour du point
peut réunir plusieurs parcelles, des routes, de l’eau et du bâti. Une moyenne
sur ce carré ne représente ni une exploitation précise ni une région entière.
En juillet, les sites français et brésilien sont dans des saisons opposées.
Pour étudier la vigne, commence par des régions au calendrier comparable.

## De la source à la mesure

### Météo de 1981 à 2025

OrbitRisk lit les [séries journalières NASA POWER](https://power.larc.nasa.gov/docs/services/api/temporal/daily/)
issues de MERRA-2, sur une [grille de 0,5° en latitude et 0,625° en longitude](https://power.larc.nasa.gov/docs/methodology/).
Deux parcelles éloignées de plusieurs kilomètres peuvent recevoir la même météo.
Le contrôle porte sur les coordonnées, le calendrier UTC complet, les unités
et les valeurs manquantes. Une série journalière incomplète écarte la météo
du site pour la requête concernée. Les images restent consultables.

| Mesure | Variable | Calcul sur le mois choisi ou l’année civile |
| --- | --- | --- |
| Température à 2 m | `T2M` | Moyenne des températures journalières en °C |
| Pluie | `PRECTOTCORR` | Somme des précipitations corrigées en mm |
| Chaleur | `T2M_MAX` | Nombre de jours dont la maximale atteint 30 °C |
| Saturation du sol | `GWETROOT` | Moyenne de la saturation relative de la [zone racinaire de MERRA-2](https://gmao.gsfc.nasa.gov/gmao-products/merra-2/faq_merra-2/), entre 0 et 1 |

### Images de 2018 à 2025

OrbitRisk recherche une acquisition [Copernicus Sentinel-2 L2A](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/S2L2A.html)
par an dans le mois choisi, entre 80° S et 84° N. Avant 2018, la vue annuelle
conserve la météo. L’algorithme lit jusqu’à 80 références STAC mensuelles
dans [Earth Search](https://github.com/Element84/earth-search/blob/main/docs/collections/sentinel-2-l2a.md),
retient une référence par date et teste jusqu’à cinq dates par nébulosité
croissante de la tuile. Il garde la première scène admissible. Les facteurs
d’échelle et décalages radiométriques viennent des métadonnées. Les anciennes
scènes à [décalage ambigu](https://github.com/Element84/earth-search/issues/71)
sont écartées.

- La fenêtre de 1 280 m de côté est centrée au nœud de grille UTM de 20 m
  le plus proche. L’image couleur utilise les bandes B04, B03 et B02 à 10 m,
  soit 128 × 128 pixels avec une échelle de réflectance fixe de 0 à 0,30.
- Le [masque SCL](https://custom-scripts.sentinel-hub.com/custom-scripts/sentinel-2/scene-classification/)
  conserve les classes 4, 5 et 6, soit végétation, surfaces non végétalisées
  et eau. Au moins 70 % des 4 096 pixels de 20 m doivent rester valides
  sur toutes les bandes. Le PNG rend les autres pixels transparents.
- Les bandes à 10 m sont moyennées par blocs de 2 × 2. Sur chaque pixel
  exploitable, le [NDVI](https://custom-scripts.sentinel-hub.com/custom-scripts/sentinel-2/ndvi/)
  vaut `(B08 − B04) / (B08 + B04)` et le
  [NDMI](https://custom-scripts.sentinel-hub.com/sentinel-2/ndmi/)
  vaut `(B08 − B11) / (B08 + B11)`. Chaque indice est ensuite moyenné
  spatialement sur le même masque. La surface observée peut varier selon la date.
- Les scènes contiennent des données Copernicus Sentinel modifiées des années
  affichées. Conserve cette attribution lors de la diffusion des images.
  Le masque exclut notamment la neige. Une analyse de l’enneigement exige
  un autre masque et un autre indicateur.

## Comparaisons et exports

Le moteur [Analogues](ANALOGUES.md) privilégie le plus grand nombre de sites
complets sur une période commune, puis la période continue la plus longue et
enfin la plus récente. La première référence admissible est présélectionnée.
Chaque critère a le même poids au départ. Les tolérances illustratives sont
5 °C, 100 mm par mois ou 500 mm par an, 10 jours par mois ou 40 jours par an,
0,3 pour la saturation et 0,4 par indice. Ces paramètres sont modifiables.
Le score mesure une ressemblance entre sites selon ces choix. Il ne prédit
ni une récolte ni la viabilité économique d’une culture.

- **CSV** exporte les mesures de la vue active, y compris les cellules vides.
  Le suffixe `_m07` identifie juillet. Les années sans image ne sont pas
  remplacées par une autre année ou par zéro.
- **Rapport JSON** réunit les coordonnées, les périodes, les séries, les
  erreurs, les images PNG en base64, les dates, les liens vers les sources
  et les empreintes des fichiers. Le bouton sur la photo télécharge le PNG.
- **Modèle JSON** dans Analogues sauvegarde le tableau et les réglages
  pour reproduire le score. Conserve le rapport séparément pour les photos.

## Exécution locale

Après [installation de la carte](MAP.md), recompile l’interface avec
`cd web && npm ci && npm run build`. Sur le Mac configuré, le lanceur
`scripts/cadastre-local serve` active la collecte. Pour un autre poste,
depuis la racine du dépôt dans l’environnement Python du projet, lance
`ORBITRISK_ENV=local ORBITRISK_LOCAL_WORLD=1 uvicorn orbitrisk.api.main:app --host 127.0.0.1 --port 8000`.
Utilise un seul processus. L’API vérifie la clé `X-API-Key` et l’accès local.

| Route | Usage |
| --- | --- |
| `POST /v2/world/job` | Une étude à la fois, avec `sites` (nom `name`, latitude `lat`, longitude `lon`), `start`, `end` et `month` de 1 à 12 ou `null` pour la météo seule |
| `GET /v2/world/job` | Progression et identifiant du rapport terminé |
| `DELETE /v2/world/job/{id}` | Demande d’arrêt du calcul identifié |
| `GET /v2/world/reports` | Historique local |
| `GET /v2/world/reports/{id}` | Rapport avec les observations et les tableaux pour Analogues |

La première collecte envoie les coordonnées et dates aux fournisseurs concernés.
Les noms choisis restent locaux. NASA POWER et Earth Search peuvent appliquer
des quotas. Un quota suspend les nouvelles requêtes à la source concernée pour
le reste du calcul. Le cache dans `data/cache/world/` conserve les séries
journalières, les scènes et les recherches de dates inspectées sans scène
valide. L’historique SQLite dans `data/processed/world/` permet de rouvrir
un rapport sans contacter ces fournisseurs. Ces répertoires sont exclus de Git.
