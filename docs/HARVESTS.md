# Phase 22 — Récoltes observées

La vue [Évolutions → Récoltes](http://127.0.0.1:8000/map/?view=recoltes)
ouvre les statistiques agricoles de France métropolitaine. La carte montre
les départements. Le panneau de droite affiche le territoire sélectionné,
sa série annuelle et sa couverture. Les observations sont consultables
hors ligne après l’installation.

La [phase 23](TRAINING.md) associe chaque récolte départementale aux variables de météo, de végétation, de sol et de relief. Le lien **Préparer les données** conserve la culture, le département et l’année.

## Deux exemples à explorer

- **[Vigne en Gironde en 2025](http://127.0.0.1:8000/map/?view=recoltes&zone=33&crop=wine&year=2025&mode=ecart).**
  Le volume déclaré de vins et moûts atteint 3 189 493,35 hl pour
  91 264,3957 ha en production. Le rendement est de 34,95 hl/ha, contre
  39,07 hl/ha en moyenne sur 2020–2024. Les écarts valent −10,54 % pour
  le rendement, −17,11 % pour les surfaces et −25,98 % pour le volume.
  Les trois références sont calculées séparément.
- **[Blé tendre en Bretagne en 2024](http://127.0.0.1:8000/map/?view=recoltes&zone=r53&crop=wheat&year=2024&mode=ecart).**
  Les quatre départements comptabilisent 1 787 577 t sur 273 122 ha.
  Le rendement régional atteint 6,54 t/ha, soit −11,42 % par rapport à
  sa moyenne de 2019 à 2023.

Choisis une culture et un indicateur. Clique sur la carte, utilise les
flèches du clavier et Entrée ou choisis un territoire dans la liste.
Le nom de la région au-dessus du sélecteur ouvre son agrégat. Les barres
et le curseur déplacent l’année de récolte. **Détail annuel** présente les
mesures et l’écart de l’indicateur choisi. **Sources et méthode** donne
accès au fichier utilisé.

En mode **Valeurs**, les couleurs répartissent les départements renseignés
en cinq groupes d’effectifs proches, avec regroupement des seuils égaux.
Elles dépendent de l’année. Le mode **Écart à la moyenne** emploie des
seuils fixes de −40, −20, −5, +5, +20 et +40 %. Le gris signale l’absence
de valeur ou de comparaison possible. Les cinq premières années d’une
série n’ont pas encore de référence complète.

Depuis l’[Atlas agricole](ATLAS_SITE.md), le lien **Récoltes observées** est
proposé pour les contours prédéfinis de la Gironde, de la Marne et de la
Bretagne. Il conserve le territoire, la culture et l’année de fin de la
fenêtre. Pour une couche fixe, il reprend la dernière année de l’étude.
Hors de la plage de l’archive, l’année disponible la plus proche est signalée.
Le nom libre d’un tracé ne suffit jamais à lui attribuer une récolte.
Les deux profils de vigne ouvrent les mêmes déclarations toutes catégories
confondues. Ces chiffres ne mesurent pas la récolte du seul pinot noir.

## Couverture de l’édition intégrée

| Culture | Code API | Années | Lignes publiées retenues | Rendements calculables | Unité |
| --- | --- | --- | ---: | ---: | --- |
| Vins et moûts | `wine` | 2009–2025 | 1 473 | 1 391 | hl/ha |
| Blé tendre | `wheat` | 2010–2025 | 1 520 | 1 498 | t/ha |
| Maïs grain | `maize` | 2010–2025 | 1 520 | 1 469 | t/ha |
| Pomme de terre de consommation | `potato` | 2010–2025 | 1 520 | 1 502 | t/ha |
| Carotte | `carrot` | 2010–2025 | 1 520 | 1 471 | t/ha |
| **Ensemble** | | | **7 553** | **7 331** | |

### Sources et conversions

- [Douane française, DGDDI, relevés départementaux](https://www.douane.gouv.fr/la-douane/opendata/mots-cles/recolte).
  Les 17 classeurs donnent la superficie des vignes en production et le
  total déclaré en hectolitres. Une rubrique de production non
  commercialisable apparaît en 2012. Le rattachement à une exploitation
  peut différer du lieu exact des vignes. En 2020, le total commun 67–68
  n’est attribué à aucun des deux départements. En 2022, le total national
  dépasse de 137 892,22 hl la somme des départements. Les totaux
  départementaux concordent avec leurs sous-totaux et sont conservés sans
  correction. OrbitRisk ne produit pas de total national à partir de cette série.
- [Agreste, SSP, Statistique agricole annuelle](https://www.data.gouv.fr/datasets/agreste-statistique-agricole-annuelle-saa),
  [séries longues départementales](https://agreste.agriculture.gouv.fr/agreste-web/disaron/SAA-SeriesLongues/detail/).
  Le classeur définitif est arrêté au 16 octobre 2026. Les années 2010–2019
  ont été révisées à partir du recensement de 2020. Les superficies
  développées sont en hectares et les productions en quintaux, divisés par
  dix pour obtenir des tonnes. Paris est absent du classeur. Les Hauts-de-Seine
  affichent des surfaces nulles pour ces quatre cultures.
  - COP 03 regroupe les blés tendres d’hiver et de printemps, épeautre inclus.
  - COP 14 + 15 regroupe les maïs grain irrigués et non irrigués, hors
    semences et fourrage. En 2025 certains postes irrigués affichent une
    production positive sur zéro hectare. Le total retenu coïncide avec
    COP 18 moins COP 17. Aucun rendement par mode d’irrigation n’est déduit.
  - PDT 06 comprend les primeurs, nouvelles, de demi-saison et de conservation.
  - LEG 46 couvre les carottes pour le frais et l’industrie hors jardins.
    Le total officiel est utilisé même lorsque les deux sous-postes ne
    sont pas détaillés séparément.
- [Contours administratifs Etalab 2025](https://www.data.gouv.fr/datasets/contours-administratifs).
  Les 96 départements et 13 régions actuels sont conservés sur toute la
  période. Les contours simplifiés à 1 km sont projetés en Lambert-93 pour
  l’affichage. La carte dérivée est diffusée sous [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
  Les statistiques proviennent des publications ouvertes d’Agreste et des
  [Douanes](https://www.data.gouv.fr/datasets/statistiques-viti-vinicoles-releves-annuels-des-stocks-et-des-recoltes-depuis-2009).
  Les conversions, agrégations et écarts sont calculés par OrbitRisk.

## Méthode et limites

Une observation est identifiée par la culture, le code du département et
l’année de récolte. Un rendement exige une surface strictement positive et
une production renseignée. Un volume explicitement nul sur une surface
positive donne un rendement nul. Une case absente reste vide. La division
des valeurs sources peut différer légèrement du rendement publié arrondi.

Pour chaque région et chaque année, seuls les départements renseignés à la
fois en surface et en production entrent dans les deux sommes. Les résultats
partiels sont signalés avec le nombre de départements présents. Les
variations du périmètre peuvent affecter la lecture des barres annuelles.

```text
rendement régional = somme des productions / somme des hectares
référence = moyenne des cinq valeurs annuelles de N−5 à N−1
écart (%) = 100 × (valeur en N / référence − 1)
```

La référence exige cinq campagnes consécutives sans valeur manquante et les
mêmes départements que pour l’année N. Un écart exige aussi une référence
positive et une valeur connue pour N. Aucun arrondi ne précède le calcul.

**Portée pour les futurs backtests.** Ce sont des observations historiques
révisées. La date d’une notice des Douanes ne garantit pas la disponibilité
de la version corrigée à cette date. La date d’arrêté d’Agreste ne constitue
pas une date de première diffusion. Une simulation à une date passée devra
contrôler les versions et les délais de chaque variable, y compris les
rendements retardés. Aucun modèle prédictif n’est entraîné à cette étape.
Ne pas multiplier les observations en recopiant un rendement départemental
sur chaque maille du territoire.

## Exports, API et reconstruction

Les CSV donnent la série entière du territoire ou celle des 96 codes
départementaux pour la culture choisie. Les années absentes restent des
lignes vides de mesures. Les colonnes `covered_departments` et
`expected_departments` permettent de contrôler le périmètre. Chaque indicateur
a sa référence sur cinq ans et sa variation en pourcentage. Les unités, le
fournisseur, les URL, la date de notice lorsqu’elle est connue et les
empreintes des fichiers sources et de l’archive accompagnent les résultats.
Conserver les codes comme du texte à l’import, notamment `01`, `2A` et `2B`.

L’[API locale de l’Atlas](ATLAS.md#fichiers-et-démarrage) expose
`GET /v2/atlas/harvests?crop=wine&department=33` avec la clé `X-API-Key`.
Omettre `department` pour l’ensemble des observations de la culture.
Le résultat fournit `units`, `records`, `sources` et `version`. Chaque
ligne renvoie à sa source et distingue `area`, `production` et `yield_ha`.
L’API restitue les lignes disponibles. L’interface complète le calendrier
puis calcule les indicateurs régionaux et les références.

L’archive fournie avec le paquet Python est suffisante pour consulter les
données. Pour la reproduire depuis les classeurs d’origine, depuis la
racine d’une copie du dépôt avec l’environnement virtuel actif, exécuter

```sh
python -m pip install -e '.[harvest]'
python -m orbitrisk.catalog.harvest --output .venv/recoltes-verification.json
cmp .venv/recoltes-verification.json src/orbitrisk/catalog/harvest.json
```

Le premier import télécharge les fichiers dans `data/cache/harvest/`.
Les suivants peuvent réutiliser ce cache hors ligne. Chaque fichier est
vérifié par son empreinte SHA-256. Si le fournisseur révise une édition,
examiner les changements de définition, de structure et de couverture avant
de mettre à jour les empreintes des importateurs. Sans `--output`, la
commande remplace l’archive intégrée après validation. Redémarrer le serveur
pour servir une nouvelle édition. Le script `scripts/harvest_departments.py`
reconstruit séparément le fond de carte à partir des contours Etalab.
