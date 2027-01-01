# Phases 54 et 55 — Que s’est-il passé sur le même terrain ?

[Comparer deux mois de mai à Pézenas](http://127.0.0.1:8000/map/?view=observatoire&tab=parcelles&crop=wine&zone=34&year=2025&parcel=3846518).
Sur les 889 mêmes pixels de vigne de la parcelle 3846518, le NDVI moyen
passe de **0,652 le 11 mai 2024 à 0,456 le 1er mai 2025**. La baisse de 0,196
mérite une vérification. La seconde image est prise dix jours plus tôt dans
le mois. Un décalage de développement de la végétation peut à lui seul
modifier l’indice. Ces mesures ne déterminent ni la cause ni le rendement.

[Suivre la parcelle 2973043 à Villars](http://127.0.0.1:8000/map/?view=observatoire&tab=parcelles&crop=wheat&zone=28&year=2025&parcel=2973043).
Sur son emprise de 3 047 pixels, la pomme de terre couvre 78,5 % des centres
en 2024 et le blé tendre 100 % en 2025, d’après les masques de déclaration.
La culture dominante change. Le 17 mai 2024, seuls 1 896 pixels étaient
exploitables. La rotation est lisible dans les déclarations, même lorsque
le NDVI est trop incomplet.

## Phase 54 — Conserver une emprise fixe

Les [images de la phase 26](PARCEL_SCENES.md) couvrent 30 fenêtres pilotes
de 2,56 km de côté, chaque mois de mai de 2018 à 2025. Les 240 extraits
Sentinel‑2 L2A sont associés aux masques annuels du registre parcellaire
graphique (RPG, IGN / ASP). Un code département repère un seul carré
pilote. Le nom de la commune correspond au centre du carré.

L’identifiant RPG appartient à une campagne. On fige donc **1 854 emprises
de la campagne 2025** et on y lit les mesures des huit années. Les cultures
sélectionnables désignent cette seule campagne de référence. Une parcelle
classée en blé en 2025 peut avoir porté du maïs les années précédentes.
L’emprise ne suit ni le propriétaire ni les limites juridiques de la parcelle.
Le choix de 2025 rend cette étude rétrospective. Il exclut notamment les
emprises qui ne portaient aucune des cinq cultures cette année-là.

Les contours RPG sont reprojetés sur la grille UTM à 10 m. Un retrait
intérieur de 10 m réduit les effets de bord. On découpe ensuite à la limite du
carré et on écarte les centres ambigus. La surface intérieure suivie en hectares
vaut le nombre de centres multiplié par 0,01. Elle peut représenter une partie
seulement du champ. Les identifiants de pixels proviennent des géométries
d’origine. Les tracés SVG simplifiés servent uniquement à l’affichage.
Projection et transformation affine doivent rester identiques sur les huit
dates pour que les colonnes de pixels soient comparables.

Chaque année, la **culture dominante** doit couvrir au moins 70 % des centres
de cette emprise avec son masque annuel, indépendamment des nuages. Le blé
regroupe BTH et BTP, la vigne VRC, le maïs MIS, la pomme de terre PTC et la
carotte CAR. Une culture non suivie, une emprise partagée ou une parcelle
redécoupée peuvent laisser la dominante inconnue. Une case vide ne signifie
pas une disparition de la végétation. Les codes MIS et VRC ne permettent pas
de connaître avec certitude la destination de la récolte.

Le NDVI annuel de l’emprise regroupe tous les pixels optiquement exploitables,
toutes cultures confondues. Il faut au moins 25 pixels et 70 % de couverture.
La grille compacte de la phase 26 conserve le NDVI arrondi au centième par
pixel, après contrôle des réflectances et sélection des classes SCL 4, 5 et 6.
Une moyenne peut donc différer légèrement du calcul original réalisé avant
arrondi. Chaque moyenne est locale à la parcelle. La qualité globale du carré
n’écarte pas une emprise entièrement dégagée.

## Phase 55 — Détecter les changements sans confondre deux cultures

Chaque année, on compare les deux mois de mai consécutifs, sans franchir une
année manquante. Les critères s’appliquent dans cet ordre.

1. `initial` marque le début de la série en 2018. Une emprise de moins de
   25 pixels, environ 0,25 ha, reste affichée mais toute comparaison est
   marquée `unavailable`.
2. `unknown` indique une dominante inconnue en N−1 ou en N.
3. `rotation` signale deux dominantes différentes parmi les cultures suivies.
   Ce constat est fondé sur les déclarations. Il ne prouve aucun changement
   permanent d’usage du sol. L’écart optique reste vide.
4. Si les deux dominantes correspondent, on conserve **les mêmes centres
   clairs dans les deux images et couverts par cette culture les deux années**.
   Le nombre de jours entre les deux positions dans le mois ne doit pas
   dépasser 10. Les centres communs doivent être au moins 25 et représenter
   au moins 70 % de l’emprise. Sinon le résultat est `unavailable`.
5. On calcule les deux moyennes sur ces centres communs puis la différence
   N moins N−1. `drop` signale une baisse d’au moins 0,15 de NDVI, `rise`
   une hausse d’au moins 0,15. `stable` regroupe les autres écarts.
   Les seuils s’appliquent avant arrondi des moyennes. Ils constituent des
   choix exploratoires et ne sont pas un test de significativité statistique.

[À Pont-sur-Vanne](http://127.0.0.1:8000/map/?view=observatoire&tab=parcelles&crop=maize&zone=89&year=2025&parcel=9800892),
sur une même emprise de 1 111 pixels, les moyennes annuelles du 9 mai 2024
et du 1er mai 2025 sont 0,474 et 0,196. Sur les **804 centres communs**
en maïs et exploitables les deux années, elles valent 0,410 et 0,201.
L’écart retenu est donc de −0,209. Une soustraction des moyennes annuelles
serait biaisée par la différence de couverture.

## Bilan de l’édition intégrée

| Culture en 2025 | Emprises | Dominante différente | NDVI comparable | Baisses | Hausses | Écarts plus faibles |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Vigne | 972 | 6 | 1 814 | 222 | 320 | 1 272 |
| Blé tendre | 501 | 421 | 96 | 8 | 7 | 81 |
| Maïs | 309 | 343 | 243 | 23 | 13 | 207 |
| Pomme de terre | 67 | 101 | 10 | 0 | 2 | 8 |
| Carotte | 5 | 3 | 0 | 0 | 0 | 0 |
| **Total** | **1 854** | **874** | **2 163** | **253** | **342** | **1 568** |

Les 14 832 lignes incluent les 1 854 premières observations. Sur les 12 978
paires annuelles, 5 016 n’ont pas deux dominantes identifiables, 2 499
concernent des emprises trop petites, 2 270 des dates trop éloignées et 156
un nombre insuffisant de centres communs. Les 874 changements de dominante
et les 2 163 comparaisons de NDVI complètent le bilan. Plusieurs changements
peuvent concerner la même emprise. Le nombre de paires ne représente ni un
nombre de champs distincts ni un recensement régional.

## Vérification et export

Le paquet contient les grilles d’identifiants de 2025 dans
`parcel_change.zip` et les NDVI et masques dans `parcel_scenes.zip`.
Le contrôle suivant recalcule les comparaisons hors ligne et les confronte
à l’édition intégrée.

```sh
python -m orbitrisk.catalog.parcel_change_build --verify
python -m pytest -q tests/unit/test_parcel_change.py
```

Si le cache local de la phase 26 est présent, on peut aussi reconstruire
les grilles d’identifiants depuis les contours bruts avec
`python -m orbitrisk.catalog.parcel_change_build --rpg data/cache/parcel-scenes --verify`.
Sans `--verify`, la commande remplace l’archive à la fin du calcul.

L’API locale authentifiée expose `GET /v2/observatory/parcels/{crop}` et
`GET /v2/observatory/parcels/{crop}/export`. Les ZIP par culture contiennent
les tables `observations.csv`, `changes.csv`, `annual.csv`, les sources et les
empreintes de contrôle. Dans chaque GeoTIFF à 17 bandes, la première bande
donne le numéro local `field` de la parcelle de référence. Les huit paires
suivantes donnent le NDVI et le masque de culture de chaque campagne. Le
guide `LIRE.txt` précise l’échelle et les valeurs manquantes.
