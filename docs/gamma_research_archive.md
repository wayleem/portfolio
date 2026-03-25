# Gamma-Aware SPX Options Trading System — Research Archive

## 1. Executive Summary

This document archives the complete research findings from a multi-month quantitative research project developing gamma-aware SPX options trading strategies. The project originated from a TradingView chart observation (MA Cross 50 on SPX 3-minute) and investigated whether dealer gamma exposure mechanics could be systematically exploited.

Two strategies were developed and rigorously validated:

| Strategy | Instrument | Status | Sharpe | Win Rate | Trades/Year |
|---|---|---|---|---|---|
| Gamma Pin Iron Condor | SPX 0DTE IC | **Paper Trading** | +3.28 (backtest) | 78.8% | ~30 |
| Gamma Flip Directional | SPX debit spreads / /MES futures | **Permanently Archived** | Negative (all structures) | N/A | N/A |

**What works:** The gamma pin iron condor exploits dealer long-gamma hedging mechanics to collect premium on range-bound days. The edge is in the trade structure and stop logic, not ML session selection. Rule-based filters are sufficient and more interpretable than the XGBoost classifier that was built and subsequently removed.

**What does not work:** The gamma flip signal correctly identifies directional breach events (53% same-day accuracy, p=0.024) but cannot be monetized. The signal requires end-of-day chain data to compute the flip level, creating a fundamental timing constraint: by the time the signal is generated, the tradeable move has already occurred. All three monetization structures (debit spreads, intraday futures, overnight futures) produced negative P&L after correcting for this constraint.

**Eight bugs were caught before any live capital was deployed.** The validation methodology — permutation testing, lookahead auditing, realistic pricing, and regression testing — prevented capital loss at every stage.

---

## 2. Research Timeline

| Phase | Finding | Impact |
|---|---|---|
| Initial observation | TradingView MA Cross 50 on SPX 3-min chart suggested gamma-related price behavior | Motivated systematic investigation |
| GEX engine built | Per-strike gamma exposure calculation validated against SpotGamma reference values (28/28 tests) | Foundation for all subsequent work |
| Binary backtest (Bug 1) | Initial IC backtest showed Sharpe +4.40 — identified as methodology error (incorrect credit-to-max-loss ratio) | Corrected to Sharpe -0.21; established that Sharpe > 2.0 on < 100 trades is a red flag |
| Realistic IC simulator | Replaced binary model with Black-Scholes repricing at each 5-min bar | Sharpe went from -0.21 (binary) to -1.65 (realistic); revealed binary model was masking losses |
| Close-confirmed stops (Bug 3) | 8 of 12 stop-outs were premature — price recovered to pin after intrabar high/low triggered exit | Stop logic changed to require candle CLOSE beyond strike; regression test added |
| Pin-too-far filter (Bug 4) | Two catastrophic losses traced to IC entries where gamma pin was >2x EM from spot | Added entry filter: \|pin - spot\| <= 1.0 * EM; Sharpe improved from +1.82 to +3.28 |
| ML classifier evaluation | XGBoost with 37 features, walk-forward validation, 28/28 tests passing | Permutation test p=0.48; classifier adds no measurable value; removed from pipeline |
| Stress testing | Friction, VIX regime, year stability, strike sensitivity grids | All passed; strategy is robust across parameter choices |
| Pin strategy enters paper trading | All validation gates cleared | Currently accumulating 40-trade minimum sample |
| Flip direction inversion (Bug 6) | Signal direction was inverted — LONG/SHORT swapped relative to label definition | Win rate was 17.8% inverted, 53% corrected; regression test added |
| Debit spread simulator | Realistic BS-repriced debit spread simulation built | Win rate 39.3% without recross exit; 75% time stop exits; theta decay structural mismatch |
| /MES futures backtest | Pure price-based simulation, no theta | Sharpe 1.48 appeared positive; permutation test p=0.547 — R:R asymmetry not directional skill |
| Overnight analysis | 81.8% next-day-open win rate, p=0.000013 | Lookahead audit: signal uses EOD chain; entry cannot occur until next-day open; corrected WR 38.6% |
| Flip strategy archived | All monetization structures exhausted | Fundamental timing constraint; archived permanently |

---

## 3. Active Strategy: Gamma Pin Iron Condor

### 3.1 Thesis

On days where SPX options dealers are net long gamma, they are mechanically forced to hedge toward the strike with the largest open interest concentration — the gamma pin. Dealers sell into rallies and buy into dips, creating intraday mean-reversion that keeps price near the pin through the session. An iron condor centered on the gamma pin collects premium while dealer hedging provides mechanical support for the position.

