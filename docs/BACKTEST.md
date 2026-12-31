# Phase 25 — À quelle date peut-on anticiper une baisse de rendement ?

[Ouvrir les backtests du blé tendre](http://127.0.0.1:8000/map/?view=backtests&crop=wheat&target=drop_10&zone=33&year=2024)
dans **Évolutions → Entraînement → Backtests**. Chaque barre correspond à une
date de simulation. Clique sur une date, puis sur l’année de ton choix.
Le tableau donne les résultats par campagne. Le volet départemental permet
de comparer une estimation à la référence et à la récolte publiée.

**Premier constat.** Pour le blé tendre, le 1er juillet est la première des
cinq dates où la forêt aléatoire améliore régulièrement le score de risque.
Au seuil d’alerte de 50 %, elle manque encore 95 baisses sur 143.
Sur les 48 baisses détectées, 44 concernent la seule campagne 2024 et les
quatre autres 2022. En 2020, elle manque les 36 baisses. Un meilleur score
moyen ne suffit donc pas pour annoncer les mauvaises récoltes avec fiabilité.

## Blé tendre en France métropolitaine, campagnes 2019 à 2025

Une baisse correspond à un rendement départemental inférieur ou égal à 90 %
de la moyenne des cinq campagnes précédentes du même département. La surface
cultivée et le volume total peuvent évoluer différemment. Le calcul retient
629 couples département et campagne sur 665 publiés, identiques aux cinq
dates. Chaque couple a le même poids. On utilise les 16 variables, avec
apprentissage jusqu’à l’année N−2 incluse.

| Simulation | Mois observés depuis janvier | Brier de la forêt | Gain sur la référence | Années meilleures sur 7 | Détections sur 143 | Fausses alertes |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1er avril | Jusqu’à février | 0,19194 | −10,7 % | 4 | 9 | 30 |
| 1er mai | Jusqu’à mars | 0,18014 | −3,9 % | 4 | 4 | 6 |
| 1er juin | Jusqu’à avril | 0,16396 | +5,4 % | 3 | 16 | 22 |
| 1er juillet | Jusqu’à mai | 0,13360 | +22,9 % | 6 | 48 | 8 |
| 1er août | Jusqu’à juin | 0,12534 | +27,7 % | 6 | 48 | 7 |

La référence donne à tous les départements la fréquence des baisses observées
pendant l’apprentissage, recalculée chaque année. Son score de Brier global
vaut 0,17333 ici. Ce score est la moyenne des carrés des écarts entre la
probabilité estimée et le résultat (0 ou 1). Plus il est bas, mieux c’est.
Une alerte se déclenche à partir de 50 %. Le graphique de calibration compare
les probabilités moyennes et les fréquences observées dans cinq tranches.
Par exemple, en juillet, le modèle attribue en moyenne 6,6 % de risque aux
446 cas de la première tranche. Il y a eu 57 baisses, soit 12,8 %.

**Régularité.** On demande au moins trois campagnes, un score global meilleur,
un avantage strict dans au moins deux tiers des campagnes et un gain global
encore positif quand on retire chaque année à tour de rôle du calcul du
score. Les modèles restent inchangés pendant ce dernier contrôle. Sans 2024,
l’avantage absolu du 1er juillet tombe à 0,0010 point de Brier. Au 1er juin,
il devient négatif (−0,0161). C’est un critère exploratoire. Les dates ont
été examinées sur les mêmes campagnes, les départements voisins sont liés
et certaines années ont déjà été étudiées en [phase 24](FORECAST.md).
Une validation sur de nouvelles campagnes reste nécessaire.

## Que change l’ajout des données satellite ?

Sélectionne par exemple [Météo seule](http://127.0.0.1:8000/map/?view=backtests&crop=wheat&target=drop_10&features=weather&match_features=true)
puis **Météo et végétation** en laissant cochée **Comparer sur les mêmes
observations qu’avec toutes les variables**. Relance le calcul. Ce réglage
impose les conditions de couverture de toutes les sources, à l’apprentissage
et au test, en gardant uniquement les variables demandées dans le modèle.
Sans ce réglage, la météo seule donne 656 cas évaluables et la météo avec
végétation 643. Le tableau utilise les mêmes 629 cas.

| Variables de la forêt au 1er juillet | Brier | Détections | Fausses alertes |
| --- | ---: | ---: | ---: |
| Météo | 0,13284 | 49 | 9 |
| Météo et végétation | 0,13218 | 49 | 11 |
| Météo, sol et relief | 0,13173 | 50 | 9 |
| Météo, végétation, sol et relief | 0,13360 | 48 | 8 |

Avec la météo seule comme point de départ, le NDVI améliore très légèrement
le score, sans augmenter le nombre de détections. Avec le sol et le relief
déjà présents, il dégrade légèrement le score. Ces écarts ne démontrent
aucun avantage systématique du satellite. Le NDVI est estimé à partir
d’images de visualisation MODIS via GIBS et couvre le département entier.
Les forêts, les villes et les autres cultures contribuent au signal.
La [phase 26](PARCEL_SCENES.md) évalue un autre signal sur un échantillon
de sites, avec des images Sentinel-2 à 10 m et les parcelles de chaque année.

## Autres cultures et territoires

Résultats au 1er juillet pour la forêt avec les 16 variables. Les deux
cibles ont des références et des conditions d’admission différentes. Un
gain positif signifie que l’erreur diminue par rapport à la référence.

| Culture | Cas pour le risque | Baisses réelles | Gain sur le Brier | Gain sur l’erreur de rendement |
| --- | ---: | ---: | ---: | ---: |
| Blé tendre | 629 | 143 | +22,9 % | +10,5 % |
| Vins et moûts | 492 | 204 | −5,0 % | +5,6 % |
| Maïs grain | 616 | 180 | −29,4 % | −16,1 % |
| Pomme de terre de consommation | 631 | 99 | −20,9 % | −17,7 % |
| Carotte | 612 | 64 | −25,9 % | −0,1 % |

Pour tester le transfert géographique, réserve une région entière au test.
Tous ses départements disparaissent de l’apprentissage et du calcul de
la prévision de référence, pour toutes les années. Seuls leurs résultats
sont évalués. Les rendements locaux passés servent toujours à définir la
baisse réellement observée.

- [Bretagne, blé](http://127.0.0.1:8000/map/?view=backtests&crop=wheat&target=drop_10&holdout=53&zone=29) — 28 cas, 2 baisses détectées sur 3 et une fausse alerte.
- [Île-de-France, blé](http://127.0.0.1:8000/map/?view=backtests&crop=wheat&target=drop_10&holdout=11&zone=77) — 28 cas, 4 baisses détectées sur 4 et aucune fausse alerte.
- [Île-de-France, maïs](http://127.0.0.1:8000/map/?view=backtests&crop=maize&target=drop_10&holdout=11&zone=77) — 28 cas, aucune des 8 baisses détectée et 4 fausses alertes.

Ces effectifs sont trop faibles pour estimer la fiabilité des alertes
régionales. Les tests portent sur des départements, sans pondération par
les hectares. Ils ne prédisent pas directement le tonnage régional.

## Combien de temps avant la récolte ?

L’écran indique le délai jusqu’à la récolte de 50 % des surfaces régionales
uniquement lorsqu’une date observée existe dans le relevé intégré. En
Île-de-France, le 1er juillet précédait ce stade du blé de 10 jours en 2020
et de 26 jours en 2021 selon [Agreste, août 2021, page 1](https://driaaf.ile-de-france.agriculture.gouv.fr/IMG/pdf/2021_08_conjoncture_agricole_Ile-de-France_cle0bd5ed.pdf#page=1).
En 2025, le délai était de 11 jours pour le blé et de 100 jours pour le maïs
grain selon le [bilan agricole régional, page 3](https://driaaf.ile-de-france.agriculture.gouv.fr/IMG/pdf/bilan_agricole_2025_idf.pdf#page=3).

Ces dates Céré’Obs décrivent une région et une année. On les ajoute après
le calcul des scores. Elles ne fixent ni le début des travaux ni la date
de récolte d’une parcelle. Un délai négatif indique que la moitié des
surfaces était déjà récoltée. Une case vide indique un délai inconnu.
Un bon résultat en août peut donc arriver trop tard pour agir.

## Protocole et données disponibles

1. Pour chaque 1er du mois d’avril à août et chaque campagne N, recalculer la
   référence, la régression (Ridge ou logistique) et la forêt de 96 arbres
   de la [phase 24](FORECAST.md). Les réglages restent fixes. La fenêtre
   d’apprentissage s’allonge au fil des années. Les premières observations
   proviennent des [archives agricoles](TRAINING.md).
2. Retenir les campagnes historiques admissibles aux cinq dates jusqu’à N−2
   par défaut. C’est une marge choisie par prudence. On peut tester N−1.
   Pour le blé au 1er juillet, ce changement donne 0,13383 contre 0,13360
   avec N−2. Le gain relatif passe à 26,6 % parce que le score de la
   référence se dégrade à 0,18228.
3. Écarter les notices datées après la simulation. Pour un écart ou une
   baisse, vérifier aussi les cinq récoltes nécessaires au calcul de la
   cible d’apprentissage. Compter les dates inconnues et, sur demande,
   les exclure. Les notices des Douanes servent d’indication pour les vins.
   Les premières dates de diffusion manquent pour les quatre cultures
   issues de l’archive Agreste. Exiger une notice y rend le calcul impossible.
4. Utiliser uniquement les variables sélectionnées. Les observations
   mensuelles s’arrêtent à la fin de M−2. Sol et relief sont fixes.
   Le rendement de l’année évaluée et la moyenne des cinq rendements
   antérieurs servent à vérifier la cible et ne figurent pas dans les
   entrées de la régression ou de la forêt.
5. Produire les estimations de chaque date, puis comparer uniquement les
   cas évaluables aux cinq dates. Une prévision d’avril ne dépend donc pas
   des mesures de mai, même si la disponibilité ultérieure peut modifier
   l’échantillon évalué. Les cas écartés figurent dans l’export.

Les données révisées de récolte, la météo reconstruite de TerraClimate et
les images archivées peuvent différer des éditions accessibles le jour
simulé. La marge mensuelle et les notices réduisent certains risques de
fuite sans garantir cette disponibilité. Le champ
`verified_historical_availability` reste faux. Une utilisation en temps
réel demandera de conserver les éditions effectivement reçues et de figer
les prévisions avant la publication des résultats.

Pour le rendement, l’erreur absolue moyenne est exprimée en t/ha ou en
hl/ha. La prévision de référence est la médiane des cinq derniers rendements
admis du département, ou de toutes les lignes d’apprentissage s’il en
reste moins de trois dans le département. Pour l’écart en pourcentage,
la référence prévoit une variation nulle et l’erreur se lit en points.
Pour les trois cibles, le gain relatif vaut 100 × (1 − score du modèle /
score de référence). Il reste vide si la référence vaut zéro.

## Reproduire les calculs

Depuis la racine du dépôt, avec les données embarquées et scikit-learn 1.8.0,
la commande suivante produit les quinze configurations nationales, les sept
variantes de contrôle et une synthèse `scores.csv` de 220 lignes.

```sh
python -m pip install -e ".[forecast]"
python scripts/backtest_benchmark.py --output reports/phase25
```

Le suffixe `lag1` change le délai de récolte admis, `holdout11` et
`holdout53` réservent respectivement l’Île-de-France et la Bretagne au test.
Les trois fichiers `matched-*` servent à comparer les groupes de variables
sur les mêmes observations. Les résultats sont mis en cache localement
dans `data/cache/backtests` suivant les options, les versions des calculs,
les empreintes des archives et les versions de NumPy et scikit-learn.

Chaque ZIP contient les éléments suivants.

| Fichier | Contenu |
| --- | --- |
| `manifest.json` | Paramètres, versions, scores, calendrier, gains après retrait d’une campagne et motifs de rejet |
| `sources.json` | Sources de la récolte, des variables et des contrôles de couverture |
| `predictions.csv` | Une ligne par date et couple département-campagne, avec observation, trois prévisions, avertissements et délai éventuel |
| `folds.csv` | Années et effectifs d’apprentissage, dates inconnues ou tardives, empreintes et éventuels échecs par simulation |
| `scores.csv` | Scores annuels et globaux par date et méthode, référence comprise |
| `calibration.csv` | Fréquences de baisse et probabilités moyennes par tranche, pour le risque uniquement |
| `excluded.csv` | Campagnes non retenues et raisons par date manquante |

Les dates sont en format ISO. Conserver les codes départementaux comme
texte. Les CSV utilisent la virgule comme séparateur et le point décimal.

## API locale

Les routes `GET /v2/atlas/backtest` (JSON) et `GET /v2/atlas/backtest.zip`
acceptent les mêmes paramètres. Elles nécessitent une connexion locale,
`X-API-Key` et `ORBITRISK_LOCAL_WORLD=1`. Une demande sans historique
suffisant renvoie une erreur 422 avec le motif.

| Paramètre | Valeurs | Défaut API |
| --- | --- | --- |
| `crop` | `wheat`, `wine`, `maize`, `potato`, `carrot` | `wheat` |
| `target` | `drop_10`, `change_pct`, `yield_ha` | `drop_10` |
| `features` | `all`, `weather`, `satellite` (météo et NDVI), `site` (météo, sol et relief) | `all` |
| `match_features` | Exiger la couverture des quatre groupes même pour un modèle réduit | `false` |
| `test_from` | Première campagne à tester, de 2019 à 2025 | 2019 |
| `lag` | 1 ou 2 années de décalage sur les récoltes d’apprentissage | 2 |
| `holdout` | Code INSEE de région métropolitaine réservée au test, ou `all` pour le calcul national | `all` |
| `dated_only` | Exiger les notices de récolte datées à l’apprentissage | `false` |
