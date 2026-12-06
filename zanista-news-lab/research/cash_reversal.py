"""Compare cash budgets and hold rules on the frozen RavenPack entry screen."""
import hashlib
import json
import math
import statistics

import professor_framework as framework

CASH_FRACTIONS = (0.10, 0.25, 0.50)
EXIT_RULES = ("next", "3", "5", "10", "15", "hold")
TARGET_RULES = EXIT_RULES[1:-1]
REFERENCE = "25-5"
FEE = sum(framework.COSTS["ordinary"][key] for key in ("halfSpread", "slippage", "commission"))


def simulate(dates, prices, signals, fraction, rule, fee=FEE):
    """One shared cash account. Targets are observed at close and filled next open."""
    cash = framework.CAPITAL
    positions = {}
    pending = {}
    journal = []
    equity, returns, exposure = [], [], []
    prior_value = cash
    skipped = 0
    costs = 0.0

    for i, date in enumerate(dates):
        opens = {ticker: rows[date]["adjOpen"] for ticker, rows in prices.items()}
        closes = {ticker: rows[date]["adjClose"] for ticker, rows in prices.items()}
        if any(not math.isfinite(v) or v <= 0 for v in (*opens.values(), *closes.values())):
            raise ValueError(f"Invalid execution or marking price on {date}")
        pre_open = cash + sum(lot["shares"] * opens[ticker] for ticker, lot in positions.items())
        if i:
            equity.append(pre_open)
            returns.append(pre_open / prior_value - 1)
        prior_value = pre_open

        for ticker, trigger_date in pending.items():
            lot = positions.pop(ticker)
            proceeds = lot["shares"] * opens[ticker]
            costs += proceeds * fee
            cash += proceeds * (1 - fee)
            lot["report"].update(
                exitDate=date, triggerDate=trigger_date, exitPrice=prices[ticker][date]["open"],
                status="One-session exit" if rule == "next" else "Target exit",
                netPnl=proceeds * (1 - fee) - lot["budget"],
                netReturn=proceeds * (1 - fee) / lot["budget"] - 1,
                sessionsHeld=i - lot["entryIndex"],
                accountCash=cash,
                accountHoldings=sum(p["shares"] * opens[t] for t, p in positions.items()),
            )
        pending.clear()

        upcoming = [ticker for ticker in prices if (date, ticker) in signals]
        candidates = [ticker for ticker in upcoming if ticker not in positions]
        skipped += len(upcoming) - len(candidates)
        if candidates and cash > 1e-8:
            # Use the same post-sale cash balance for simultaneous entries.
            budget = cash * min(fraction, 1 / len(candidates))
            for ticker in candidates:
                notional = budget / (1 + fee)
                cash -= budget
                costs += budget - notional
                report = {
                    **signals[date, ticker], "ticker": ticker, "entryDate": date,
                    "entryPrice": prices[ticker][date]["open"], "cashUsed": budget,
                }
                journal.append(report)
                positions[ticker] = {
                    "shares": notional / opens[ticker], "budget": budget,
                    "entryOpen": opens[ticker], "entryIndex": i, "report": report,
                }
            if cash < 0 and cash > -1e-8:
                cash = 0.0
        else:
            skipped += len(candidates)

        invested = sum(lot["shares"] * opens[ticker] for ticker, lot in positions.items())
        exposure.append(invested / (cash + invested))
        for ticker, lot in positions.items():
            reached = rule in TARGET_RULES and closes[ticker] >= lot["entryOpen"] * (1 + int(rule) / 100)
            if rule == "next" or reached:
                pending[ticker] = date

    # Terminal marks keep holdings open. Apply a hypothetical exit cost solely
    # to match the published baseline and SPY liquidation-value convention.
    final_value = cash
    terminal_reserve = 0.0
    for ticker, lot in positions.items():
        marked = lot["shares"] * closes[ticker]
        terminal_reserve += marked * fee
        net_mark = marked * (1 - fee)
        final_value += net_mark
        lot["report"].update(
            exitDate=None, triggerDate=pending.get(ticker), markDate=dates[-1],
            markPrice=prices[ticker][dates[-1]]["close"], status="Open at period end",
            netPnl=net_mark - lot["budget"], netReturn=net_mark / lot["budget"] - 1,
            sessionsHeld=len(dates) - lot["entryIndex"],
        )
    for lot in positions.values():
        lot["report"].update(accountCash=cash, accountHoldings=final_value - cash)
    equity.append(final_value)
    returns.append(final_value / prior_value - 1)
    metrics = framework.metrics(returns, equity)
    metrics.update(
        entries=len(journal), exits=sum(trade["exitDate"] is not None for trade in journal),
        openPositions=len(positions), skippedSignals=skipped, averageExposure=statistics.mean(exposure),
        costsPaid=costs, terminalCostReserve=terminal_reserve, endingCash=cash,
    )
    if not math.isclose(sum(trade["netPnl"] for trade in journal), metrics["profit"], abs_tol=1e-7):
        raise ValueError("Trade journal does not reconcile to portfolio P&L")
    return {"metrics": metrics, "equity": [round(v, 6) for v in equity], "trades": journal}