### 3.2 Entry Rules

All six conditions must be satisfied simultaneously. Evaluated pre-market using prior-day close and current-day EOD options chain.

```
Rule 1: Net GEX positive at open
        Dealers must be long gamma for pin mechanic to be active.
        Negative GEX sessions have opposite dynamics (amplification).

Rule 2: |gamma_pin - spot_open| <= 1.0 * remaining_EM
        IC must be centered near current market price.
        When pin is far from spot, short put sits above market price
        from session open → immediate max loss exposure.
        Added after Bug 4 (pin-too-far catastrophic trades).

Rule 3: ATM straddle >= $15
        Minimum premium required for IC credit to be viable.
        Below $15, the credit-to-max-loss ratio is too thin.

Rule 4: VIX < 25
        High-VIX sessions have range expansion that defeats
        iron condor structure. No trades observed with VIX > 25
        passing the GEX filter; this rule is a safety backstop.

Rule 5: Not a macro event day
        FOMC, CPI, NFP days excluded.
        Event-driven moves overwhelm gamma mechanics.
        Calendar of excluded dates maintained in stress_test.py.

Rule 6: Credit/max-loss ratio between 0.15 and 0.50
        Below 0.15: paying too much for wings, credit too thin.
        Above 0.50: likely mispriced chain or data error.
```

### 3.3 Position Structure

```
Short call strike: gamma_pin + 0.8 * remaining_EM
Long call strike:  gamma_pin + 1.5 * remaining_EM
Short put strike:  gamma_pin - 0.8 * remaining_EM
Long put strike:   gamma_pin - 1.5 * remaining_EM

Expiration:  0DTE preferred (1-7 DTE when 0DTE unavailable)
Entry time:  9:35 AM ET (5 minutes after open)
Entry price: bid for short legs, ask for long legs (realistic)

remaining_EM = spot * ATM_IV / sqrt(252)
```

### 3.4 Exit Rules

Checked in priority order at each 5-minute bar:

```
Exit 1: Sustained breach — CLOSE confirmation required
        Put-side: 3 consecutive candle CLOSES below
                  short_put - 0.3 * EM
        Call-side: 2 consecutive candle CLOSES above
                   short_call + 0.0 * EM
        Exit price: BS repriced at 1.3x ATM IV (stress)
        Put-side gets more room because SPX put moves
        reverse more often (10/12 historical stops were
        put-side).

Exit 2: Profit target — 50% of entry credit reached
        Evaluated via BS repricing at current spot/IV/TTE.

Exit 3: Time stop — 3:45 PM ET
        Force close at market. Prevents expiration risk
        in final 15 minutes.

Exit 4: EOD close — no exit triggered during session
        Position valued at BS close price.
```

### 3.5 Position Sizing

```
Maximum account risk per trade: 2%
Kelly fraction cap: 0.25 (quarter-Kelly)
Maximum concurrent positions: 2
Daily loss limit: $2,000 (halts all trading)
```

### 3.6 Backtest Results

**Sample: 451 trading days, 52 trades passing all filters**

| Metric | Value |
|---|---|
| Win rate | 78.8% |
| Profit factor | 3.92 |
| Sharpe ratio | +3.28 |
| Sharpe at $0.50/leg friction | +1.77 |
| Total P&L (per spread) | $198 |
| Average P&L per trade | $3.81 per spread |
| Breakeven friction | $0.63/leg |

**Exit distribution:**

| Exit Reason | Count | Percentage |
|---|---|---|
| Profit target | 38 | 73% |
| EOD close | 14 | 27% |
| Sustained breach | 0 | 0% |

### 3.7 Stress Test Results

**Friction sensitivity:**

| Slippage/leg | Sharpe | Status |
|---|---|---|
| $0.00 | +3.28 | Baseline |
| $0.25 | ~+2.5 | Pass |
| $0.50 | +1.77 | Pass |
| $0.63 | ~0.0 | Breakeven |
| $0.75 | Negative | Fail |

Real SPX 0DTE spread execution cost: $0.30-0.60/leg.

**VIX regime:**

| VIX Range | Trades | Win Rate | Sharpe |
|---|---|---|---|
| < 15 | 4 | 75.0% | +1.07 |
| 15-20 | 27 | 85.2% | +4.61 |
| 20-25 | 3 | 33.3% | -0.02 |
| > 25 | 0 | — | — |

