#### Heroic Games Launcher Rating Organizer

A small tool to extract your game libraries from **Heroic Games Launcher** (Epic, GOG, Amazon), fetch ratings from RAWG or Steam, and automatically organize your games into categories.

## Motivation

I really like **Heroic Games Launcher** to have all the shops in one place but trying to find a game in a 1000+ Library (mostly all free games from Amazon/Epic and GOG) is a real pita.

The script uses game ratings to create sortable categories in **Heroic Games Launcher**.

![Preview](images/preview.png)

---

## Requirements

* Linux
* Python 3
* `requests`
* `dotenv`

Install dependencies:

```bash
pip install requests dotenv
```

---

## API Setup

For RAWG ratings, get a free API key from https://rawg.io/apidocs. Steam mode requires no API key.

Place in .env:
```bash
API_KEY=your_key_here
```

---

## Usage

```bash
chmod +x build_heroic_category.py
./build_heroic_category.py
./build_heroic_category.py --steam
```

The script uses RAWG when `API_KEY` is set. Pass `--steam` to use Steam even with a key configured. With no key, Steam is selected automatically.

Example output:
```
./build_heroic_category.py
GOG games: 250
Epic games: 451
Amazon games: 536
Total: 1237 - 62(duplicates) = 1175

Skipping: KillingFloor2Beta [no aliase set]
Skipping: Observer: July 11 – 17 [no aliase set]
Skipping: Quake II (Original) [no aliase set]

Total games: 1165 + 10(skipped) = 1175

Heroic categories updated
```


The script looks up missing ratings with the selected provider and appends matches to **rated_games.csv**. Both providers use the same columns. The `rawg` column holds the matched title in either mode, and existing rows are reused when switching providers. Each provider keeps its own scoring formula, so a shared file can contain scores from both formulas.

```
heroic,rawg,rating,ratings_count,score
KillingFloor2Beta,Killing Floor 2,3.53,815,11.426736413109964
Observer: July 11 – 17,Observer,0.0,1,0.0
Quake II (Original),Quake II,4.17,410,12.259175785079602
```


Games with **min_score < 0.4** will be placed in **alias_games.csv**.
Use an alias in **alias_games.csv** to override a game's search name for either provider.

If you want to hide a game write ignor in the alilas field:

```
heroic,alias
Galaxy Common Redistributables,ignore
KillingFloor2Beta,Killing Floor 2
Observer: July 11 – 17,Observer
Quake II (Original),Quake II
```


# Params
Minimum score required to automatically match game. (default 0.4)
--min_score 0.8

This will list all games with scores < 1.0:
--check_scores 1.0

* Lower scores tend to contain false positives.

```
./build_heroic_category.py --check_scores 1

Showing all rated games with a score < 1.0
{
    "0.44": [
        "Warhammer Skulls 2023 - Free Game + Digitial Goodie Pack <<< - >>> Warhammer Skulls Digital Goodie Pack"
    ],
    "0.5": [
        "Puzzle Pack 1 <<< - >>> 1 Percent - 1% Puzzle",
        "Puzzle Pack 2 <<< - >>> Puzzle Agent 2",
        "Spirits of Mystery: Whisper of the Past <<< - >>> Spirits of Mystery: Kingdom",
        "Wallace & Gromit: The Bogey Man <<< - >>> Bogey Man"
    ]
}
```

---

## Categories

RAWG mode groups games on a 0–5 scale. Steam mode groups them on a 0–10 scale. Example RAWG buckets:

* 5.0 – 4.5
* 4.4 – 4.0
* 3.9 – 3.5
* 3.4 – 3.0
* below 3.0

These are written directly into:

```
~/.config/heroic/store/config.json
```

---

## Notes

* **!! This will override all previous manualy made categories !!**
* RAWG search is fuzzy → some mismatches may occur
* Normalization helps reduce false positives
* Re-running scripts will **only fetch missing ratings**

