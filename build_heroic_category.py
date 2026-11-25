#!/usr/bin/env python3

from pathlib import Path
import json
import csv
import argparse
import re
import urllib.parse
import os
import requests
import math
import unicodedata
from dotenv import load_dotenv

load_dotenv()

# Ouptup files
RATED_GAMES = "rated_games.csv"
ALIAS_GAMES = "alias_games.csv"

# RAWG API settings
API_KEY = os.getenv("API_KEY", "").strip()
API_PAGE_SIZE = 10
API_URL = f"https://api.rawg.io/api/games?ordering=ratings_count&page_size={API_PAGE_SIZE}&key={API_KEY}&search="
STEAM_API_URL = "https://store.steampowered.com/api/storesearch/?l=english&cc=US&term="
STEAM_RATINGS_URL = "https://store.steampowered.com/appreviews/%appid%?json=1"

# Params
parser = argparse.ArgumentParser()
parser.add_argument("--min_score", type=float, default=0.4)
parser.add_argument("--check_scores", type=float)
parser.add_argument(
    "--steam",
    action="store_true",
    help="Use Steam for missing ratings (also the default without a RAWG API key)",
)

args = parser.parse_args()
USE_STEAM = args.steam or not API_KEY

# Config paths
BASE = Path.home() / ".config/heroic"
CONFIG_PATH = BASE / "store/config.json"

GOG_PATH = BASE / "store_cache/"
GOG_PATTERN = "gog_library.json"

AMAZON_PATH = BASE / "store_cache/"
AMAZON_PATTERN = "nile_library.json"

EPIC_PATH = BASE / "legendaryConfig/legendary/metadata/"
EPIC_PATTERN = "*.json"


def main():
    games = {}
    count = 0
    total = 0

    if args.check_scores:
        check_scores(args.check_scores)
        return

    print(f"Using {'Steam' if USE_STEAM else 'RAWG'} for ratings.")

    games, count = get_games(
        games, GOG_PATH, GOG_PATTERN, "games", "gog", "title", "app_name"
    )
    print(f"GOG games: {count}")
    total += count

    games, count = get_games(
        games, EPIC_PATH, EPIC_PATTERN, "glob", "legendary", "app_title", "app_name"
    )
    print(f"Epic games: {count}")
    total += count

    games, count = get_games(
        games, AMAZON_PATH, AMAZON_PATTERN, "library", "nile", "title", "app_name"
    )
    print(f"Amazon games: {count}")
    total += count

    dups = 0
    for game, value in games.items():
        if len(value) > 1:
            dups += len(value) - 1

    print(f"Total: {total} - {dups}(duplicates) = {total - dups}\n")

    skipped = check_missing(games)

    categories = build_categories(games, skipped)
    if categories is not None:
        update_categories(categories)


def get_games(games, path, pattern, root_key, postfix, name_field, app_field):
    count = 0

    def entry(data):
        nonlocal count
        nonlocal games
        name = data.get(name_field)
        app = data.get(app_field)

        if name and app:
            games.setdefault(name, []).append(f"{app}_{postfix}")
            count += 1

    for file in Path(path).glob(pattern):
        with open(file, encoding="utf-8") as f:
            data = json.load(f)

            if root_key == "glob":
                entry(data)
            else:
                for g in data.get(root_key, []):
                    entry(g)

    return games, count


def check_scores(threshold):
    if not os.path.exists(RATED_GAMES):
        return

    with open(RATED_GAMES, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)

        aliases = load_aliases()
        scores = {}
        for row in reader:
            name = row.get("heroic", "").strip()
            rawg = row.get("rawg", "").strip()

            if name in aliases:
                name = aliases[name]

            norm_name = normalize(name)
            norm_rawg = normalize(rawg)

            if norm_name != norm_rawg:
                score = similarity(norm_name, norm_rawg)

                if score < threshold:
                    scores.setdefault(score, []).append(name + " <<< - >>> " + rawg)

        print(f"\nShowing all rated games with a score < {args.check_scores}")
        print(json.dumps(scores, indent=4, sort_keys=True))


def normalize(s):
    s = "".join(c for c in s if unicodedata.category(c)[0] != "S")
    s = unicodedata.normalize("NFKD", s)
    s = s.encode("ascii", "ignore").decode()
    s = s.lower()
    s = re.sub(r"[^a-z0-9]", " ", s)
    s = re.sub(r"\s+", " ", s)
    s = re.sub(
        r"\s+\b(game of the year|\w+)?\s+(?:plus\s+|)edition\b(?:\s+Pack|)", "", s
    )
    s = re.sub(r"\s+\bs\b", "s", s)
    s = re.sub(r"\s+\b(?:ce|directors cut|the|a|and)\b", "", s)
    return roman_to_int(s).strip()


