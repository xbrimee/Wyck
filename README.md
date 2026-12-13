# Wyck

[![Tests](https://github.com/xbrimee/Wyck/actions/workflows/tests.yml/badge.svg)](https://github.com/xbrimee/Wyck/actions/workflows/tests.yml)

Un bot de trading pour tester des stratégies sur le Bitcoin, avec de l'argent fictif. Il les rejoue sur des années de cours réels (*backtest*), puis il les fait tourner sur les cours en direct (*paper trading*).

Il est écrit en Python, avec la bibliothèque standard seulement : aucune dépendance à installer, et tout le calcul est lisible dans le code.

## Pourquoi

On trouve partout des bots « qui gagnent à tous les coups ». Ce projet vérifie ce qu'il en est vraiment, avec un capital de 50 € et en appliquant trois règles :
- **Ne jamais regarder le futur.** La décision est prise à la clôture d'une journée et exécutée à l'ouverture de la suivante. Un test vérifie qu'aucune stratégie ne lit les cours de demain.
- **Payer ce qu'on paierait en vrai** : 0,1 % de frais par ordre, comme sur Binance, plus un petit glissement de prix.
- **Juger une stratégie sur des données qu'elle n'a jamais vues** (voir [Le piège de l'optimisation](#le-piège-de-loptimisation)).

## Résultats

Voici 50 € investis sur BTC/EUR du 3 janvier 2020 au 12 décembre 2026, frais compris, en bougies journalières :

![Valeur du portefeuille selon la stratégie](docs/compare.svg)

| Stratégie | Valeur finale | Par an | Pire baisse | Sharpe | Trades |
|---|---:|---:|---:|---:|---:|
| Cassure de canal (`breakout`) | 321 € | +30,7 % | −54,0 % | 0,90 | 36 |
| Croisement de moyennes (`sma`) | 311 € | +30,1 % | −45,7 % | 0,86 | 16 |
| Retour à la moyenne (`rsi`) | 39 € | −3,5 % | −56,7 % | 0,14 | 10 |
| **Acheter et attendre (`hold`)** | **336 €** | **+31,6 %** | **−73,6 %** | 0,77 | 0 |

**Ce qu'on en retient :**
- **Aucune stratégie ne gagne plus que d'acheter et attendre.**
- **Les stratégies de tendance (`sma` et `breakout`) réduisent fortement les pires baisses**, de −74 % à −46 % pour `sma`, pour un rendement presque égal. C'est leur vrai intérêt : un meilleur Sharpe, donc moins de risque pour le même gain.
- **Acheter quand « ça a trop baissé » (`rsi`) perd de l'argent** sur le Bitcoin.

Pour refaire ce tableau : `python -m wyck compare`. Les chiffres changent avec chaque nouvelle journée de cours.

## Le piège de l'optimisation

Pour la stratégie `sma`, on teste 19 réglages sur la période 2020 à 2024, puis on juge le meilleur sur 2024 à 2026, des données qu'il n'a jamais vues :

```
$ python -m wyck optimize --strategy sma
19 réglages testés sur l'entraînement (2020-01-03 → 2024-11-12).
Meilleur : sma(fast=5, slow=50)

                            rendement   par an  pire baisse  Sharpe
Entraînement (déjà vu)       +1404.0%   +74.7%       -49.3%    1.51
Test (jamais vu)                +6.3%    +3.0%       -29.3%    0.24
Achat simple, même test        -46.2%   -25.8%       -62.4%   -0.44
```

**Sur le passé qui a servi à le choisir, le réglage gagne +1 404 %. Sur la suite, il gagne +6 %.**

C'est exactement ainsi qu'on fabrique un bot « miracle » : on garde le meilleur réglage du passé et on montre seulement ce chiffre-là. La séparation entre entraînement et test est la seule façon honnête de juger une stratégie.

Sur cette période de test, la stratégie a quand même protégé le capital : +6 %, alors que le Bitcoin a perdu 46 %.

## Installation

Il faut Python 3.10 ou plus récent, sans aucune autre dépendance.

```bash
git clone https://github.com/xbrimee/Wyck.git
cd wyck
python -m wyck --help
```

Les cours viennent de l'API publique de Binance, sans compte ni clé. Ils sont gardés en cache dans `data/`.

## Utilisation

### Tester une stratégie sur le passé

```bash
python -m wyck backtest --strategy sma --param fast=20 --param slow=100
python -m wyck backtest --strategy breakout --symbol ETHEUR --start 2022-01-01 --svg eth.svg
python -m wyck compare --interval 4h --cash 1000
```

| Option | Rôle | Par défaut |
|---|---|---|
| `--symbol` | paire Binance (`BTCEUR`, `ETHEUR`, `BTCUSDT`…) | `BTCEUR` |
| `--interval` | durée d'une bougie : `1h`, `4h`, `1d` | `1d` |
| `--start` | début des données | `2020-01-01` |
| `--cash` | capital de départ | `50` |
| `--fee`, `--slippage` | frais par ordre et glissement de prix | `0.001`, `0.0005` |

### Faire tourner un portefeuille fictif en direct

```bash
python -m wyck paper init --strategy sma --param fast=20 --param slow=100 --cash 50
python -m wyck paper step      # une fois par jour : lit la dernière bougie et décide
python -m wyck paper status
```

Premier passage, le 13 décembre 2026 :

```
$ python -m wyck paper step
2026-12-12 00:00 UTC · BTCEUR clôture à 44 178.80
Signal : 0% investi · position déjà conforme
Valeur du portefeuille : 50.00
```

La moyenne courte est sous la longue (le Bitcoin baisse) : la stratégie reste en euros et attend.

Pour un passage automatique chaque jour, programmez `paper step` avec le Planificateur de tâches de Windows ou avec `cron`. Le portefeuille est enregistré dans `paper/etat.json`.

## Les stratégies

| Nom | Idée | Réglages |
|---|---|---|
| `hold` | Acheter au début et attendre : la référence à battre. | |
| `sma` | Investi quand la moyenne des `fast` derniers jours est au-dessus de celle des `slow` derniers jours (suivi de tendance). | `fast=20`, `slow=100` |
| `breakout` | Achète quand le cours dépasse son plus haut des `entry` derniers jours, revend sous son plus bas des `exit` derniers jours (canal de Donchian). | `entry=20`, `exit=10` |
| `rsi` | Achète quand le RSI passe sous `low` (« survendu »), revend au-dessus de `high`. | `period=14`, `low=30`, `high=70` |

Ajouter une stratégie revient à écrire une classe avec deux méthodes :

```python
class MaStrategie(Strategy):
    name = "ma-strategie"
    defaults = {"jours": 50}

    def prepare(self, candles):          # indicateurs calculés une fois, sans regarder le futur
        self.closes = [c.close for c in candles]
        self.moyenne = ind.sma(self.closes, int(self.params["jours"]))

    def target(self, i):                 # part du capital à investir après la clôture du jour i
        if self.moyenne[i] is None:
            return None                  # pas encore assez d'historique : on ne change rien
        return 1.0 if self.closes[i] > self.moyenne[i] else 0.0
```

## Comment c'est construit

```
wyck/
├── data.py         cours Binance (pagination, bougies clôturées uniquement, cache CSV)
├── indicators.py   SMA, EMA, RSI de Wilder, plus haut et plus bas glissants en O(n)
├── strategies.py   les stratégies, avec une seule question : quelle part investir ?
├── backtest.py     le moteur, bougie par bougie, et le portefeuille simulé (frais, glissement, trades)
├── metrics.py      rendement, rendement annualisé, pire baisse, Sharpe, taux de réussite
├── optimize.py     recherche de réglages avec une période de test séparée
├── paper.py        paper trading sur les cours en direct, état en JSON
├── report.py       graphique SVG écrit à la main
└── cli.py          la ligne de commande
```

Le backtest et le paper trading utilisent **le même portefeuille simulé** (`Portfolio`) : un ordre coûte exactement pareil dans les deux.

## Tests

45 tests, avec `unittest` de la bibliothèque standard :
- **Pas de regard vers le futur** : on change les cours après le jour *i*, et on vérifie que les décisions jusqu'au jour *i* restent identiques, pour toutes les stratégies.
- **Exécution au bon prix**, à l'ouverture suivante, avec le calcul exact des frais et du glissement.
- **Indicateurs comparés à des valeurs calculées à la main**, et les fenêtres glissantes comparées à un calcul naïf.
- **Pagination de l'API** et bougie en cours ignorée, avec une fausse API Binance.
- **Cycle complet de paper trading.**

```bash
python -m unittest discover -s tests -v
```

Ils tournent sur GitHub Actions à chaque push, sous Python 3.10, 3.12 et 3.13.

## Avertissement

Ce projet sert à apprendre et à tester des idées. Ce n'est pas un conseil en investissement. Les performances passées ne disent rien des performances futures, et la section sur l'optimisation montre à quel point elles peuvent tromper.

## Licence

MIT