Sweet spot: VIX 15-20. Strategy naturally avoids VIX > 25 through GEX filter.

**Year stability:**

| Year | Trades | Win Rate | Sharpe |
|---|---|---|---|
| 2024 | 20 | 70.0% | +2.64 |
| 2025 | 32 | 75.0% | +3.58 |
| 2026 (partial) | 4 | 100.0% | +2.86 |

2024 Sharpe was initially +0.07 before pin-too-far filter; the two catastrophic trades (2024-07-17: -$23.75, 2024-10-29: -$28.95) accounted for the entire underperformance.

**Strike sensitivity:**

Positive Sharpe across all 20 tested short/long strike multiplier combinations. Current 0.8/1.5 setting produces Sharpe +3.28 (post pin-filter). No cliff edges in the grid — performance degrades gradually with distance from current parameters, indicating robustness rather than overfitting to a sharp peak.

### 3.8 ML Classifier Investigation

An XGBoost classifier was built with 37 engineered features across 6 groups, trained via walk-forward validation with isotonic calibration. All 28 unit tests passed.

**Result: classifier adds no measurable value.**

| Evidence | Value | Interpretation |
|---|---|---|
| Permutation test | p=0.48 | Not beating random date selection |
| Tail loss test | p=0.515 | Not filtering bad trades |
| Filter split | 54 pass / 3 fail | Barely filtering anything |
| Worst trades | Cluster at highest confidence | Model is confidently wrong on the worst days |

**Decision:** ML classifier removed from production pipeline. The edge is in trade structure and stop logic, not session selection. Rule-based filters are sufficient and more interpretable.

### 3.9 Paper Trading Protocol

**Gate: 40 trades minimum (~16-18 months at ~25-30 trades/year)**

| Checkpoint | Trades | Requirement |
|---|---|---|
| 1 | 15 | Win rate >= 60% |
| 2 | 30 | Win rate >= 63%, permutation p < 0.10 |
| 3 (deploy) | 40 | Win rate >= 65%, permutation p < 0.05 |

**Monitoring alerts:**

```
STOP:    Win rate < 55% over any 15-trade window
STOP:    Two or more sustained breach exits in one month
WARNING: Average entry credit < $3.50 (premium compression)
WARNING: Session qualification rate < 4% for 3 consecutive months
```

---

## 4. Archived Strategy: Gamma Flip

### 4.1 Thesis

When SPX price breaches the gamma flip level — the price where net dealer gamma transitions from positive to negative — dealer hedging switches direction mechanically. In negative gamma territory, dealers hedge in the same direction as price movement, creating directional follow-through that can be captured with a directional trade.

### 4.2 Signal Validation

The directional signal was confirmed real:

| Metric | Value |
|---|---|
| Same-day directional accuracy | 53% (29/44) |
| Binomial test (vs 50%) | p = 0.024 |
| Fisher exact (2024 vs 2025) | p = 0.76 (no regime shift) |
| 2024 win rate | 53% (9/17) |
| 2025 win rate | 44% (12/27) |
| Signal events | 44 over 451 trading days |

### 4.3 Direction Inversion Bug

The signal generator mapped directions backwards relative to the label definition:

```
Label definition:
  spot >= flip → breach_dir = "down" → label=1 on bearish days
  spot <  flip → breach_dir = "up"   → label=1 on bullish days

Original generator (WRONG):
  spx_price > flip → Direction.LONG
  spx_price < flip → Direction.SHORT

Corrected generator:
  spx_price >= flip → Direction.SHORT  (downward breach)
  spx_price <  flip → Direction.LONG   (upward breach)
```

With the inversion, the model achieved 47% accuracy (below random). The 53% accuracy was only revealed after the fix. Permanent regression test added to test suite.

### 4.4 Monetization Structures Tested

**Structure 1: 0DTE Debit Spreads**

| Metric | With Recross Exit | Without Recross Exit |
|---|---|---|
| Win rate | 28.6% | 39.3% |
| Avg win | $1.56 | $4.14 |
| Avg loss | -$4.11 | -$4.30 |
| Total P&L | -$69.67 | -$27.54 |
| Sharpe | Negative | -1.02 |

Exit distribution (without recross): 75% time_stop, 18% stop_hit, 7% target_hit.

Root cause: theta decay consumed directional gains. The 65% max-profit target was almost never achievable intraday. 75% of trades bled theta until the time stop at 3:45 PM. The 53% directional accuracy at close did not translate to profitable debit spread P&L because the spreads lost value faster than price moved in the predicted direction.