def int_to_roman(n):
    values = [1000, 900, 500, 400, 100, 90, 50, 40, 10, 9, 5, 4, 1]
    symbols = ["M", "CM", "D", "CD", "C", "XC", "L", "XL", "X", "IX", "V", "IV", "I"]
    data = list(zip(values, symbols))

    roman = ""
    for val, sym in data:
        while n >= val:
            roman += sym
            n -= val
    return roman


def roman_to_int(s):
    roman_map = {int_to_roman(i): i for i in range(1, 20)}
    parts = s.split(" ")

    for i, part in enumerate(parts):
        if part.upper() in roman_map:
            parts[i] = str(roman_map[part.upper()])

    return " ".join(parts)


def similarity(a, b):
    a_words = set(a.split())
    b_words = set(b.split())

    if not a_words or not b_words:
        return 0

    score = len(a_words & b_words) / len(a_words | b_words)

    if a.startswith(b) or b.startswith(a):
        score += 0.5

    return round(score, 2)


def cat_by_rating_steam(rating):
    rating = max(1.0, min(9.8, rating))

    upper = math.floor(rating * 5) / 5
    lower = upper - 0.2

    if lower < 1.0:
        lower = 0.0

    return f"{upper:.1f}-{lower:.1f}"


def cat_by_rating(rating):
    if rating < 3.0:
        if rating == 0.0:
            return "0.0"

        return "0.1-2.9"

    upper = int(rating * 10) / 10
    lower = round(upper - 0.1, 1)

    if upper > 5.0:
        upper = 5.0
        lower = 4.9

    return f"{upper:.1f}-{lower:.1f}"


def compute_steam_score(review_score, total_positive, total_negative):
    total = total_positive + total_negative

    if total == 0:
        return 0

    avg = review_score / 10
    confidence = math.log10(total + 1)

    adjusted = avg - (avg - 0.5) * math.exp(-0.15 * confidence)

    return round(adjusted * 10, 2)


def compute_score(rating, ratings_count):
    ratings_count = max(ratings_count, 1)
    return (rating * 2.0) + math.log10(ratings_count) * 1.5


