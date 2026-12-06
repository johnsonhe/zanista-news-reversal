"""Search for high Sharpe on the expanded watchlist with a minimum activity floor."""
from itertools import product

import cash_reversal as cash
import tune_reversal as tune

MIN_BUY_DATES = 15
MIN_VALIDATION_DATES = 5


def select(dates, quotes, features):
    validation = [d for d in dates if d.startswith("2025")]
    later = [d for d in dates if d.startswith("2026")]
    grids = {
        (mode, drop, z): tune.setups(features, drop, z, mode)
        for mode, drop, z in product(tune.NEWS_MODES, tune.DROPS, tune.RELATIVE_Z)
    }
    full_pool, validation_pool = [], []
    for (mode, drop, z), fraction, rule in product(grids, cash.CASH_FRACTIONS, cash.EXIT_RULES):
        signal = grids[mode, drop, z]
        model = dict(id=f"{mode}-{drop:g}-{z:g}-{round(fraction*100)}-{rule}",
                     newsMode=mode, dropPct=drop, relativeZ=z,
                     cashPct=round(fraction * 100), rule=rule)
        for sessions, minimum, pool in [
            (dates, MIN_BUY_DATES, full_pool),
            (validation, MIN_VALIDATION_DATES, validation_pool),
        ]:
            result = cash.simulate(sessions, quotes, signal, fraction, rule)
            metrics = tune.summarize(result)
            if metrics["distinctBuyDates"] >= minimum and metrics["sharpe"] is not None:
                pool.append((model, metrics))

    def best(pool):
        return min(pool, key=lambda x: (-x[1]["sharpe"], -x[1]["profit"], x[0]["id"]))

    model, full_metrics = best(full_pool)
    check_model, check_metrics = best(validation_pool)

    def replay(chosen, sessions):
        signals = grids[chosen["newsMode"], chosen["dropPct"], chosen["relativeZ"]]
        return cash.simulate(sessions, quotes, signals, chosen["cashPct"] / 100, chosen["rule"])["metrics"]

    return {
        "model": model, "metrics": full_metrics, "eligible": len(full_pool),
        "configurations": len(grids) * len(cash.CASH_FRACTIONS) * len(cash.EXIT_RULES),
        "minimumBuyDates": MIN_BUY_DATES,
        "validationCheck": {
            "model": check_model, "metrics2025": check_metrics, "metrics2026": replay(check_model, later),
            "eligible": len(validation_pool), "minimumBuyDates": MIN_VALIDATION_DATES,
        },
    }
