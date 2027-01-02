# Phases 67 à 71 · Prévoir le rendement viticole avant récolte

[Ouvrir la Gironde au 1er juillet 2025](http://127.0.0.1:8000/map/?view=observatoire&tab=avant&zone=33&year=2025&month=7&panel=image).
Le modèle météo et Sentinel-2 estimait **40,33 hl/ha** avec une fourchette
indicative de **23,18 à 54,61 hl/ha**. La référence locale était de
39,07 hl/ha. Choisir **Voir la récolte observée** pour découvrir les
34,95 hl/ha publiés ensuite, soit une baisse de 10,54 %. Le risque de
baisse d’au moins 10 % était estimé à 31,3 %. Sur ce cas le modèle
surestime le rendement et manque le sens de la variation.

Les estimations sont des simulations historiques à partir des éditions
archivées. L’outil peut également calculer un bulletin local à partir de
nouvelles mesures. Il ne collecte pas automatiquement les données en direct.

## 67 · Fixer ce qu’on pouvait connaître

| Émission à 00 h UTC | Météo SYNOP | Mois Sentinel-2 |
| --- | --- | --- |
| 1er mai | Mars | Mars |
| 1er juin | Mars et avril | Avril |
| 1er juillet | Mars à mai | Mai |

Toute édition doit précéder strictement le jour d’émission. Les millésimes
anciens réédités avant cette échéance peuvent entrer dans l’apprentissage.
La simulation ne reprend ni le cumul de pluie sur l’année civile ni le
déficit de la saison complète de [Potentiel](LAND_POTENTIAL.md).

Pour chaque département, on retient les cinq rendements utilisables les
plus récents des huit années précédentes. Les surfaces doivent être
positives et la moyenne strictement positive. Au moins un millésime doit
dater des trois dernières années. Ces deux fenêtres sont des hypothèses
de travail visant à éviter les références trop anciennes.

**Exemple de décalage.** Le 1er mai 2024, les éditions 2021 et 2022
conservées dans le projet ne sont pas encore disponibles. Elles sont datées
du 10 mai 2024. Avec un dernier millésime connu de 2020 au mieux, le modèle
s’abstient partout. Au 1er juin, ces deux récoltes entrent dans la référence.
L’édition 2023, datée du 8 juillet 2024, reste exclue aux trois dates.
Les résultats sont sensibles à la qualité de l’archive des publications.

Les rendements viennent des [Douanes](https://www.douane.gouv.fr/la-douane/opendata/mots-cles/recolte),
tous vins et moûts confondus. Les contrôles reprennent les dates de notice
et de dernière modification des fichiers de [l’étude datée](DATED.md).
Le fichier Agreste intégré aux quatre autres cultures est une édition finale
de 2026. Il ne permet pas de reconstituer leurs apprentissages à ces dates.

## 68 · Observer les événements météo et les épisodes secs

Les 96 départements métropolitains sont rattachés au réseau fixe de
[stations](WINE_STATIONS.md). Le calcul reprend les
[observations SYNOP de Météo-France](https://www.data.gouv.fr/datasets/archive-synop-omm)
et les contrôles de [la phase 44](WINE_RISKS.md). Il exige au moins 95 %
de journées complètes pour les températures et les précipitations. Le
dernier jour de pluie est exclu car son cumul exigerait le mois suivant.

- **Températures** utilise le nombre de jours de gel, le gel à partir
  d’avril, les jours à 30 °C ou plus et la plus longue série chaude.
- **Températures + pluie** ajoute les jours à moins de 1 mm, la plus longue
  série sèche, les jours chauds au cours d’une série sèche d’au moins cinq
  jours, les jours à 20 mm ou plus et le maximum cumulé sur cinq jours.
  Une journée manquante interrompt les séries.

Ces observations décrivent l’exposition à la sécheresse et à la pluie.
Elles ne mesurent pas la réserve en eau des racines. Aucune réanalyse du
sol publiée après l’échéance n’est introduite pour compléter les données.

## 69 · Intégrer la végétation et l’humidité du couvert

Le volet **Stations + Sentinel-2** reprend les 30 carrés fixes de
[Printemps](SPRING.md), chacun de 2,56 km de côté. On utilise les moyennes
NDVI et NDMI sur les pixels valides de chaque acquisition de la période.
Il faut au moins 60 % de couverture claire sur 16 384 cellules. Une prise
par quinzaine au maximum, puis une moyenne à poids égaux entre les prises.
L’interface montre la dernière prise admissible pour chaque bulletin émis.

Les dates de création et de mise à jour des notices
[Sentinel-2 L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a)
et les horodatages des quatre fichiers de bandes sont contrôlés. Le choix
initial des créneaux a été reconstitué après coup. La liste exhaustive des
scènes disponibles à l’époque reste inconnue. Les carrés comprennent toute
la végétation. L’absence de masque parcellaire annuel évite de supposer une
date de publication inconnue du registre.

## 70 · Estimer la récolte et sa dispersion

La cible est la variation du rendement en pourcentage de la référence
connue à l’échéance. Pour chaque exemple historique, la référence utilise
seulement les campagnes antérieures à cet exemple et les versions connues
au moment de l’entraînement. Les observations météo commencent en 2014,
les images en 2018.

Chaque modèle est ajusté sur dix exemples et deux campagnes au minimum.
L’année N et l’année N−1 sont exclues de l’apprentissage. Elles ne servent
jamais de cibles d’entraînement. Le rendement N−1 peut servir à la référence
locale s’il est déjà publié. La région testée et toutes les stations qu’elle
utilise sont exclues, y compris les stations partagées avec une autre région.

La référence prédit une variation nulle. Les autres modèles utilisent une
régression ridge avec constante libre, standardisation sur l’apprentissage
et pénalité fixée à 10. Les modèles d’un volet utilisent les mêmes exemples.
On multiplie la référence locale par un plus la variation estimée divisée
par cent. Le résultat est borné à zéro.

On retire successivement chaque campagne de l’apprentissage et on réajuste
le modèle pour mesurer les écarts entre variations observées et estimées.
Les centiles 10 et 90 de ces écarts, ajoutés à l’estimation puis convertis
en hl/ha, donnent la fourchette. Le risque est la fraction des écarts qui
ramèneraient la variation à −10 % ou moins. Pour la référence, il correspond
à la fréquence historique des baisses. Les observations de la même année
peuvent être corrélées. La fourchette est empirique et sa couverture future
reste incertaine.

## 71 · Vérifier les résultats sur les mêmes récoltes

Les 1 440 situations possibles combinent 96 départements, trois échéances
et cinq campagnes de 2021 à 2025. Les estimations sont figées et leur
empreinte est calculée avant la jointure avec les résultats définitifs.
Une émission sans récolte finale reste comptée et n’entre pas dans l’erreur.

| Volet et échéance | Émises | Vérifiées | Référence | Températures | Avec pluie | Avec Sentinel-2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Stations · mai | 233 | 231 | **10,51** | 12,58 | 11,81 | — |
| Stations · juin | 319 | 317 | **10,22** | 10,51 | 10,96 | — |
| Stations · juillet | 297 | 294 | **10,31** | 11,70 | 11,92 | — |
| Images · mai | 29 | 29 | 13,60 | 13,18 | 12,44 | **12,37** |
| Images · juin | 54 | 54 | **11,56** | 13,83 | 14,87 | 15,35 |
| Images · juillet | 46 | 46 | **11,57** | 13,51 | 13,06 | 13,00 |

Les erreurs absolues moyennes sont en hl/ha. Chaque observation département
et année a le même poids. Les 339 récoltes distinctes du volet stations
incluent les 60 du volet images. Les effectifs ne s’additionnent pas.
Les prévisions avec images couvrent 2023 à 2025.

Pour isoler l’apport des images, comparer les deux dernières colonnes
sur une même ligne. En mai, le modèle complet réduit l’erreur d’environ
1,23 hl/ha par rapport à la référence et de seulement 0,07 hl/ha par
rapport à la météo avec pluie. En juin, l’ajout des images dégrade le résultat.

En choisissant **Mêmes récoltes aux trois dates**, on conserve 198 cas
pour les stations et 21 pour les images. Pour ces 21 cas, les erreurs
du modèle complet atteignent 11,51 en mai, 14,34 en juin et 12,10 en
juillet. La référence donne respectivement 12,92, 11,46 et 11,46.
Les nouvelles publications peuvent modifier la référence en cours de saison.

Le score de Brier concerne le risque de baisse. En mai, avec images, il
atteint 0,234 contre 0,226 pour la fréquence historique. L’amélioration
de la quantité estimée ne se retrouve donc pas sur le risque. Ces résultats
ne justifient pas de déclenchement automatique d’alerte.

## Calculer un bulletin à partir de nouvelles observations

Dans l’environnement Python du projet, commencer par le cas réel fourni.

```sh
python -m orbitrisk.catalog.preharvest --example > exemple.json
python -m orbitrisk.catalog.preharvest --input exemple.json > bulletin.json
```

Le fichier d’entrée décrit un département et une seule échéance. Il ne
contient aucun rendement à prédire. Le format est celui d’`exemple.json`
dans le ZIP.

- `code` est le code départemental et `as_of` une date ISO au 1er mai, juin
  ou juillet. Les années 2021 à 2027 sont admises. L’historique embarqué
  s’arrête en 2025. Au-delà, il faut actualiser les archives.
- `weather` contient la station attendue, les éditions mensuelles et les
  journées du 1er mars à la fin de M−2. Les températures minimale et maximale
  sont en °C, la pluie en mm. Les nombres de relevés vont de 0 à 8.
  Les champs `observed_through`, `modified` et `available` doivent correspondre
  aux périodes et aux éditions. La dernière pluie journalière est nulle au
  sens JSON (`null`, avec zéro relevé).
- `shots` peut être vide pour le volet stations. Chaque prise fournie
  doit concerner le carré et la quinzaine attendus. Elle contient les indices,
  les effectifs de pixels, la date et les métadonnées `proof` des quatre bandes.
  Le lecteur contrôle la chronologie et les plages numériques. Il ne télécharge
  pas les fichiers pour authentifier les mesures externes ni leur emplacement.

La commande renvoie les deux volets, leurs motifs éventuels d’abstention,
les paramètres d’entraînement et l’empreinte des entrées. Les mesures
externes restent locales et ne changent pas le bilan historique intégré.

## Accès, export et reproduction

Les routes locales authentifiées `GET /v2/observatory/preharvest` et
`GET /v2/observatory/preharvest/export` servent le rapport et son ZIP.
`predictions.csv` conserve une ligne par situation, volet et méthode, soit
10 080 lignes. `manifest.json` reprend l’interface et les images.
`audit.json` contient les versions, les données d’apprentissage, les
coefficients et les erreurs historiques. `sha256.json` permet de vérifier
les fichiers. Les dates, seuils et paramètres sont identiques hors ligne.

```sh
python -m pytest -q tests/unit/test_preharvest.py tests/unit/test_observatory.py
python scripts/observatory_benchmark.py --output reports/phases67-71
```
