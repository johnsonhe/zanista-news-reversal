"""Run inside WRDS with the existing research modules, price cache and exports."""
import collections
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import zipfile

import cash_reversal as cash
import professor_framework as framework
import tune_reversal as tune

START = "2021-11-01"


def build(early, recent, yahoo, mapping, selected, extra=None, tune_sharpe=False):
    inputs = (early, recent, extra) if extra is not None else (early, recent)
    articles = collections.defaultdict(list)
    counts = []
    ranges = {(t, e): [(framework.dt.date.fromisoformat(a), framework.dt.date.fromisoformat(b))
                      for a, b in spans] for t, e, spans in mapping}
    with zipfile.ZipFile(early) as archive:
        warm = list(csv.DictReader(io.StringIO(archive.read("warmup_prices.csv").decode())))
        manifest = json.loads(archive.read("manifest.json"))
    for export in inputs:
        with zipfile.ZipFile(export) as archive:
            file = next(n for n in archive.namelist() if n.startswith("news_relevance90") and n.endswith(".csv"))
            with archive.open(file) as raw:
                reader = csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig"))
                reader.fieldnames = [name.lower() for name in reader.fieldnames]
                rows, audit = framework.collapse_rows(reader, ranges)
        counts.append(audit["inputRows"])
        for ticker, entries in rows.items():
            articles[ticker].extend(entries)
    if counts[0] != manifest["eventRows"] or len(warm) != manifest["priceRows"]:
        raise ValueError("WRDS export does not match its manifest")
    if set(articles) != set(framework.TICKERS):
        raise ValueError("A watchlist company is missing news")

    # Rebase early CRSP total-return closes to the first overlapping Yahoo
    # adjusted close. The same-day raw open/close ratio supplies the open.
    def prices_for(ticker):
        rows = yahoo[ticker]
        anchor = rows[0]["date"]
        if anchor <= "2021-07-01":
            return rows
        earlier = sorted((r for r in warm if r["ticker"] == ticker and r["date"] <= anchor),
                         key=lambda r: r["date"])
        if len({r["date"] for r in earlier}) != len(earlier) or earlier[-1]["date"] != anchor:
            raise ValueError(f"Missing or ambiguous price overlap for {ticker}")
        adjusted = rows[0]["adjClose"]
        prefix = []
        for i in range(len(earlier) - 1, 0, -1):
            ret = float(earlier[i]["ret"])
            row = earlier[i - 1]
            opening, close = float(row["openprc"]), float(row["prc"])
            if not math.isfinite(ret) or min(opening, close, 1 + ret) <= 0:
                raise ValueError(f"Invalid early price for {ticker}")
            adjusted /= 1 + ret
            prefix.append(dict(date=row["date"], open=opening, close=close,
                               adjOpen=adjusted * opening / close, adjClose=adjusted, volume=0))
        return list(reversed(prefix)) + rows

    spy_rows = prices_for("SPY")
    days = [r["date"] for r in spy_rows]
    features, quotes = {}, {}
    for ticker in framework.TICKERS:
        rows = prices_for(ticker)
        if [r["date"] for r in rows] != days:
            raise ValueError(f"Trading calendar differs for {ticker}")
        # Same stock-minus-SPY z-score as the three-year replay.
        residuals = []
        for i, row in enumerate(rows):
            row.update(dailyReturn=0., shockZ=None)
            if not i:
                continue
            row["dailyReturn"] = row["adjClose"] / rows[i-1]["adjClose"] - 1
            residual = row["dailyReturn"] - (spy_rows[i]["adjClose"] / spy_rows[i-1]["adjClose"] - 1)
            hist = residuals[-60:]
            sd = framework.statistics.stdev(hist) if len(hist) == 60 else 0
            row["shockZ"] = (residual - framework.statistics.mean(hist)) / sd if sd else None
            residuals.append(residual)
        daily, _ = framework.assign_articles(sorted(articles[ticker], key=lambda a: a["when"]), days)
        features[ticker] = framework.features_from_articles(daily, days, rows)
        quotes[ticker] = {r["date"]: r for r in rows}
    for i in range(len(days)):
        if all(f[i]["noNews"] for f in features.values()):
            for f in features.values():
                f[i]["feedState"] = "suspected_gap"
    indices = [i for i, day in enumerate(days) if START <= day <= framework.END]
    assert indices[0] >= 61
    if len(indices) != 1255 or days[indices[0]] != START or days[indices[-1]] != framework.END:
        raise ValueError("Five-year replay sessions must match the original comparison")
    dates = [days[i] for i in indices]
    sharpe_search = None
    if tune_sharpe:
        from expanded_sharpe import select
        sharpe_search = select(dates, quotes, features)
        selected = [*selected, {**sharpe_search["model"], "id": "expanded-sharpe"}]

    strict_signals = tune.setups(features, 3, 2, "daily")
    strict = {f"{int(size * 100)}-{rule}": cash.simulate(dates, quotes, strict_signals, size, rule)
              for size in cash.CASH_FRACTIONS for rule in cash.EXIT_RULES}
    finalists = {}
    for model in selected:
        signals = tune.setups(features, model["dropPct"], model["relativeZ"], model["newsMode"])
        finalists[model["id"]] = cash.simulate(dates, quotes, signals, model["cashPct"] / 100, model["rule"])
    prices = [[quotes[t][days[i]] for i in indices] for t in framework.TICKERS]
    baseline = {}
    for label, att in [("major", False), ("corroborated", True)]:
        weights = [framework.raw_targets(features[t], 0, att)[0] for t in framework.TICKERS]
        baseline[label] = framework.simulate(prices, [[row[i] for row in weights] for i in indices], dates)
    spy = framework.simulate([[spy_rows[i] for i in indices]], [[1.] for _ in dates], dates)
    def compact(result):
        out = {"metrics": result["metrics"], "equity": [round(v, 2) for v in result["equity"]]}
        if "entries" in result["metrics"]:
            out["trades"] = result["trades"]
        return out
    ticker_sleeves = {}
    date_set = set(dates)
    for ticker in framework.TICKERS:
        rows = [quotes[ticker][day] for day in dates]
        all_features = {ticker: features[ticker]}
        details = {r["date"]: r for r in features[ticker]}
        sleeves = {}
        for model in selected:
            screens = (model["dropPct"], model["relativeZ"])
            signals = tune.setups(all_features, *screens, model["newsMode"])
            signals = {key: value for key, value in signals.items() if key[0] in date_set}
            prices_only = tune.setups(all_features, *screens, "priceOnly")
            result = cash.simulate(dates, {ticker: quotes[ticker]}, signals,
                                   model["cashPct"] / 100, model["rule"])
            summary = compact(result)
            summary["annual"] = framework.annual(
                dates, {"returns": tune.returns_from_equity(result["equity"])}, spy
            )
            summary["events"] = [
                {"date": date, "reactionDate": val["dropDate"], "return": val["dropReturn"],
                 "z": details[date]["shockZ"], "category": val["category"]}
                for (date, _), val in signals.items()
            ]
            summary["priceSetups"] = sum(date in date_set for date, _ in prices_only)
            summary["scoredNewsWindows"] = sum(
                r["date"] in date_set and bool(r["variants"]["material"]["qualifyingArticles"])
                for r in features[ticker]
            )
            sleeves[model["id"]] = summary
        hold = framework.simulate([rows], [[1.] for _ in dates], dates)
        ticker_sleeves[ticker] = {"sleeves": sleeves, "stock": compact(hold)}
    return {"start": dates[0], "end": dates[-1], "dates": dates, "sessions": len(dates),
            "newsEventRows": counts, "earlyInputSha256": hashlib.sha256(Path(early).read_bytes()).hexdigest(),
            "strict": {k: compact(v) for k, v in strict.items()},
            "finalists": {k: compact(v) for k, v in finalists.items()},
            "baseline": {k: compact(v) for k, v in baseline.items()}, "spy": compact(spy),
            "sharpeSearch": sharpe_search, "tickerSleeves": ticker_sleeves, "strictSetups": sum(date >= START for date, _ in strict_signals)}