**Structure 2: /MES Futures Intraday**

Target: 0.35 EM, Stop: 0.20 EM, theoretical R:R = 1.75:1.

| Metric | Value |
|---|---|
| Win rate | 46.7% (21/45) |
| Avg win | 21.53 pts ($107.67/contract) |
| Avg loss | -11.77 pts ($-58.87/contract) |
| Total P&L | 169.65 pts ($848.24/contract) |
| Profit factor | 1.60 |
| Sharpe | 1.48 |
| **Permutation test** | **p = 0.547 — FAIL** |

Exit distribution: 53% stop_hit, 47% target_hit, 0% time_stop.

Root cause: the 1.75:1 R:R structure produces positive EV at 50% random win rate (permuted mean Sharpe = 1.62). The observed 46.7% win rate was below the 50% random baseline. Positive P&L came entirely from R:R asymmetry, not directional skill. Intraday path noise meant the stop was hit before the target about as often as random, regardless of where price closed at end of day.

**Structure 3: /MES Overnight Hold**

| Horizon | Wins | N | Win Rate | Avg P&L | Binomial p |
|---|---|---|---|---|---|
| Same-day close | 29 | 44 | 65.9% | +24.4 pts | 0.0244 |
| Next-day open | 36 | 44 | 81.8% | +38.3 pts | 0.000013 |
| Next-day close | 22 | 44 | 50.0% | +24.1 pts | 0.5598 |
| T+2 close | 26 | 44 | 59.1% | +22.8 pts | 0.1456 |

The 81.8% next-day-open result was identified as a **lookahead artifact** via timing audit:

```
Signal data flow:
  1. Features use prior-day close as spot (no lookahead)
  2. GEX profile uses CURRENT-DAY EOD chain (4:00 PM snapshot)
  3. gamma_flip_level computed from day-d EOD chain
  4. Signal cannot be generated until AFTER 4:00 PM
  5. Earliest possible entry: next-day open

The 81.8% edge was the gap from same-day close to next-day
open — a window that occurs BEFORE the signal can be generated
and a position can be entered.
```

Corrected results (entry at next-day open):

| Horizon | Wins | N | Win Rate | Total P&L |
|---|---|---|---|---|
| T+1 open → T+1 close | 17 | 44 | 38.6% | -628 pts |
| T+1 open → T+2 open | 20 | 44 | 45.5% | -751 pts |
| T+1 open → T+2 close | 23 | 44 | 52.3% | -682 pts |

All horizons negative P&L after correct entry timing.

Flip level stability check: only 60% directional agreement between day-d and day-(d-1) chains. On 33% of signal days the flip level moves 25+ points between sessions. Using prior-day chain for early signal generation is not viable.

### 4.5 Root Cause of All Failures

Gamma flip mechanics express intraday during the breach session. The signal requires EOD chain data to identify the flip level accurately. By the time the signal is generated, the tradeable move has already occurred. The market prices in dealer repositioning during the same session the signal detects it. Signal horizon and trade horizon are fundamentally mismatched with available data.

### 4.6 Reactivation Conditions

**Permanently archived. Do not reopen without all three:**

1. Intraday options chain data at 5-minute resolution (institutional-grade, not available at retail)
2. A specific, testable hypothesis about real-time flip level computation not requiring EOD data
3. A new signal architecture that generates entry during the breach session, not after close

---

## 5. Infrastructure and Methodology

### 5.1 GEX Calculation

```
Per-strike GEX = OI * contract_multiplier * gamma * spot^2 * 0.01

Convention: per-$1 spot move, expressed in millions
contract_multiplier = 100 (SPX options)
OI_scaling_factor = 1e6

To convert to SpotGamma per-1% convention:
  gex_pct = gex_dollar * spot * 0.01

Validated against SpotGamma published values: 28/28 tests passing
Unit test pins formula with hand-computed values
```

### 5.2 Data Sources

| Source | Data | Tier/Plan |
|---|---|---|
| Theta Data | Options chains (EOD), greeks, OI | Options Standard |
| Theta Data | Stock intraday bars (SPY proxy for SPX) | Stocks Value |
| Polygon.io | Tick data, options chain, bid/ask | Paid tier |
| SpotGamma | GEX validation reference | Reference only |
| yfinance | Cross-asset bars (NQ, TLT, DXY) | Free (optional) |