def inputs(panel, study):
    if study["selectedHalfLife"] != 0:
        raise ValueError("Cash experiment requires the original no-carryover entry screen")
    framework.legacy.END = framework.END
    prices = {}
    signals = {}
    for ticker, stock in panel["stocks"].items():
        prices[ticker] = {row["date"]: row for row in framework.legacy.price_data(ticker)}
        events = {event["date"]: event for event in stock["events"] if event["signal"]}
        weights = stock["strategies"]["major"]["weights"]
        if len(weights) != len(stock["prices"]):
            raise ValueError(f"Published signals and prices differ in length for {ticker}")
        for price, (weight,) in zip(stock["prices"], weights):
            date = price["date"]
            cached = prices[ticker][date]
            if any(cached[k] != price[k] for k in ("open", "close")):
                raise ValueError(f"Price snapshot mismatch for {ticker} on {date}")
            # Even with h=0 the old model can stay active on a fresh negative
            # score after entry. Only a new shock can start a cash position.
            if weight <= 0 or date not in events:
                continue
            event = events[date]
            signals[date, ticker] = {
                "category": event["news"][0]["majorCategory"],
                "dropDate": event["reactionDate"], "dropReturn": event["return"],
            }
    dates = [p["date"] for p in framework.legacy.price_data("SPY")]
    return dates, prices, signals


def select_target(models):
    eligible = []
    for model in models.values():
        if model["rule"] not in TARGET_RULES:
            continue
        validation = model["periods"]["validation"]["metrics"]
        if validation["exits"] >= 3 and validation["sharpe"] is not None:
            eligible.append(model)
    if not eligible:
        return {
            "id": REFERENCE, "qualified": False,
            "reason": "No target rule closed at least three trades in 2025. The 25% cash / 5% target rule is an illustrative reference.",
        }

    def rank(model):
        m = model["periods"]["validation"]["metrics"]
        return m["sharpe"], m["totalReturn"], -model["cashPct"], -int(model["rule"])

    return {
        "id": max(eligible, key=rank)["id"], "qualified": True,
        "reason": "Chosen by 2025 net Sharpe among target rules with at least three exits. The sample remains small.",
    }


def build():
    assets = framework.ASSETS
    data = (assets / "data.json").read_bytes()
    raw_study = (assets / "professor.json").read_bytes()
    study = json.loads(raw_study)
    dates, prices, signals = inputs(json.loads(data), study)

    periods = {}
    models = {}
    for key, period in study["periods"].items():
        sessions = [date for date in dates if period["start"] <= date <= period["end"]]
        session_set = set(sessions)
        primary = study["primary"]["major"][key]
        if len(sessions) != period["sessions"] or len(sessions) != len(primary["equity"]):
            raise ValueError("The experiment and benchmark must use identical intervals")
        periods[key] = {
            **period, "dates": sessions, "setups": sum(date in session_set for date, _ in signals),
            "baseline": {"metrics": primary["metrics"], "equity": primary["equity"]},
            "spy": {"metrics": primary["spy"]["metrics"], "equity": primary["spy"]["equity"]},
        }
    for fraction in CASH_FRACTIONS:
        for rule in EXIT_RULES:
            cash_pct = round(fraction * 100)
            ident = f"{cash_pct}-{rule}"
            models[ident] = {
                "id": ident, "cashPct": cash_pct, "rule": rule,
                "periods": {
                    key: simulate(period["dates"], prices, signals, fraction, rule)
                    for key, period in periods.items()
                },
            }
    report = {
        "periods": periods, "models": models, "selection": select_target(models),
        "cashOptions": [round(v * 100) for v in CASH_FRACTIONS],
        "exitOptions": list(EXIT_RULES), "costBpsPerSide": round(FEE * 10000),
        "inputs": {"dataSha256": hashlib.sha256(data).hexdigest(),
                   "studySha256": hashlib.sha256(raw_study).hexdigest()},
    }
    (assets / "cash-reversal.json").write_text(json.dumps(report, separators=(",", ":"), allow_nan=False))
    print(json.dumps({"configurations": len(models), "selection": report["selection"],
                      "setups": {key: p["setups"] for key, p in periods.items()}}))
    return report


if __name__ == "__main__":
    build()
