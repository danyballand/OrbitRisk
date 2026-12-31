# Comparer huit climats sur vingt ans

Importe [world.csv](world.csv) dans OrbitRisk. Choisis Bordeaux sur 2001–2010
comme référence et compare les sept autres points sur 2011–2020. Les deux
indicateurs portent sur des années civiles complètes. Deux climats peuvent
avoir des moyennes annuelles proches et des saisons opposées.

Les villes repèrent les coordonnées demandées. Chaque valeur décrit une
maille de la [réanalyse MERRA-2](https://power.larc.nasa.gov/docs/methodology/data/sources_meteorology/)
de la NASA, d’environ [0,5° × 0,625°](https://power.larc.nasa.gov/docs/services/).
Le relief et le littoral peuvent accentuer l’écart avec une station locale.
Une comparaison viticole demanderait aussi de tenir compte du calendrier de
la vigne dans chaque hémisphère.

## Source et reproduction

NASA Prediction Of Worldwide Energy Resources (POWER), [API quotidienne](https://power.larc.nasa.gov/docs/services/api/temporal/daily/)
v2.10.6 consultée le 31 décembre 2026. La [fiche de la NASA](https://registry.opendata.aws/nasa-power/)
indique la licence [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
OrbitRisk a sélectionné huit points, agrégé les valeurs par année et arrondi
les résultats à deux décimales.

1. Pour chaque paire unique `lat`, `lon` du CSV, interroger une fois l’API,
   en série, en remplaçant les coordonnées dans cet [exemple pour Bordeaux](https://power.larc.nasa.gov/api/temporal/daily/point?parameters=T2M,PRECTOTCORR&community=AG&longitude=-0.58&latitude=44.84&start=20010101&end=20201231&format=JSON&time-standard=UTC).
2. Dans `properties.parameter`, vérifier les 7 305 dates UTC du 1ᵉʳ janvier 2001
   au 31 décembre 2020 pour chaque variable. Aucune valeur manquante ou égale
   à `header.fill_value` n’a été retenue. Les huit séries sont complètes.
3. Pour chaque année, calculer `temp` avec la moyenne des températures
   journalières à 2 m (`T2M`, °C) et `pluie` avec la somme des précipitations
   corrigées (`PRECTOTCORR`, mm/jour). Le cumul inclut toutes les formes
   de précipitations. Utiliser les 365 ou 366 jours de l’année.
4. Conserver l’ordre des points, puis des années croissantes. Écrire les
   160 lignes en UTF-8 avec virgules et fins de ligne LF. L’empreinte SHA-256
   du fichier est `f130cd9d896c5dc32b38f28b50c745129d2840e8dc8f5402daeb945f7dfd6ee5`.