SPX intraday bars: Theta Data index intraday endpoint requires higher tier than Options Standard. SPY 5-min bars are fetched via Stocks Value plan and scaled to SPX using the ratio of SPX daily close / SPY session open. Cached to Parquet after first fetch.

### 5.3 Validation Methodology

```
REQUIRED for any strategy before paper trading:

1. Walk-forward validation only
   Never standard train/test split for time series.
   Train on N days, test on next M days, slide forward.
   No expanding window.

2. Permutation test (p < 0.05)
   Shuffle signal dates and rerun backtest.
   1000 permutations minimum.
   Must beat random at p < 0.05.

3. Lookahead audit
   Every feature must use only data available
   at signal generation time.
   Automated audit runs before any modeling.

4. Friction test
   Strategy must survive $0.50/leg slippage
   with positive Sharpe.

5. Holdout test
   Train on first 200 days, test on remainder.
   Test Sharpe must be positive.
   Overfit ratio (train/test Sharpe) < 3.0.
```

### 5.4 Key Validation Principles

```
- Sharpe > 2.0 on < 100 trades: treat as suspicious,
  investigate before recommending any trading
- Sharpe > 1.5 on < 100 trades: note wide CI (Jobson-Korkie)
- Synthetic payoffs (fixed win/loss amounts) produce
  meaningless Sharpe — always use realistic pricing
- R:R asymmetry alone produces positive Sharpe at 50%
  random win rate — permutation test is essential
- Calibration ECE < 0.05 required, not < 0.15
- The 4 diagnostics (friction, lookahead, permutation,
  holdout) are non-negotiable gatekeepers
```

---

## 6. Bugs and Fixes Register

| # | Bug | Backtest Before | Backtest After | Root Cause | Fix | Regression Test |
|---|---|---|---|---|---|---|
| 1 | Binary backtest max loss error | Sharpe +4.40 | Sharpe -0.21 | Incorrect credit-to-max-loss ratio in binary P&L model | Replaced with Black-Scholes repricing | N/A (binary model removed) |
| 2 | Unrealistic options pricing | Sharpe -0.21 (binary) | Sharpe -1.65 (realistic) | Binary model assumed fixed credit/loss; real spreads have path-dependent P&L | Built IC simulator with BS repricing at each 5-min bar | Realistic simulator is now the default |
| 3 | Intrabar touch stop logic | 12 stop-outs (8 premature) | 0 stop-outs (post pin-filter) | Stop triggered on intrabar high/low wick, not confirmed by candle close | Changed to require N consecutive candle CLOSES beyond strike | `test_put_wick_below_but_close_above_does_not_exit` |
| 4 | Pin-too-far entries | Sharpe +1.82, breakeven $0.39/leg | Sharpe +3.28, breakeven $0.63/leg | IC centered on pin 2-3x EM from spot; short put above market price at open | Added entry filter: \|pin - spot\| <= 1.0 * EM | Filter is part of entry rule set |
| 5 | ML classifier no value | Permutation p=0.48 | Classifier removed | Features do not predict session-level IC outcome beyond rule-based filters | Removed classifier from pipeline; rule-based filters only | N/A (classifier removed) |
| 6 | Flip direction inversion | 17.8% win rate (inverted) | 53% win rate (corrected) | Generator mapped spot > flip → LONG; label defines spot >= flip → breach_dir="down" → should be SHORT | Swapped direction assignment in generator.py | `test_spot_above_flip_produces_short`, `test_spot_below_flip_produces_long`, `test_spot_exactly_at_flip_produces_short` |
| 7 | Synthetic payoffs masking P&L | Sharpe +3.01 (synthetic) | Sharpe -1.02 (debit spread realistic) | Fixed $10/$5/$1.50 payoff buckets; only 3 unique P&L values | Built debit spread simulator with BS repricing; built /MES futures simulator | 27+ unique P&L values in realistic output |
| 8 | 81.8% overnight lookahead | 81.8% WR, p=0.000013 | 38.6% WR (corrected entry) | Signal uses EOD chain (4 PM snapshot); cannot generate signal until after close; entry at next-day open, not same-day close | Timing audit documented; strategy archived | Audit is part of research record |

---

## 7. Key Lessons

### On Backtest Methodology

1. **Sharpe > 2.0 is a warning, not a celebration.** The first backtest result was Sharpe 4.40 — a methodology error. Every subsequent result above 2.0 was investigated before being trusted.

2. **Synthetic payoffs produce meaningless statistics.** Fixed win/loss amounts create artificial P&L distributions. The flip strategy showed Sharpe 3.01 with synthetic payoffs and -1.02 with realistic pricing. Always use instrument-specific simulation.

