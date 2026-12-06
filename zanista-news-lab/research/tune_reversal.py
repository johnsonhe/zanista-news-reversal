"""Rank entry and exit combinations using 2025, then replay the finalists."""
from itertools import product
import hashlib
import json
import math

import cash_reversal as cash
import professor_framework as framework

DROPS = (1.0, 1.5, 2.0, 3.0)
RELATIVE_Z = (1.0, 1.5, 2.0)
NEWS_MODES = ("daily", "strongArticle")
STRONG_ARTICLE_MAX_SCORE = -0.30
MIN_BUY_DATES = 5
MIN_VALIDATION_EXITS = 3
MIN_EXPLORATORY_BUY_DATES = 2
DEVELOPMENT = ("training", "validation")
STRESS_FEE = sum(
    framework.COSTS["higher"][key] for key in ("halfSpread", "slippage", "commission")
)


def setups(features, drop, z, news_mode):
    signals = {}
    for ticker, rows in features.items():
        for row in rows:
            if row["shockReturn"] > -drop / 100 or row["shockZ"] is None or row["shockZ"] > -z:
                continue
            score = row["variants"]["material"]
            strongest, strong_category = row["strongestMaterialArticle"]
            if news_mode != "priceOnly" and row["feedState"] == "suspected_gap":
                continue
            if news_mode == "daily" and (score["D"] >= 0 or not score["qualifyingArticles"]):
                continue
            if news_mode == "strongArticle" and (strongest is None or strongest > STRONG_ARTICLE_MAX_SCORE):
                continue
            category = {
                "daily": strong_category or row["category"] or "Material company event",
                "strongArticle": strong_category,
                "priceOnly": "Price screen only",
            }[news_mode]
            signals[row["date"], ticker] = {
                "category": category,
                "dropDate": row["shockDate"], "dropReturn": row["shockReturn"],
            }
    return signals


def summarize(result):
    return {
        **result["metrics"],
        "distinctBuyDates": len({trade["entryDate"] for trade in result["trades"]}),
    }


def eligible(candidate):
    results = candidate["development"]
    return (
        all(results[key]["distinctBuyDates"] >= MIN_BUY_DATES for key in DEVELOPMENT)
        and results["validation"]["sharpe"] is not None
        and (candidate["rule"] == "hold" or results["validation"]["exits"] >= MIN_VALIDATION_EXITS)
    )


def rank_candidates(candidates, objective):
    other = "sharpe" if objective == "profit" else "profit"

    def rank(candidate):
        value = candidate["development"]["validation"]
        return (-value[objective], -value[other], candidate["id"])

    return sorted(candidates, key=rank)


def has_exploratory_support(candidate):
    results = candidate["development"]
    return (
        all(results[key]["distinctBuyDates"] >= MIN_EXPLORATORY_BUY_DATES for key in DEVELOPMENT)
        and results["validation"]["sharpe"] is not None
    )


def frontier(ranked):
    """Return candidates that improve Sharpe as validation profit decreases."""
    best_sharpe = -math.inf
    result = []
    for candidate in ranked:
        sharpe = candidate["development"]["validation"]["sharpe"]
        if sharpe > best_sharpe:
            result.append(candidate["id"])
            best_sharpe = sharpe
    return result


def returns_from_equity(equity):
    return [b / a - 1 for a, b in zip([framework.CAPITAL, *equity], equity)]