def load_existing():
    existing = set()

    if not os.path.exists(RATED_GAMES):
        return existing

    with open(RATED_GAMES, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            name = row.get("heroic", "").strip()
            if name:
                existing.add(name)

    return existing


def load_aliases():
    aliases = {}

    if not os.path.exists(ALIAS_GAMES):
        return aliases

    with open(ALIAS_GAMES, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            name = row.get("heroic", "").strip()
            alias = row.get("alias", "").strip()

            aliases[name] = alias

    return aliases


def add_alias(game):
    file_exists = os.path.exists(ALIAS_GAMES)

    out = open(ALIAS_GAMES, "a", newline="", encoding="utf-8")
    writer = csv.writer(out)

    if not file_exists:
        writer.writerow(["heroic", "alias"])

    writer.writerow([game, ""])


class SteamLookupError(Exception):
    pass


def fetch_steam_json(url, lookup):
    try:
        r = requests.get(url, timeout=30)
    except requests.RequestException as exc:
        raise SteamLookupError(f"{lookup} request failed ({type(exc).__name__})") from exc

    if r.status_code != 200:
        raise SteamLookupError(f"{lookup} returned HTTP {r.status_code}")

    try:
        data = r.json()
    except requests.exceptions.JSONDecodeError as exc:
        raise SteamLookupError(f"{lookup} returned invalid JSON (HTTP 200)") from exc
    if not isinstance(data, dict):
        raise SteamLookupError(f"{lookup} returned an unexpected JSON response")
    return data


def query_steam(game):
    encoded = urllib.parse.quote(game)
    data = fetch_steam_json(f"{STEAM_API_URL}{encoded}", "Steam search")
    results = data.get("items", [])
    if not isinstance(results, list) or any(
        not isinstance(item, dict) or not isinstance(item.get("name"), str)
        for item in results
    ):
        raise SteamLookupError("Steam search returned invalid results")

    if not results:
        # print(json.dumps(data, indent=4, sort_keys=True))
        # print(normalize(game))
        # input("pause!")
        print("[\033[31mno results\033[0m]")
        return None

    target = normalize(game)

    best = None
    best_score = 0

    for g in results:
        name = g.get("name", "")
        norm = normalize(name)

        if norm == target:
            print("[\033[32mok\033[0m]")
            return g

        score = similarity(target, norm)

        if score > best_score:
            best = g
            best_score = score

    if best_score <= args.min_score:
        print("[\033[31mlow score\033[0m]")
        return None

    print("[\033[32mok\033[0m]")
    return best


def query_steam_rating(app_id):
    if not app_id:
        raise SteamLookupError("Steam search result is missing an app ID")

    data = fetch_steam_json(
        STEAM_RATINGS_URL.replace("%appid%", str(app_id)), "Steam reviews"
    )
    rating = data.get("query_summary")
    fields = ("review_score", "total_reviews", "total_positive", "total_negative")
    if not isinstance(rating, dict) or any(
        type(rating.get(field)) is not int or rating[field] < 0 for field in fields
    ):
        raise SteamLookupError("Steam reviews returned an invalid review summary")
    return rating


def query_rawg(game):
    encoded = urllib.parse.quote(game)
    r = requests.get(f"{API_URL}{encoded}", timeout=30)
    if r.status_code != 200:
        print(f"[\033[31mapi error: {r.status_code}\033[0m]")
        return None

    data = r.json()
    results = data.get("results", [])

    if not results:
        print("[\033[31mno results\033[0m]")
        return None

    target = normalize(game)

    best = None
    best_score = 0

    for g in results:
        name = g.get("name", "")
        norm = normalize(name)

        if norm == target:
            print("[\033[32mok\033[0m]")
            return g

        score = similarity(target, norm)

        if score > best_score:
            best = g
            best_score = score

    if best_score <= args.min_score:
        print("[\033[31mlow score\033[0m]")
        return None

    print("[\033[32mok\033[0m]")
    return best


def check_missing(games):
    games = dict(sorted(games.items()))
    query = query_steam if USE_STEAM else query_rawg

    existing = load_existing()
    aliases = load_aliases()
    unknown = []
    skipped = 0

    file_exists = os.path.exists(RATED_GAMES)

    out = open(RATED_GAMES, "a", newline="", encoding="utf-8")
    writer = csv.writer(out)

    if not file_exists:
        writer.writerow(["heroic", "rawg", "rating", "ratings_count", "score"])

    for game, value in games.items():
        if not game or game in existing:
            continue

        is_alias = False
        to_query = game
        if game in aliases:
            if aliases[game] == "ignore":
                skipped += 1
                continue

            if not aliases[game]:
                skipped += 1
                print(f"Skipping: {game} [\033[33mno aliase set\033[0m]")
                continue

            is_alias = True
            to_query = aliases[game]

        print(f"Querying: {to_query}", end=" ")

        try:
            result = query(to_query)
            if result and result.get("name"):
                if USE_STEAM:
                    summary = query_steam_rating(result.get("id"))
                    rating = summary["review_score"]
                    ratings_count = summary["total_reviews"]
                    score = compute_steam_score(
                        rating, summary["total_positive"], summary["total_negative"]
                    )
                else:
                    rating = result["rating"]
                    ratings_count = result["ratings_count"]
                    score = compute_score(rating, ratings_count)
                writer.writerow([game, result["name"], rating, ratings_count, score])
                continue
        except SteamLookupError as exc:
            skipped += 1
            print(f"[\033[31m{exc}\033[0m] Skipping {game} for this run.")
            continue

        unknown.append(game)

        if not is_alias and game not in aliases:
            add_alias(game)

    out.close()

    if unknown:
        print(f"\n{len(unknown)} unknown game(s): (check {ALIAS_GAMES})")
        for u in unknown:
            print(u)

    return len(unknown) + skipped


def get_scores():
    scores = []
    with open(RATED_GAMES, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            scores.append(float(row.get("score")) or 0)

    return scores


def build_categories(games, unknown):
    categories = {}
    scores = get_scores()
    if not scores:
        print("\nNo ratings available. Skipped updating Heroic categories.")
        return None

    min_score = min(scores)
    max_score = max(scores)
    max_rating = 10 if USE_STEAM else 5
    category_for_rating = cat_by_rating_steam if USE_STEAM else cat_by_rating

    total = 0
    with open(RATED_GAMES, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)

        for row in reader:
            name = row.get("heroic")

            score = float(row.get("score"))

            rating = 0
            if max_score != min_score:
                rating = max_rating * (score - min_score) / (max_score - min_score)

            cat = category_for_rating(rating)

            if name in games:
                total += 1
                categories.setdefault(cat, []).extend(games[name])

    print(f"\nTotal games: {total} + {unknown}(skipped) = {total + unknown}")

    return categories


def update_categories(categories):
    if not CONFIG_PATH.exists():
        print(f"\nHeroic config '{CONFIG_PATH}' not found")
        return

    with open(CONFIG_PATH, encoding="utf-8") as f:
        config = json.load(f)

    if "games" not in config:
        config["games"] = {}

    config["games"]["customCategories"] = {
        f"{k} ({len(v)})": v for k, v in categories.items()
    }

    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)

    print("\nHeroic categories updated")


if __name__ == "__main__":
    main()