3. **R:R asymmetry alone produces positive Sharpe at random 50% win rate.** The /MES futures backtest appeared viable (Sharpe 1.48) until the permutation test revealed the observed 46.7% win rate was below the 50% random baseline. The permutation test is not optional.

4. **Intrabar vs close confirmation is a material distinction.** 8 of 12 IC stop-outs were premature exits triggered by intrabar wicks where price subsequently recovered. Stop logic must always use candle close, never intrabar high/low.

### On Signal Timing

5. **The timestamp of signal generation determines the tradeable edge.** The flip strategy's 81.8% overnight result was real — but the signal required post-close data, making the overnight gap unreachable. Always audit the exact timestamp each data dependency becomes available.

6. **A signal can be statistically significant and still untradeable.** The flip signal had p=0.024 for same-day direction and p=0.000013 for overnight gap. Both are real. Neither is tradeable with available data.

### On Strategy Development

7. **The edge is often in the structure, not the prediction.** The pin IC's edge comes from close-confirmed stops and pin-distance filtering, not from ML session selection. The classifier added zero value despite 37 features and walk-forward validation.

8. **One filter can change everything.** Adding the pin-too-far filter (one line of code) moved Sharpe from +1.82 to +3.28 and friction survival from $0.39/leg to $0.63/leg. The two worst trades in the sample were both caused by the same structural flaw.

9. **Bugs compound silently.** The flip strategy had a direction inversion that made a 53% accurate model appear to have 47% accuracy. This went undetected through the entire development period until the model was validated end-to-end. Regression tests must be added for every discovered bug.

---

## 8. Deployment Roadmap

### 8.1 Gamma Pin IC — Paper Trading (Active)

```
Current status: Paper trading
Required sample: 40 trades minimum

Checkpoint 1 (15 trades):
  Win rate >= 60%
  If fail: investigate, do not halt unless WR < 50%

Checkpoint 2 (30 trades):
  Win rate >= 63%
  Permutation test p < 0.10
  If fail: review macro overlay, check VIX regime shift

Checkpoint 3 (40 trades):
  Win rate >= 65%
  Permutation test p < 0.05
  If pass: deploy live capital at minimum size

Live capital deployment:
  Initial: 1 contract per trade
  Scale after 20 live trades with WR >= 65%
  Maximum: quarter-Kelly sizing, 2% account risk
```

### 8.2 Gamma Pin IC — Live Operation

```
Position sizing:
  Account risk per trade: 2% maximum
  Kelly fraction cap: 0.25
  Maximum concurrent positions: 2
  Daily loss limit: $2,000

Monitoring:
  Win rate < 55% over any 15-trade window → STOP
  Two sustained breach exits in one month → INVESTIGATE
  Average entry credit < $3.50 → WARNING (premium compression)
  Qualification rate < 4% for 3 months → WARNING (too rare)

Annual review:
  Rerun permutation test on full live sample
  Rerun friction test with actual execution costs
  Compare live vs backtest exit distribution
```

### 8.3 Gamma Flip — Reactivation Conditions

```
Status: PERMANENTLY ARCHIVED

Do not reopen without ALL THREE conditions met:

1. Intraday options chain data at 5-minute resolution
   Source: institutional data vendor (not retail Theta Data)
   Required fields: per-strike OI, gamma, delta at 5-min intervals
   Purpose: compute gamma flip level in real-time during session

2. Specific testable hypothesis about real-time flip level
   Must not require any data from after breach confirmation
   Must produce flip level accurate to within 10 points of EOD value
   Must be validated on historical data before forward testing

3. New signal architecture generating entry during breach session
   Entry must occur within 30 minutes of breach confirmation
   Signal must use only data available at entry time
   Must pass lookahead audit with breach-time timestamp

If all three are met: build prototype, validate on 100+ events,
require permutation test p < 0.05 before any capital deployment.
```

### 8.4 Portfolio Context

```
This strategy is a component of a multi-strategy portfolio.
Not a replacement for broad market exposure.

SPX buy and hold:     ~10-12% return, Sharpe 0.4-0.5
Gamma Pin IC:         ~8-15% return,  Sharpe 1.0-2.0 (realistic)
Correlation to SPX:   Low (profits from pinning, not direction)

Recommended allocation:
  60-70%: Broad market exposure (SPX, total market)
  20-30%: Gamma Pin IC (when live-validated)
  0%:     Gamma Flip (archived)
```
