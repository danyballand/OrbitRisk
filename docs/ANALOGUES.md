# Phase 18 — Rechercher des territoires comparables

Dans OrbitRisk, ouvre [Évolutions → Analogues](http://127.0.0.1:8000/map/?view=analogues).
Pour une première installation, suis le [guide de la carte](MAP.md). Les
deux exemples de cet onglet sont fournis avec le projet. Leur consultation
ne demande ni téléchargement météo ni import préalable de cadastre.

Pour choisir tes propres lieux, ouvre [Satellite et météo](WORLD.md).
Tu peux comparer les images Sentinel-2, la végétation, l’humidité et la
météo du même mois ou utiliser uniquement les séries météo annuelles.

## Reproduire la comparaison entre Épernay et Dinard

1. Conserve le jeu **France**. La référence est la moyenne des saisons
   1961–1990 à Épernay. Les autres stations sont évaluées sur 1991–2020.
2. Sélectionne Dinard sur la carte ou dans le classement. Clique sur chaque
   critère pour voir les observations annuelles et la cible en pointillés.
   Déplace le curseur pour lire une année précise.
3. Lis la colonne **Rang sans**. Elle donne le rang en retirant seulement ce
   critère et en gardant les mêmes candidats. Dinard passe de la première à
   la deuxième place sans l’indice de Winkler.
4. Mets son poids à zéro pour refaire le calcul. Un changement de critères
   peut aussi rendre éligibles des sites qui avaient des valeurs manquantes.
   Les sites hors classement et les années absentes figurent en fin de liste.
5. Pour chercher des valeurs fixées à l’avance, choisis **Plages personnalisées**
   dans la liste des références. Les bornes sont initialisées à partir du
   dernier résultat. Modifie-les dans les unités de chaque indicateur.

### Ce que signifie le score

Pour chaque critère actif, OrbitRisk calcule une moyenne simple sur les
années choisies. L’écart absolu est la distance à la moyenne de référence
ou à la borne la plus proche de la plage. Il est nul dans la plage.
La règle de calcul est la suivante.

    similarité = max(0, 1 − écart absolu / tolérance)
    points = 100 × similarité × poids / somme des poids actifs
    score = somme des points

Chaque critère peut perdre tous ses points. Les autres peuvent compenser
sa perte. Les scores arrondis à six décimales donnent le rang, avec le même
rang en cas d’égalité. La carte distingue les scores de 80 et plus pour
faciliter la lecture. Ce seuil est purement visuel.

Le profil initial donne le même poids aux quatre mesures. Les tolérances
choisies pour illustrer le calcul sont 400 degrés-jours, 15 jours chauds,
4 jours de gel et 200 mm de précipitations. **80,75 sur 100 pour Dinard**
exprime la proximité avec ce profil parmi les 15 stations classées.
La Rochepot manque de données en 2014 et 2015. Épernay sert de référence.
Sur 30 saisons à Dinard, 17 ont atteint ou dépassé les 1 072,72 degrés-jours
de la référence. Cette fréquence complète la comparaison des moyennes.

Une moyenne proche peut masquer des extrêmes très différents. Le score
ne donne ni probabilité de réussite, ni rendement, ni recommandation
de plantation. Le choix du cépage, la disponibilité en eau, le sol,
le calendrier de développement et les maladies restent à étudier.

## Données et échelles

- **France**. Les [observations quotidiennes de Météo-France](https://www.data.gouv.fr/datasets/donnees-climatologiques-de-base-quotidiennes)
  sous Licence Ouverte 2.0 donnent 1 060 saisons complètes pour 17 stations
  entre 1961 et 2024. Le cumul de Winkler additionne chaque jour la partie
  positive de la moyenne des températures minimale et maximale moins 10 °C.
  La période du 1ᵉʳ avril au 31 octobre sert aussi au cumul des précipitations
  et au nombre de jours avec une maximale d’au moins 30 °C. Le gel correspond
  aux minimales sous 0 °C en avril et mai. Il ne tient pas compte du
  débourrement réel. Une saison exige les 214 jours complets. Les codes
  qualité admis sont 0, 1 et 9, ce dernier indiquant un premier filtrage.
  Les séries sont ponctuelles et non homogénéisées. Le choix des stations
  privilégie la disponibilité historique et ne représente pas toute la France.
- **Monde**. L’[exemple NASA POWER](../examples/analogues/README.md)
  compare Bordeaux sur 2001–2010 à sept autres points sur 2011–2020.
  Température moyenne et précipitations cumulées proviennent de la réanalyse
  MERRA-2, sur des années civiles complètes. Les deux critères ont le même
  poids. Les tolérances valent l’étendue des valeurs du fichier (9,84 °C
  et 1 746 mm). Les saisons peuvent être inversées selon l’hémisphère.
  La maille météorologique est bien plus large qu’une parcelle.
- Le fond de carte simplifié [Natural Earth](https://www.naturalearthdata.com/downloads/50m-cultural-vectors/50m-admin-0-countries-2/)
  est embarqué localement. Un trait relie les repères décalés à leur position.
  Pour les groupes denses, utilise la liste.

Pour vérifier l’extrait français à partir des neuf archives du cache ou les
télécharger si elles manquent, exécute `python -m orbitrisk.catalog.agroclimate --check`.
Les empreintes figurent dans [le fichier distribué](../src/orbitrisk/catalog/meteo_france.json).
Les révisions de Météo-France peuvent changer ces empreintes.

## Comparer ses propres données

Clique sur **Importer** et choisis un CSV UTF-8. Le [fichier international](../examples/analogues/world.csv)
illustre le format. L’import ordinaire propose la première année complète
du premier site utilisable et la dernière année complète disponible ailleurs.
Les périodes restent modifiables. Utilise des unités, des saisons et des
définitions comparables sur tous les sites.

- Les cinq premières colonnes sont `id,name,lat,lon,year`. Identifiant stable,
  coordonnées WGS84 en degrés, une ligne par couple site et année.
- Ajoute de 1 à 12 colonnes numériques telles que `pluie [mm]`. Nom court
  commençant par une lettre, puis lettres latines sans accent, chiffres ou
  traits de soulignement. Les unités entre crochets sont optionnelles.
  Séparateur virgule ou point-virgule. Les cases vides restent manquantes.
- De 2 à 200 sites et jusqu’à 20 000 lignes pour 2 millions de caractères.
  Il faut au moins une année avec tous les indicateurs pour initialiser
  l’import. Une fois les poids choisis, seuls les critères actifs imposent
  leur disponibilité à chaque année. La tolérance initiale est l’étendue
  de chaque indicateur, ou 1 pour une série constante.

Le bouton **CSV** exporte une ligne par site et critère actif et une ligne
par site exclu. **Modèle JSON** enregistre les réglages et l’empreinte de la
source. Il contient aussi l’intégralité du CSV pour les données importées
et l’exemple international. Préserve sa confidentialité. Rouvre-le avec
**Importer** pour reproduire une analyse. Le serveur traite le contenu en
mémoire, sans enregistrer le CSV dans l’historique.

## API

`POST /v2/analogues` utilise l’en-tête `X-API-Key`. Envoie `{}` pour les
stations ou un objet avec `csv_data` pour ton texte CSV. La réponse contient
`catalog`, `model`, `targets`, `rows` et `excluded`. Pour rejouer une analyse,
renvoie `model`, l’empreinte `sha256` du catalogue et, le cas échéant, le même
`csv_data`. L’enveloppe du fichier JSON contient aussi `version` pour l’interface.
Une empreinte différente donne HTTP 409. Les paramètres incohérents et les
références incomplètes donnent HTTP 422.

La [comparaison avec huit outils existants](CONCURRENCE.md) propose des
tests de validation sur le terrain avant d’étendre l’interprétation du score.
