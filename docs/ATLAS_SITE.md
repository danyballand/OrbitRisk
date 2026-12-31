# Phase 21 — Sol, relief et soleil dans l’Atlas agricole

L’[Atlas local](http://127.0.0.1:8000/map/?view=atlas) permet de poser deux questions
distinctes. Où les conditions se rapprochent-elles d’un profil agricole au
fil des années ? Où le sol et le relief correspondent-ils aussi aux critères
choisis ? Pour y répondre, il conserve une même grille et sépare les séries
annuelles des cartes de référence.

Voir aussi les [récoltes observées de la phase 22](HARVESTS.md) pour examiner les rendements, superficies et volumes publiés par territoire.

## Reproduire une comparaison

1. Dans **Nouvelle étude**, choisis un exemple, dessine une zone ou importe
   son contour GeoJSON. Garde **Sol, relief et soleil** coché et lance le calcul.
   Pour une ancienne étude, **Ajouter sol et relief** crée une nouvelle version
   avec la même emprise, les mêmes dates et la même option satellite.
2. Sélectionne **Vigne · pinot noir**, **Compatibilité multicritère**, **10 ans**,
   1981–1990 et 2016–2025. En mode **Évolution**, le panneau indique les
   contributions du climat et du rayonnement à la différence de score.
3. En mode **Valeurs**, lis les points obtenus par critère. Clique sur le
   nom d’un critère pour ouvrir sa carte ou sur une maille pour lire ses
   mesures. **Régler** modifie les hypothèses sans télécharger de nouvelles données.
4. Essaie **Vigne · plage large** puis **Compatibilité climatique**. Une
   différence entre ces lectures peut venir des seuils, des poids et des
   surfaces couvertes. Vérifie les km² comparables avant toute interprétation.
5. Pour visualiser de petits écarts spatiaux, coche **Échelle locale** sur les
   valeurs du score multicritère, du soleil ou d’une carte fixe. Les six seuils
   sont les septiles des valeurs des mailles complètes des première et dernière
   fenêtres possibles, ou de la seule carte fixe. Ils restent constants pendant
   l’animation. Si les seuils arrondis se confondent, seule l’échelle commune
   est proposée. Pour comparer les couleurs entre régions, décoche cette option.

## Ce qui varie et ce qui reste fixe

| Couche | Source et échelle d’origine | Lecture |
| --- | --- | --- |
| Météo et soleil | [TerraClimate v1.1](https://doi.org/10.5281/zenodo.23961197) · 1/30° | Séries reconstruites à partir des mois de chaque saison |
| Sol | [ISRIC SoilGrids 2.0](https://docs.isric.org/globaldata/soilgrids/SoilGrids_faqs_01.html) · 250 m | Prédictions moyennes pour les 5 premiers centimètres |
| Relief | [Copernicus DEM GLO-90](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM) · environ 90 m | Modèle de surface qui inclut végétation et constructions |
| Cultures, bâti et eau | [Sentinel-2, Impact Observatory](https://planetarycomputer.microsoft.com/dataset/io-lulc-annual-v02) · aperçus à environ 160 m | Classes observées de 2017 à 2023, indépendantes du score |

Toutes les cartes utilisent les [mailles de l’Atlas](ATLAS.md), soit environ
3,7 km du nord au sud, découpées sur le contour. Les données plus fines sont
agrégées. Les résultats décrivent des contrastes régionaux. Une décision à
la parcelle demanderait notamment des relevés locaux et un profil de sol
en profondeur. L’Atlas couvre des régions dans les deux hémisphères, dans
la limite de 6° par axe et de 23 000 mailles avant découpage.

**Soleil.** Le [flux mensuel descendant `srad`](https://www.climatologylab.org/terraclimate-variables.html)
est exprimé en W/m². Pour chaque saison, OrbitRisk calcule la moyenne pondérée
par le nombre de jours des mois, puis multiplie par 24/1 000 pour obtenir
des kWh/m²/j sur un plan horizontal. Un mois manquant invalide la saison.
La vigne utilise avril–octobre au Nord et octobre–avril au Sud. La pomme de
terre et la carotte utilisent avril–juillet et octobre–janvier respectivement
au Nord et au Sud. L’année affichée est celle du dernier mois. Les pluies
restent des cumuls sur l’année civile. Le calcul ignore l’ombre locale et
l’inclinaison de la surface. Il ne donne pas une durée d’ensoleillement.

**Sol.** Le [service WCS de l’ISRIC](https://docs.isric.org/globaldata/soilgrids/wcs.html)
fournit les cinq propriétés sur une grille régulière de 15 × 15 centres par
maille entière. Un même pixel source peut correspondre à plusieurs centres.
Les moyennes portent sur les centres du contour valides pour les cinq
propriétés. Le pH est mesuré dans l’eau, les fractions d’argile, de sable
et de limons sont des pourcentages massiques et le carbone organique est
une concentration en g/kg. La moyenne arithmétique des pH décrit la carte
des pH prédits. Elle ne modélise pas le mélange de plusieurs sols.

**Relief.** Les [tuiles publiques GLO-90](https://registry.opendata.aws/copernicus-dem/)
donnent l’altitude en mètres (EGM2008). La pente provient de gradients de
Horn sur 3 × 3 centres avec distances calculées sur l’ellipsoïde WGS84.
Le masque d’eau et les voisinages incomplets, notamment au bord des tuiles,
sont exclus. L’exposition donne la proportion de centres valides avec une
pente d’au moins 2° orientée vers l’équateur à ±60° près, soit au sud dans
l’hémisphère Nord et au nord dans l’hémisphère Sud. Les points plats restent
dans le dénominateur. Cet indicateur géométrique est à interpréter avec
prudence sous les tropiques.

**Couverture.** Chaque source fixe a son propre masque. Une maille requiert
au moins 10 centres valides et 70 % de couverture des centres intérieurs.
Une valeur absente reste vide. Les emprises du sol et du relief peuvent
différer au sein d’une même maille. Les couches fixes n’ont ni chronologie
ni variation annuelle.

## Calcul du score multicritère

Les intervalles de pH initiaux suivent les fiches FAO EcoCrop de la
[vigne](https://ecocrop.apps.fao.org/ecocrop/srv/en/dataSheet?id=2160),
de la [pomme de terre](https://ecocrop.apps.fao.org/ecocrop/srv/en/dataSheet?id=1971)
et de la [carotte](https://ecocrop.apps.fao.org/ecocrop/srv/en/dataSheet?id=871).
Les autres plages de site, les poids et les tolérances sont des hypothèses
d’exploration. Les profils ne sont pas calibrés sur des rendements.

| Critère | Vigne | Pomme de terre | Carotte | Poids | Écart hors plage donnant zéro |
| --- | --- | --- | --- | ---: | --- |
| [Climat](ATLAS.md#climat-et-profils) | Selon le profil | Selon le profil | Selon le profil | 60 | 4 °C et 400 mm selon le terme |
| pH | 5,5–7,5 | 5–6,2 | 5,8–6,8 | 15 | 1,5 |
| Argile | 10–35 % | 5–25 % | 5–20 % | 10 | 20 points |
| Pente | 0–12° | 0–5° | 0–5° | 5 | 15° |
| Rayonnement | 4–7 | 3–7 | 3–7 | 10 | 2 kWh/m²/j |
| Altitude | 0–800 m | 0–1 200 m | 0–1 200 m | 0 | 1 000 m |
| Exposition | 30–100 % | 30–100 % | 30–100 % | 0 | 30 points |

Le climat conserve le [score de la phase 20](ATLAS.md#climat-et-profils).
L’altitude et l’exposition sont facultatives pour limiter les doubles
comptages avec la température et le rayonnement. Le sable, les limons et le
carbone organique restent consultables séparément.

Pour les autres critères, la note vaut 100 dans l’intervalle cible. Elle
décroît ensuite linéairement jusqu’à zéro à la distance indiquée.

```text
distance = max(minimum − valeur, valeur − maximum, 0)
note = 100 × max(0, 1 − distance / tolérance)
score annuel = somme(poids × note) / somme(poids)
```

Un poids nul désactive un critère. Le climat ou le rayonnement doit rester
actif. Si un critère actif manque une seule année, la maille entière est
retirée du calcul régional pour conserver une surface constante. Les scores
annuels sont moyennés sur la fenêtre puis pondérés par la surface découpée
des mailles. Les points sont calculés avant toute moyenne des mesures.
À poids constants, les facteurs fixes affectent le niveau du score et la
surface retenue. Seuls le climat et le soleil peuvent faire varier le score
d’une même maille au fil du temps.

## Premier essai de sensibilité

Variations en points sur 100 entre 1981–1990 et 2016–2025, sur les mêmes
mailles pour les deux profils de vigne. Les modèles diffèrent ici par la
seule plage de température moyenne d’avril à octobre au Nord, d’octobre à
avril au Sud. Elle vaut 14–16 °C pour le pinot noir et 13–21 °C pour la vigne
à plage large. Les écarts sont calculés avant arrondi.

| Zone | Mailles complètes | Pinot noir | Vigne · plage large |
| --- | ---: | ---: | ---: |
| Bretagne | 2 991 | +2,17 | +1,04 |
| Gironde | 999 | −14,66 | −2,47 |
| Marne | 959 | −0,31 | +1,66 |
| Serra Gaúcha, rectangle d’essai | 908 | −0,51 | −1,01 |

En Gironde, le choix de la plage de température modifie fortement le
résultat. La différence entre deux fenêtres ne suffit pas à démontrer
une tendance, à expliquer la production ou à juger la qualité d’un vin.
Le rectangle brésilien correspond à [l’essai de la phase 20](ATLAS.md).
Les moyennes territoriales incluent les terres sans vigne, les forêts et
les zones bâties dès que les critères actifs sont renseignés.

## API et fichiers

- Le [démarrage et les routes](ATLAS.md#fichiers-et-démarrage) restent
  identiques. Pour enrichir une étude, envoyer `"site": true` à
  `POST /v2/atlas/job`. Par compatibilité, l’API conserve la valeur par
  défaut `false`. L’interface coche l’option pour une première étude.
- L’API renvoie les observations dans `layers.solar_long` et
  `layers.solar_short` par année et maille, puis les références et
  diagnostics dans `site.values` par maille. Les métadonnées des trois
  sources sont disponibles dans `site.soil`, `site.terrain` et `site.solar`.
  Un échec indépendant laisse les autres couches disponibles. Le score
  multicritère nécessite les trois sources. Une nouvelle tentative est
  possible depuis le rapport.
- Les caches locaux contiennent les extraits WCS, les tuiles DEM et leurs
  masques ainsi que les sous-grilles météo. Les services reçoivent les
  emprises ou identifiants de tuiles nécessaires à la collecte.
- Les exports CSV et GeoJSON incluent les valeurs fixes, les diagnostics
  `soil_coverage`, `soil_samples`, `terrain_coverage`, `terrain_samples` et
  les sources. Un export de score multicritère inclut les règles actives,
  les tolérances et les pondérations. Pour une carte fixe, le champ `value`
  remplace la série et les écarts. La géométrie complète figure dans le
  GeoJSON. Les réglages de l’interface se réinitialisent à la réouverture.

TerraClimate v1.1, Abatzoglou et coll. et SoilGrids 2.0, ISRIC, sont utilisés
sous [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Les calculs,
agrégations et cartes sont produits par OrbitRisk.

Relief — produced using Copernicus WorldDEM-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved
