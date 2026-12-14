# Wyck

[![Tests](https://github.com/xbrimee/Wyck/actions/workflows/tests.yml/badge.svg)](https://github.com/xbrimee/Wyck/actions/workflows/tests.yml)

Un bot de trading crypto en argent fictif, qui ne croit aucun backtest sur parole, pas même les siens.

Chaque jour, il choisit quelles cryptos détenir parmi quinze, et dans quelles proportions. Il t'envoie ensuite un résumé en français sur ton téléphone et met à jour un tableau de bord. Avant de lui faire confiance, un labo vérifie que ses résultats passés ne viennent pas du hasard ou d'un réglage trop bien choisi.

Il est écrit en Python, avec la bibliothèque standard seulement : rien à installer, et chaque calcul est lisible dans le code.

## Ce que fait le bot

Chaque jour, à la clôture (00:00 UTC), il applique les méthodes les mieux étayées par la recherche sur les cryptos :

1. **Suivre la tendance** sur quatre horizons (20, 60, 120 et 240 jours). Une crypto qui monte sur la plupart d'entre eux devient candidate.
2. **Garder les plus fortes**. Il retient les 5 meilleures tendances, corrigées du risque.
3. **Doser selon le risque**. Une crypto deux fois plus agitée reçoit deux fois moins de poids, et l'ensemble vise une volatilité fixe (40 % par an en mode « équilibré »). Aucune crypto ne dépasse 35 % du portefeuille.
4. **Rester en cash** quand rien ne monte. C'est ce qui limite les grosses chutes.
5. **Se réentraîner tous les 6 mois**, en choisissant ses réglages sur le passé seul, exactement comme dans le labo.

Les cryptos suivies sont BTC, ETH, BNB, XRP, ADA, LTC, LINK, DOGE, TRX, BCH, XLM, ETC, SOL, AVAX et DOT, contre USDT sur Binance. Chacune n'entre dans les calculs qu'à partir de sa date de cotation.

## Résultats

Voici ce qu'aurait donné le bot de septembre 2019 à décembre 2026, en ne choisissant ses réglages qu'avec les données disponibles à chaque date (*walk-forward*). Les frais (0,1 %) et le glissement de prix (0,05 %) sont comptés à chaque ordre. Départ 1 000 USDT, échelle logarithmique :

![Valeur du portefeuille hors échantillon](docs/lab.svg)

| | Valeur finale | Par an | Pire baisse | Sharpe |
|---|---:|---:|---:|---:|
| **Wyck** (risque équilibré) | **14 477 $** | **+44,4 %** | **−54,1 %** | **1,11** |
| Bitcoin acheté et gardé | 4 578 $ | +23,3 % | −76,6 % | 0,65 |
| Les 15 cryptos à parts égales | 15 244 $ | +45,5 % | −77,9 % | 0,88 |

**Ce qu'on en retient :**
- **Le bot gagne autant qu'un panier de cryptos, avec des chutes bien moins profondes** : −54 % au pire, contre −78 %. Le ratio de Sharpe (le gain par unité de risque) passe de 0,65 pour le Bitcoin à 1,11.
- **Il ne fait pas de miracle.** Une baisse de plus de moitié a bien eu lieu, et elle peut se reproduire.
- **Les frais comptent.** Le bot échange environ 41 fois son capital par an. Avec des frais trois fois plus élevés, le Sharpe tombe à 0,78.

Trois niveaux de risque sont proposés. Ils jouent sur la volatilité visée, jamais sur les signaux :

| Risque | Volatilité visée | Par an | Pire baisse | Sharpe |
|---|---:|---:|---:|---:|
| `prudent` | 25 % | +31,6 % | −41,6 % | 1,15 |
| `equilibre` | 40 % | +44,4 % | −54,1 % | 1,11 |
| `offensif` | 60 % | +54,1 % | −67,1 % | 1,07 |

## Le labo : comment on sait qu'on ne se ment pas

En testant assez de réglages, on finit toujours par en trouver un qui aurait gagné sur le passé. C'est ainsi que naissent les bots « miracle ». Le labo (`python -m wyck lab`) soumet le bot à quatre épreuves tirées de la recherche :

```
Est-ce du hasard ?
  Sharpe dégonflé       0.99   (proba de battre le meilleur des 12 essais au hasard, seuil Sharpe 0.20)
  Surapprentissage PBO  0.01   (0 = aucun, 0.5 = pile ou face)
  Sharpe, 90 % des cas  0.31 à 1.88
  Par an, 90 % des cas  +4% à +98%
  Pire baisse probable  -56% (jusqu'à -79%)
  Bat hold-btc          94% des histoires rejouées
  Bat equal-weight      87% des histoires rejouées
```

- **Le walk-forward.** Tous les 6 mois, le bot choisit ses réglages parmi 12 combinaisons, en ne regardant que le passé. Il les applique ensuite sur les 6 mois suivants. Toutes les performances ci-dessus viennent de ces périodes jamais vues.
- **Le Sharpe dégonflé** (Bailey et López de Prado, 2014). Il calcule le meilleur Sharpe qu'on obtiendrait par pur hasard en essayant 12 réglages, puis la probabilité que le vrai Sharpe du bot dépasse ce seuil. Ici, 99 %.
- **La probabilité de surapprentissage, ou PBO** (Bailey, Borwein, López de Prado et Zhu, 2017). L'historique est coupé en 16 morceaux. On essaie ensuite les 12 870 façons d'en garder la moitié pour choisir et l'autre moitié pour juger, et on compte combien de fois le meilleur réglage finit dans la moitié basse. Ici, 1 % des cas.
- **Le bootstrap par blocs** (Politis et Romano, 1994). L'histoire est rejouée 1 000 fois dans un ordre différent, en gardant les séries de jours consécutifs. On obtient une fourchette plutôt qu'un chiffre unique. Le bot bat le Bitcoin dans 94 % de ces histoires.

### Ce que le labo a fait écarter

- **Décider une fois par semaine plutôt que chaque jour.** Trois fois moins d'ordres et un Sharpe semblable, mais pour 1 000 $ au départ, le même bot finissait entre 22 433 $ et 43 382 $ selon le jour de la semaine choisi. Un résultat qui dépend autant du hasard ne prouve rien : le bot décide chaque jour, et le même calcul donne toujours le même résultat.
- **Faire la moyenne des 12 réglages** au lieu d'en choisir un. Le Sharpe était moins bon à tous les niveaux de risque (0,83 à 0,96, contre 1,07 à 1,15).
- **Un bug trouvé grâce aux références.** Le bot ignorait les petits écarts de poids pour économiser des frais, mais ce filtre bloquait aussi les *entrées* sous le seuil. Le panier de référence restait alors en cash. Le résultat incohérent du labo l'a révélé, et un test le surveille désormais.

## Le résumé du jour

```
$ python -m wyck bot run
Dimanche 13 décembre 2026 · argent fictif

Portefeuille : 50,00 $, soit +0,0 % depuis le départ (50,00 $). Le BTC seul : +0,0 %.
Aucun ordre : le bot reste en cash tant qu'aucune crypto n'est en hausse.

Positions :
  cash  100 %  en attente, à l'abri des baisses

Marché baissier : aucune des 15 cryptos n'est en tendance haussière.
Risque : volatilité estimée 0 % par an, recul depuis le sommet +0,0 %.
Réglages : trend(20/60/120/240, vol=40%, max=35%, top=5) · prochain réentraînement le dimanche 13 juin 2027.
```

Le même texte arrive en notification sur le téléphone, et le tableau de bord HTML montre la courbe face au Bitcoin, les positions, les ordres et la tendance de chaque crypto.

Le bot a aussi été rejoué jour par jour sur les 300 derniers jours, sans jamais voir le lendemain, avec 50 $ et le minimum de 5 USDT par ordre de Binance. Il finit à −25,6 %, contre −29,5 % pour le Bitcoin seul. C'était une mauvaise période pour les cryptos, et le bot n'a fait que la traverser un peu mieux.

## Le faire tourner chaque jour, gratuitement

Le workflow [`bot.yml`](.github/workflows/bot.yml) lance le bot sur GitHub Actions tous les jours à 00:17 UTC. L'état et le tableau de bord sont enregistrés sur une branche `bot` à part : `main` n'est jamais modifiée.

1. **Les notifications.** Installe l'application [ntfy](https://ntfy.sh) et abonne-toi à un sujet au nom long et imprévisible : il fait office de mot de passe. Dans le dépôt, va dans *Settings → Secrets and variables → Actions* et ajoute le secret `WYCK_NTFY_TOPIC` avec ce nom. Pour Discord, ajoute plutôt `WYCK_DISCORD_WEBHOOK`.
2. **Le tableau de bord.** Dans *Settings → Pages*, choisis la branche `bot`, dossier racine. La notification ouvre cette page.
3. **Le premier lancement.** Dans *Actions → bot → Run workflow*. Le bot démarre avec 50 USDT fictifs.

Binance refuse les serveurs situés aux États-Unis, ce qui inclut GitHub Actions. Le bot passe alors automatiquement par `data-api.binance.vision`, le miroir officiel de ses données publiques. Autre point : GitHub suspend les tâches planifiées d'un dépôt resté 60 jours sans activité. Il suffit alors de les réactiver dans l'onglet *Actions*.

## En local

Il faut Python 3.10 ou plus récent, sans aucune autre dépendance.

```bash
git clone https://github.com/xbrimee/Wyck.git
cd Wyck
python -m wyck lab --svg docs/lab.svg          # le jugement complet (environ 40 s)
python -m wyck lab --risk prudent

python -m wyck bot init --cash 50 --risk equilibre
python -m wyck bot run --html bot/index.html   # une fois par jour, après 00:00 UTC
python -m wyck bot status
```

Relancer `bot run` le même jour ne fait rien. Pour les notifications en local, définis `WYCK_NTFY_TOPIC` puis ajoute `--notify`. Les cours sont gardés en cache dans `data/` (première fois : environ une minute).

## Premiers essais : une seule crypto

Les commandes de la première version restent disponibles. Elles testent une stratégie simple sur une seule paire : `backtest`, `compare`, `optimize` et `paper`.

```bash
python -m wyck compare --symbol BTCEUR --svg docs/compare.svg
python -m wyck optimize --strategy sma
```

Elles ont donné la leçon qui a mené au labo. Le meilleur des 19 réglages d'une moyenne mobile gagnait +1 404 % sur la période qui avait servi à le choisir, mais seulement +6 % sur la suite. Montrer le premier chiffre et taire le second : c'est la recette des bots « miracle ».

![Stratégies simples sur BTC/EUR](docs/compare.svg)

## Comment c'est construit

```
wyck/
├── data.py         cours Binance : pagination, bougies clôturées seulement, cache CSV, miroir
├── universe.py     les 15 cryptos alignées sur un même calendrier
├── models.py       le modèle de tendance : signaux, volatilités, covariances glissantes
├── engine.py       le portefeuille multi-cryptos : ordres, frais, minimum Binance, simulation
├── validation.py   walk-forward, Sharpe dégonflé, PBO, bootstrap
├── lab.py          le rapport du labo et son graphique
├── bot.py          le bot quotidien et son fichier d'état
├── brief.py        le résumé en français
├── notify.py       les notifications ntfy et Discord
├── dashboard.py    le tableau de bord HTML
├── report.py       les graphiques SVG, écrits à la main
├── cli.py          la ligne de commande
└── (v1) indicators.py, strategies.py, backtest.py, metrics.py, optimize.py, paper.py
```

Le bot en direct appelle **exactement le même modèle et le même portefeuille** que le labo. Un test vérifie que sa décision est identique à celle du backtest sur les mêmes données.

## Tests

92 tests, avec `unittest` de la bibliothèque standard, en 3 secondes. Ils vérifient notamment que :
- **le futur n'est jamais lu.** On bouleverse les cours après le jour *t*, et les décisions jusqu'à *t* restent identiques, pour le modèle comme pour le choix des réglages du walk-forward ;
- **le portefeuille calcule juste** : frais, glissement, minimum de 5 USDT, ventes avant achats, entrées qui passent malgré la bande ;
- **les statistiques se comportent comme prévu.** Un vrai avantage donne une PBO proche de 0, du pur hasard une PBO élevée, et le Sharpe probabiliste vaut 0,5 quand le seuil est égal au Sharpe ;
- **le bot ne repasse pas deux fois le même jour**, ne se réentraîne qu'au bout de 6 mois et garde un état JSON valide ;
- **le réseau est simulé de bout en bout**, avec une fausse API Binance, un faux ntfy et un faux Discord.

```bash
python -m unittest discover -s tests -v
```

Ils tournent sur GitHub Actions à chaque push, sous Python 3.10, 3.12 et 3.13.

## Sources

- Moskowitz, Ooi et Pedersen (2012), *Time series momentum*, Journal of Financial Economics.
- Liu, Tsyvinski et Wu (2022), *Common risk factors in cryptocurrency*, Journal of Finance.
- Moreira et Muir (2017), *Volatility-managed portfolios*, Journal of Finance.
- Bailey et López de Prado (2014), *The deflated Sharpe ratio*, Journal of Portfolio Management.
- Bailey, Borwein, López de Prado et Zhu (2017), *The probability of backtest overfitting*, Journal of Computational Finance.
- Politis et Romano (1994), *The stationary bootstrap*, Journal of the American Statistical Association.

## Limites

- **Le biais du survivant.** Les 15 cryptos sont celles qui comptent encore aujourd'hui. Une crypto qui s'est effondrée entre-temps n'y figure pas, ce qui embellit le passé, surtout pour le panier de référence.
- **Le passé ne se répète pas.** Le labo montre que l'avantage n'est probablement pas dû au hasard *sur cette période*. Il ne promet rien pour la suite.
- **Les petits montants.** Avec 50 $, le minimum de 5 USDT par ordre empêche certains ajustements. Le bot le simule, mais ses résultats s'écartent un peu de ceux du labo, calculés sur 1 000 $.

## Avertissement

Ce projet sert à apprendre et à tester des idées en argent fictif. Ce n'est pas un conseil en investissement.

## Licence

MIT
