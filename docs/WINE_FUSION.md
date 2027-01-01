# Phase 45 — Les images des vignes améliorent-elles les prévisions de rendement ?

[Explorer la Gironde au 1er juillet 2024](http://127.0.0.1:8000/map/?view=fusion&crop=wine&zone=33&year=2024&month=7&panel=dated).
Dans **Entraînement → Multirisque**, choisir **Comparer avec le sol et les images satellites**.
La carte montre l’écart de probabilité en points, le risque de chaque modèle,
le résultat observé ou l’une des mesures. L’année choisie pilote la carte.
Le bilan de droite porte par défaut sur toutes les campagnes de l’échéance.

**Les éditions datées de Sentinel‑2 améliorent légèrement la prévision météo
du 1er juillet sur 11 récoltes. La fréquence historique seule fait mieux aux
quatre échéances de ce test.** Il est trop tôt pour utiliser ces résultats
comme alerte. Le modèle de la [phase 44](WINE_RISKS.md) reste inchangé.

La [phase 46](WINE_NETWORK.md) reprend le test du 1er juillet sur 35 départements
et vérifie si le gain persiste sur les 11 récoltes de départ et les nouvelles zones.

## Lire un exemple

Pour la Gironde, le risque étudié est une baisse du rendement viticole par
hectare d’au moins **10 %** par rapport à la moyenne des cinq campagnes
précédentes. Au 1er juillet 2024, les deux modèles ont appris sur les mêmes
21 récoltes hors région. Le risque estimé passe de **37,9 % à 40,5 %** en
ajoutant les indices de vigne. Le rendement a finalement reculé de 11,7 %.

Les prises des 9 et 24 mai, disponibles au plus tard le 28 mai, donnent un
indice de végétation (NDVI) de 0,664 et un indice d’humidité du couvert (NDMI)
de 0,258. La vignette montre une des trois fenêtres de vigne le 24 mai.
Le NDVI de cet extrait, 0,674, diffère de la moyenne utilisée par le modèle.
Les deux cartes dérivées des bandes optiques visualisent les cellules du
masque. Le NDMI renseigne sur la végétation. L’eau du sol est estimée
séparément à une autre échelle.

L’écart entre les deux risques est un changement d’estimation. Il ne chiffre
ni une perte causée par la sécheresse ni un effet des images sur la récolte.
Une mesure peut rester affichée quand la météo ou l’apprentissage empêchent
le calcul du risque. Une case vide ne vaut jamais zéro.

## Comparer les résultats

Le score de Brier est la moyenne des carrés des écarts entre la probabilité
estimée et le résultat (0 ou 1). **Plus le score est bas, mieux c’est.**
Le gain est le score météo moins celui du modèle enrichi. La colonne
« Fréquence » utilise simplement la part de baisses parmi les exemples
d’apprentissage du même groupe. Chaque colonne marquée « + » contient aussi
les neuf variables météo. Les nombres sont arrondis après calcul.

Les lignes concernent le premier jour du mois, sur les campagnes 2021 à 2025.
Les quatre dates visent **la même récolte**. Les effectifs ne s’additionnent
pas. Les références météo sont réentraînées sur les cas admis dans chaque
volet. Changer de volet change aussi l’échantillon et les coefficients.
Pour comparer les dates sans changer de récoltes, choisir le bilan
**Quatre échéances**. Ce filtre intervient seulement après les simulations.

### Images de vigne dont l’édition précède la simulation

| Échéance | Vérifiables | Baisses | Fréquence | Météo | + Sentinel‑2 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mai | 14 | 7 | 0,30489 | 0,35628 | 0,35902 |
| Juin | 17 | 8 | 0,24209 | 0,29413 | 0,29418 |
| Juillet | 11 | 5 | 0,26031 | 0,30207 | 0,29202 |
| Août | 12 | 5 | 0,25065 | 0,26500 | 0,30675 |

Sur les 200 échéances possibles des dix départements pilotes, 113 disposent
d’une image admissible avant les contrôles météo et d’apprentissage. Les
54 prévisions vérifiables portent sur **19 couples département et année** de
2023 à 2025, dont seulement sept aux quatre dates. Aucune édition retenue
ne permet un test daté en 2021 ou 2022. Le Gard et l’Hérault partagent la
station 07643 dont les lacunes empêchent les estimations dans cette étude.

Le gain de juillet vaut 0,01005 sur sept départements. Les trois années
contribuent respectivement deux, trois et six vérifications. En retirant
chaque campagne à tour de rôle du bilan, le gain va de 0,00484 à 0,01316.
Ce contrôle sans réentraînement ne mesure pas l’incertitude statistique.
Il faudrait davantage de campagnes indépendantes avant de conclure.

### Sol et végétation départementale en rétrospective

[Cartographier le stock d’eau du sol en mai 2024](http://127.0.0.1:8000/map/?view=fusion&crop=wine&zone=33&year=2024&month=7&panel=regional&layer=soil_mm).
[Repérer les écarts de végétation du même mois](http://127.0.0.1:8000/map/?view=fusion&crop=wine&zone=33&year=2024&month=7&panel=regional&layer=ndvi_anomaly).
Les cartes d’écarts comparent chaque département à sa propre référence.
Les couleurs vont du brun pour un déficit au vert pour un excédent. Les
bornes sont fixes entre les campagnes afin de faciliter la comparaison.
Elles servent à la lecture de la carte et ne définissent aucun seuil d’alerte.

Les 96 départements sont consultables. Sur l’ensemble des quatre dates,
315 récoltes distinctes sont vérifiables dans 73 départements, dont 205
prévues à toutes les dates. L’ajout conjoint du sol et de MODIS augmente
l’erreur à chaque échéance.

| Échéance | Émises | Vérifiables | Fréquence | Météo | + Sol | + MODIS | + Sol et MODIS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Mai | 323 | 258 | 0,30409 | 0,30972 | 0,33273 | 0,30926 | 0,32974 |
| Juin | 365 | 288 | 0,29333 | 0,28661 | 0,30053 | 0,30877 | 0,32151 |
| Juillet | 329 | 255 | 0,30238 | 0,28771 | 0,29561 | 0,30757 | 0,31855 |
| Août | 325 | 253 | 0,29581 | 0,29082 | 0,29292 | 0,29913 | 0,30715 |

### Toutes les sources en rétrospective

[Comparer les ajouts sur les pilotes](http://127.0.0.1:8000/map/?view=fusion&crop=wine&zone=33&year=2024&month=7&panel=combined).
Une image est exploitable pour 194 des 200 échéances avant les autres filtres.
Les simulations portent finalement sur 33 récoltes distinctes dans huit
départements, dont 15 aux quatre dates. En juin, Sentinel‑2 seul en complément
de la météo réduit le Brier de 0,00628. En ajoutant aussi les mesures du sol
et de MODIS, l’erreur dépasse celle de la météo seule.

| Échéance | Vérifiables | Fréquence | Météo | + Sentinel‑2 | + Sol et MODIS | + Les trois |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mai | 25 | 0,27373 | 0,28085 | 0,28173 | 0,27619 | 0,27742 |
| Juin | 29 | 0,29282 | 0,25017 | 0,24389 | 0,28586 | 0,28437 |
| Juillet | 22 | 0,27603 | 0,24843 | 0,24838 | 0,28563 | 0,28472 |
| Août | 22 | 0,25376 | 0,26752 | 0,28187 | 0,25709 | 0,26599 |

## Ce qui était disponible à chaque date

1. **Météo et rendements.** Les 247 groupes de test du [calendrier viticole](WINE_CALENDAR.md)
   fixent les dates, les régions et les versions des rendements des Douanes.
   Au 1er du mois M, les relevés SYNOP vont de mars à la fin de M−2, avec le
   dernier jour de pluie écarté et au moins 95 % de journées complètes par
   mesure. Les neuf variables couvrent gel, épisodes secs, chaleur et pluies
   fortes. Les rendements d’apprentissage s’arrêtent au plus tard en N−2.
   La région évaluée et toutes ses stations sont exclues de l’apprentissage.
2. **Sentinel‑2.** Sur trois carrés de 2,56 km de côté par pilote, les
   masques de vigne du RPG de N−2 délimitent des cellules de 20 m. Pour M−2
   (mars à juin), une prise exige 25 cellules exploitables et au moins 60 %
   des cellules du masque. Les moyennes des fenêtres ont le même poids au
   sein de chaque date, puis les dates ont le même poids dans le mois. La
   vignette montre la fenêtre comptant le plus de cellules valides à la
   dernière date retenue. Les grilles d’affichage sont quantifiées au
   centième, les modèles utilisent les moyennes archivées avant quantification.
3. **Volet daté.** La date de publication retenue est la plus tardive des
   dates de création, de mise à jour et de dernière modification des bandes.
   La prise et son édition doivent précéder strictement l’échéance du groupe
   de test. Le filtre précède le calcul des moyennes, y compris pour chaque
   campagne d’apprentissage. Le calendrier archivé a été reconstitué après
   coup avec au plus une image par quinzaine. Une édition trop tardive est
   écartée sans rechercher de substitut. Le catalogue visible à l’époque et
   la date de diffusion des masques restent incertains.
4. **Volets rétrospectifs.** Les [indicateurs de sol et de végétation](SIGNALS.md)
   sont ceux de M−2 dans les éditions locales, sans preuve de publication
   à la date historique. TerraClimate modélise le stock d’eau départemental
   en mm. NASA POWER donne la saturation racinaire en % à un point fixe.
   On ajoute les écarts aux cinq mêmes mois antérieurs, en mm et points.
   Les anomalies du NDVI MODIS Aqua et de sa variation depuis le mois
   précédent sont estimées à partir des classes de couleur NASA GIBS sur
   tout le département. Elles demandent au moins trois années valides parmi
   cinq, 70 % de couverture et dix échantillons par mesure et par paire.
   Le volet combiné admet aussi les rééditions Sentinel‑2 et les
   [prises supplémentaires ciblées autour des gels](WINE_STATIONS.md).
5. **Comparaison.** Dans chaque volet, une observation manquante exclut
   l’exemple de toutes les variantes. Chaque régression logistique
   standardise ses variables dans son apprentissage, avec C = 0,1. Il
   faut au moins dix exemples, deux campagnes et les deux classes.
   Les résultats définitifs sont joints après le calcul des prévisions.
   Les récoltes inconnues restent hors des scores. Les départements
   partageant une station ne sont pas indépendants. Une pondération égale
   par couple station et année est fournie dans l’export.

## Reproduire en local

Avec le paquet installé et l’option Python `forecast`, ces commandes
recalculent le bilan à partir des archives locales puis exportent les résultats.

```sh
python -m orbitrisk.catalog.wine_fusion_build --verify
python scripts/wine_fusion_benchmark.py --output reports/phase45
```

Ouvrir `reports/phase45/bilan.html` hors ligne. Les 210 extraits de vigne
sont intégrés en NDVI et NDMI. Dans `wine-fusion.zip`, le guide `LIRE.txt`
décrit les fichiers CSV, les coefficients, les listes d’apprentissage et
les empreintes des sources. Pour cartographier les 2 320 lignes de
`predictions.geojson`, filtrer sur `panel` et `as_of`.

L’API locale authentifiée expose `GET /v2/wine-fusion/wine`, le même ZIP
sur `/export` et les images sur `/image/{code}/{year}/{horizon}/{panel}/{index}.png`
sous ce préfixe. L’index vaut `ndvi` ou `ndmi`, le volet `dated` ou
`combined`. Une image absente renvoie HTTP 404.