def build(prepared=None, strict=None):
    _, _, price_rows, features, input_audit, _ = (
        prepared if prepared is not None else framework.prepare_inputs()
    )
    assets = framework.ASSETS
    strict_path = assets / "cash-reversal.json"
    strict_bytes = strict_path.read_bytes()
    if strict is None:
        strict = json.loads(strict_bytes)
    reference = json.loads((assets / "professor.json").read_text())
    if input_audit["inputSha256"] != reference["audit"]["inputSha256"]:
        raise ValueError("RavenPack inputs no longer match the benchmark snapshot")
    prices = {ticker: {row["date"]: row for row in rows} for ticker, rows in price_rows.items()}
    periods = strict["periods"]
    dates = {key: period["dates"] for key, period in periods.items()}

    screens = {
        (mode, drop, z): setups(features, drop, z, mode)
        for mode, drop, z in product(NEWS_MODES, DROPS, RELATIVE_Z)
    }
    strict_periods = strict["models"][cash.REFERENCE]["periods"]
    for period in periods:
        replay = cash.simulate(dates[period], prices, screens["daily", 3.0, 2.0], 0.25, "5")
        if not math.isclose(replay["metrics"]["profit"], strict_periods[period]["metrics"]["profit"], abs_tol=1e-8):
            raise ValueError(f"Tuning must reproduce the strict comparator for {period}")

    candidates = []
    for (mode, drop, z), fraction, rule in product(screens, cash.CASH_FRACTIONS, cash.EXIT_RULES):
        cash_pct = round(fraction * 100)
        candidate = {
            "id": f"{mode}-{drop:g}-{z:g}-{cash_pct}-{rule}",
            "newsMode": mode,
            "dropPct": drop, "relativeZ": z, "cashPct": cash_pct, "rule": rule,
            "development": {
                key: summarize(cash.simulate(dates[key], prices, screens[mode, drop, z], fraction, rule))
                for key in DEVELOPMENT
            },
        }
        candidate["eligible"] = eligible(candidate)
        candidates.append(candidate)

    supported = [candidate for candidate in candidates if candidate["eligible"]]
    pool = supported or [candidate for candidate in candidates if has_exploratory_support(candidate)]
    ranked = {objective: rank_candidates(pool, objective) for objective in ("profit", "sharpe")}
    winners = {objective: rows[0]["id"] if rows else None for objective, rows in ranked.items()}
    chosen = {rows[0]["id"]: rows[0] for rows in ranked.values() if rows}
    # Only the 2025 leaders are replayed on 2026 and the full history. If the
    # support floor fails, the replay is descriptive and nobody is promoted.
    finalists = {}
    for ident, model in chosen.items():
        drop, z = model["dropPct"], model["relativeZ"]
        fraction, rule = model["cashPct"] / 100, model["rule"]
        screen = screens[model["newsMode"], drop, z]
        result = {
            key: cash.simulate(dates[key], prices, screen, fraction, rule)
            for key in periods
        }
        stress = cash.simulate(dates["test"], prices, screen, fraction, rule, fee=STRESS_FEE)
        price_only = cash.simulate(
            dates["test"], prices, setups(features, drop, z, "priceOnly"), fraction, rule,
        )
        uncertainty = framework.bootstrap(
            returns_from_equity(result["test"]["equity"]), reference["primary"]["major"]["test"]["spy"]["returns"]
        )
        strict_match = strict["models"][f"{model['cashPct']}-{rule}"]["periods"]
        finalists[ident] = {
            "periods": result, "higherCostTest": stress["metrics"], "priceOnlyTest": price_only["metrics"],
            "strictMatch": {key: value["metrics"] for key, value in strict_match.items()},
            "testUncertainty": uncertainty,
        }

    counts = []
    date_sets = {key: set(sessions) for key, sessions in dates.items()}
    for (mode, drop, z), signals in screens.items():
        counts.append({
            "newsMode": mode, "dropPct": drop, "relativeZ": z,
            "periods": {key: sum(date in session_dates for date, _ in signals) for key, session_dates in date_sets.items()},
        })
    report = {
        "rules": {
            "drops": DROPS, "relativeZ": RELATIVE_Z, "minDistinctBuyDates": MIN_BUY_DATES,
            "newsModes": NEWS_MODES, "strongArticleMaxScore": STRONG_ARTICLE_MAX_SCORE,
            "minValidationExits": MIN_VALIDATION_EXITS, "costBpsPerSide": round(cash.FEE * 10000),
            "minExploratoryBuyDates": MIN_EXPLORATORY_BUY_DATES,
            "stressBpsPerSide": round(STRESS_FEE * 10000),
        },
        "inputSha256": input_audit["inputSha256"],
        "strictStudySha256": hashlib.sha256(strict_bytes).hexdigest(),
        "screens": counts, "candidates": candidates, "eligibleCount": len(supported),
        "rankingCount": len(pool), "descriptiveOnly": not bool(supported),
        "rankings": {objective: [row["id"] for row in rows] for objective, rows in ranked.items()},
        "winners": winners, "frontier": frontier(ranked["profit"]), "finalists": finalists,
        "periods": {
            key: {**period, "strict": strict_periods[key],
                  "strictTarget15": strict["models"]["25-15"]["periods"][key]}
            for key, period in periods.items()
        },
    }
    (assets / "tuned-reversal.json").write_text(json.dumps(report, separators=(",", ":"), allow_nan=False))
    print(json.dumps({
        "candidates": len(candidates), "eligible": report["eligibleCount"], "winners": winners,
        "mostSetups": max(counts, key=lambda row: row["periods"]["full"]),
    }))
    return report


if __name__ == "__main__":
    build()
