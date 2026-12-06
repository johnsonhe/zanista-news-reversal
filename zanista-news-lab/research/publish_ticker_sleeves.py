"""Prepare computed WRDS sleeve results and public price candles for the dashboard."""
import argparse
import collections
import json
import math
import statistics
from zoneinfo import ZoneInfo
from pathlib import Path

import professor_framework as p


ADDED = {
    "GOOGL": ("Alphabet", "Technology"),
    "AMZN": ("Amazon", "Retail and cloud"),
    "META": ("Meta Platforms", "Communication services"),
    "JPM": ("JPMorgan Chase", "Financials"),
    "XOM": ("Exxon Mobil", "Energy"),
    "UNH": ("UnitedHealth Group", "Health care"),
    "WMT": ("Walmart", "Consumer staples"),
    "HD": ("Home Depot", "Home improvement"),
}


def read_public_prices(directory, ticker):
    result = json.loads((directory / f"{ticker}.json").read_text())["chart"]["result"][0]
    if result["meta"]["symbol"] != ticker or result["meta"]["currency"] != "USD":
        raise ValueError(f"Unexpected Yahoo listing for {ticker}")
    quote = result["indicators"]["quote"][0]
    adjusted = result["indicators"]["adjclose"][0]["adjclose"]
    return [
        {"date": p.dt.datetime.fromtimestamp(ts, p.dt.timezone.utc).astimezone(ZoneInfo("America/New_York")).date().isoformat(),
         **{name: quote[name][i] for name in ("open", "high", "low", "close", "volume")},
         "adjClose": adjusted[i]}
        for i, ts in enumerate(result["timestamp"])
    ]


def build(computed_path, extra_prices=None):
    r = json.loads(Path(computed_path).read_text())
    dates = r["dates"]
    tune = json.loads((p.ASSETS / "tuned-reversal.json").read_text())
    source = json.loads((p.ASSETS / "data.json").read_text())
    assert len(dates) == len(set(dates)) == 1255
    assert (dates[0], dates[-1]) == ("2021-11-01", p.END)
    expected = set(p.TICKERS) | (set(ADDED) if extra_prices else set())
    assert set(r["stocks"]) == expected
    p.legacy.END = p.END
    spy_close = {d["date"]: d["adjClose"] for d in p.legacy.price_data("SPY")}
    output = {}
    for ticker, result in r["stocks"].items():
        new = ticker in ADDED
        if new:
            name, sector = ADDED[ticker]
            rows = read_public_prices(extra_prices, ticker)
            stock = {"name": name, "sector": sector, "lastPrice": rows[-1]["close"],
                     "lastChange": rows[-1]["adjClose"]/rows[-2]["adjClose"]-1}
        else:
            stock = source["stocks"][ticker]
            rows = p.legacy.price_data(ticker)
        candles = [d for d in rows if dates[0] <= d["date"] <= dates[-1]]
        assert candles and all(x["date"] in dates for x in candles)
        lag = collections.deque(maxlen=60)
        prev = None
        for row in candles:
            row.update(dailyReturn=0., shockZ=None)
            if prev:
                change = row["adjClose"] / prev["adjClose"] - 1
                row["dailyReturn"] = change
                if row["date"] in spy_close and prev["date"] in spy_close:
                    delta = change - (spy_close[row["date"]] / spy_close[prev["date"]] - 1)
                    sd = statistics.stdev(lag) if len(lag) == 60 else 0
                    row["shockZ"] = (delta - statistics.mean(lag)) / sd if sd else None
                    lag.append(delta)
            prev = row
        runs = {}
        ids = {"major": tune["winners"]["profit"], "corroborated": tune["winners"]["sharpe"]}
        if "expanded-sharpe" in result["sleeves"]:
            ids["expandedSharpe"] = "expanded-sharpe"
        for key, ident in ids.items():
            run = result["sleeves"][ident]
            m = run["metrics"]
            assert len(run["equity"]) == len(dates) and len(run["trades"]) == m["entries"]
            assert math.isclose(sum(t["netPnl"] for t in run["trades"]), m["profit"], abs_tol=1e-7)
            assert len(run["events"]) >= m["entries"]
            if not m["entries"]:
                assert m["profit"] == 0 and m["sharpe"] is None and run["scoredNewsWindows"] > 0
            by_day = {}
            for event in run["events"]:
                assert set(event) == {"date", "reactionDate", "return", "z", "category"}
                date, category = event["date"], event["category"]
                by_day[date] = {"date": date, "title": f"{stock['name']}: {category}", "majorCategory": category}
                event["news"] = [by_day[date]]
            trades = []
            for i, t in enumerate(run["trades"], 1):
                trades.append({
                    "id": i, "signalDate": t["entryDate"], "entryDate": t["entryDate"],
                    "exitDate": t["exitDate"], "entryPrice": t["entryPrice"],
                    "exitPrice": t.get("exitPrice"), "markPrice": t.get("markPrice"),
                    "exitReason": t["status"], "return": t["netReturn"],
                    "profit": t["netPnl"], "category": t["category"],
                    "news": by_day[t["entryDate"]],
                })
            runs[key] = {**run, "trades": trades, "metrics": {**m, "tradeCount": m["entries"]}}
            print(ticker, key, "buys", m["entries"], "profit", round(m["profit"], 2),
                  "scored news sessions", run["scoredNewsWindows"])
        output[ticker] = {k: stock[k] for k in ("name", "sector", "lastPrice", "lastChange")}
        output[ticker].update(strategies=runs, stock=result["stock"], spy=r["spy"],
                              prices=[{k: v for k, v in x.items() if k not in {"adjOpen", "adjClose"}} for x in candles])
    (p.ASSETS / "ticker-sleeves.json").write_text(json.dumps(
        {"meta": {"start": dates[0], "end": dates[-1], "dates": dates, "expandedSharpe": r.get("expandedSharpe")}, "stocks": output},
        separators=(",", ":"), allow_nan=False,
    ))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("computed")
    parser.add_argument("--extra-prices", type=Path)
    args = parser.parse_args()
    build(args.computed, args.extra_prices)
