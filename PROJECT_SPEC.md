V1.0 rules (EURUSD only)

Asian session

Time: 00:00–06:00 London

Record:

AS_high

AS_low

AS_range

London trade window

08:00–10:00 London

Filters

Skip day if AS_range < 20 pips

Skip day if AS_range > 30 pips

Max 1 trade per direction

Entry

Sweep below AS_low by ≥ 2 pips

Reclaim close above AS_low within 3 candles

Enter at next candle open

Entry must be at least 30 minutes after trade start

(Short = mirror)

Stop

Beyond sweep extreme + 2 pips

Target

Single TP at AS_mid
(We keep it simple first)

Strategy v2 target

Long: AS_high

Short: AS_low

Risk

Fixed 0.25% per trade

Execution assumption: spread-only, 5-digit pricing, conservative SL-first on ambiguous candles

Max trades: max 2 trades/day total (1 long, 1 short)

Strategy parameters
AS_RANGE_MIN_PIPS = 20

AS_RANGE_MAX_PIPS = 30

MIN_ENTRY_MINUTES_FROM_TRADE_START = 30

PIP_SIZE = 0.0001 (default; set via cfg/env to support non-EURUSD pip sizes)

Strategy v3 (London breakout continuation)

Entry (London trade window 08:00-10:00 London)

Long: price breaks above AS_high by BREAKOUT_PIPS, then holds for HOLD_BARS consecutive closes above that breakout level.
Enter at the close of the confirming bar.

Short: mirror below AS_low.

Stop

Long: AS_high - SL_BUFFER_PIPS
Short: AS_low + SL_BUFFER_PIPS

Target

TP_R * risk distance (R-multiple from entry to stop)

Filters

Respect AS_RANGE_MIN_PIPS / AS_RANGE_MAX_PIPS

Strategy v4 (London momentum pullback continuation)

Entry (London trade window 08:00-10:00 London)

Impulse candle: body_pips >= IMPULSE_MIN_PIPS and body_frac >= IMPULSE_BODY_MIN_FRAC.

After impulse, wait up to MAX_PULLBACK_BARS for pullback:
price retraces at least PULLBACK_FRAC of the impulse body.

After pullback, enter on the first bar that confirms continuation
(close back in impulse direction).

Stop

Beyond pullback/impulse extreme + SL_BUFFER_PIPS

Target

TP_R * risk distance (R-multiple from entry to stop)

Entry timing

Respect MIN_ENTRY_MINUTES_FROM_TRADE_START

Strategy v5 (intraday micro-range mean-reversion)

Uses rolling micro-range computed from last MICRO_LOOKBACK_BARS inside TRADE_WINDOW.
R_high = max(high), R_low = min(low) in lookback.
Filter range between MICRO_RANGE_MIN_PIPS and MICRO_RANGE_MAX_PIPS.

Entry

If price breaks above R_high + SWEEP_PIPS then closes back at/below R_high
within MICRO_RECLAIM_BARS, enter short at reclaim close.

If price breaks below R_low - SWEEP_PIPS then closes back at/above R_low
within MICRO_RECLAIM_BARS, enter long at reclaim close.

Stop

Beyond sweep extreme + SL_BUFFER_PIPS.

Target

TP_R * risk distance (R-multiple from entry to stop).

Limits

Respect MIN_ENTRY_MINUTES_FROM_TRADE_START, COOLDOWN_BARS between entries,
and MAX_TRADES_PER_DAY.

Strategy v6 (London morning range -> NY sweep reclaim fade)

Range session: LONDON_RANGE_SESSION (08:00-11:00).
Trade session: NY_SESSION (13:00-16:00).

Use the same sweep/reclaim rules and config keys as Strategy v2:
AS_RANGE_MIN_PIPS, AS_RANGE_MAX_PIPS, SWEEP_MIN_PIPS, SWEEP_MAX_PIPS,
RECLAIM_EXACT_BARS, RECLAIM_MIN_BARS, PIP_SIZE, spread add.

CE structured v5 (pullback continuation)

Contraction/compression window: 06:00-08:00 London
Expansion window: 08:00-12:00 London

Filters

comp_pct_adr_quartile must be Q1
first_break_time_min > 20

Entry

Detect first break of comp_high/comp_low (same as v4).
After first break, compute impulse extreme within 120 minutes.
Require impulse >= +1R, where 1R = comp_range_pips from break level.
Wait for >=50% pullback of impulse.
Enter on reclaim after pullback:
Long: close breaks above pullback pivot (pullback bar high).
Short: close breaks below pullback pivot (pullback bar low).

Stop

Beyond pullback swing extreme plus buffer = 0.1 * comp_range_pips.

Target

TP at +2R from entry.
Optional TP1 partial at +1R with SL moved to BE (config flag).

Strategy v7 (Asian/London adaptive stops + regimes)

Range session: Asia 00:00-06:00 London
Trade window: 08:00-10:00 London

Filters

Respect AS_RANGE_MIN_PIPS / AS_RANGE_MAX_PIPS
Skip day if prior day true range pips > PRIOR_DAY_RANGE_MAX_PIPS
Optional volatility ratio filter: basis_value / median(lookback history) >= VOL_RATIO_MIN

Volatility regime

Use ADR20 if available, else rolling ATR
Classify low/normal/high via terciles on rolling window (VOL_REGIME_LOOKBACK_DAYS)

Stop

sl_pips = max(MIN_SL_PIPS, K_ASIA * as_range_pips, K_ATR * atr_pips)
Cap at MAX_SL_PIPS

Target

Long: AS_high
Short: AS_low

TP_MODE

R: target = entry +/- TP_R * sl_pips
AS_LEVEL: target = AS_high / AS_low

Risk

MAX_TRADES_PER_DAY
If realized_r <= -DAILY_LOSS_LIMIT_R then no more trades

Strategy v8 (Asia compression breakout)

Compression filter (hard skip)

Session window: Asia 00:00-06:00 London (same as v7).
asia_range_pips = (asia_high - asia_low) / pip_size (mid prices).

Require all:
AS_RANGE_MIN_PIPS <= asia_range_pips <= AS_RANGE_MAX_PIPS
asia_range_pips <= K_ASIA_ATR * atr_pips
If ATR is unavailable for the day, skip the day.

Breakout entry

Trade window: London 08:00-10:00 London.
Long trigger: bar.high >= asia_high + BREAKOUT_PIPS * pip_size
Short trigger: bar.low <= asia_low - BREAKOUT_PIPS * pip_size
First trigger in time wins; one trade per day.
Entry at trigger price (breakout level). No reclaim/confirmation.

Stop

Long: asia_low - SL_BUFFER_PIPS * pip_size
Short: asia_high + SL_BUFFER_PIPS * pip_size

SL distance clamp (hard skip)
min_sl_pips <= abs(entry - sl) / pip_size <= max_sl_pips

Target

TP_R * risk distance (R-multiple from entry to stop).

Defaults

AS_RANGE_MIN_PIPS = 10
AS_RANGE_MAX_PIPS = 22
K_ASIA_ATR = 0.55
BREAKOUT_PIPS = 1.5
SL_BUFFER_PIPS = 0.5
MIN_SL_PIPS = 8
MAX_SL_PIPS = 35
TP_R = 1.8
MAX_TRADES_PER_DAY = 1

Strategy v9 (London continuation: breakout -> pullback -> continuation)

Session anchors

Use Asia range from AS_high/AS_low.
Trade window: London 08:00-10:00.

Filters

Require AS_RANGE_MIN_PIPS <= asia_range_pips <= AS_RANGE_MAX_PIPS.
Optional HTF filter (same runner controls as v7):
HTF_FILTER, HTF_MODE (gate/veto), HTF_BUFFER_PIPS, H1_BIAS_MAP.
Gate: require setup direction aligned with HTF bias; neutral blocks.
Veto: block only when setup is against HTF bias; neutral allowed.

Breakout impulse

Long candidate when a London bar closes above AS_high + C_BREAK_MIN_PIPS.
Short candidate when a London bar closes below AS_low - C_BREAK_MIN_PIPS.
Require impulse body fraction >= C_IMPULSE_BODY_MIN_FRAC.

Pullback validation

After breakout, evaluate up to C_PULLBACK_MAX_BARS pullback bars.
Long invalid if any pullback close < AS_high.
Short invalid if any pullback close > AS_low.
Reject when pullback retrace exceeds C_RETRACE_MAX_FRAC of breakout impulse.

Continuation entry

Long entry when a subsequent bar breaks above pullback high (entry at pullback high).
Short entry when a subsequent bar breaks below pullback low (entry at pullback low).

Risk model

Stop at pullback extreme.
Require MIN_SL_PIPS <= stop distance <= MAX_SL_PIPS.
Target at C_TP_R * risk distance.

Limits

MAX_TRADES_PER_DAY (default 1).

Strategy v10 (NY momentum pullback)

Trade window

New York local 08:30-11:30 (DST-safe via America/New_York conversion).

Impulse detection

Scan first NY_LOOKBACK_BARS bars in window and take first valid impulse bar:
bullish (close > open) or bearish (close < open),
range >= NY_IMPULSE_MIN_PIPS and body fraction >= NY_IMPULSE_BODY_MIN_FRAC.

Pullback and continuation

After impulse, observe up to NY_PULLBACK_MAX_BARS pullback bars.
Compute retrace from impulse close to pullback extreme relative to impulse open->close move.
Reject setup when retrace_frac > NY_PULLBACK_FRAC_MAX.
Enter on break of pullback extreme (long: above pullback high, short: below pullback low)
within NY_ENTRY_CONFIRM_BARS after pullback completion.

Risk and exits

Stop at pullback extreme.
Require MIN_SL_PIPS <= sl_pips <= MAX_SL_PIPS.
Target uses TP_R from global config:
long TP = entry + TP_R * (entry - SL),
short TP = entry - TP_R * (SL - entry).

Optional HTF filter

If HTF_FILTER is enabled and H1_BIAS_MAP is provided, apply HTF_MODE gate/veto logic
at entry time and attach htf_bias/htf_mode in trade metadata.

Defaults

NY_IMPULSE_MIN_PIPS = 8.0
NY_IMPULSE_BODY_MIN_FRAC = 0.6
NY_LOOKBACK_BARS = 6
NY_PULLBACK_MAX_BARS = 4
NY_PULLBACK_FRAC_MAX = 0.55
NY_ENTRY_CONFIRM_BARS = 1
TP_R = 1.8
MIN_SL_PIPS = 8.0
MAX_SL_PIPS = 35.0
MAX_TRADES_PER_DAY = 1

Strategy v11 (Intraday ATR expansion)

Trade window

London trade window 08:00-10:00 London.

ATR (intraday M5)

Compute TrueRange per bar:
max(high - low, abs(high - prev_close), abs(low - prev_close)).
ATR is a rolling mean of TrueRange over ATR_PERIOD, computed locally.
Only compute ATR when enough history exists.

Impulse

Find first London bar where:
- direction is bullish (close > open) or bearish (close < open)
- bar range >= K_ATR_EXPANSION * atr
- body fraction >= 0.6

Entry/exit

Long entry on break above impulse high.
Short entry on break below impulse low.
Stop at opposite side of impulse bar.
Require MIN_SL_PIPS <= sl_pips <= MAX_SL_PIPS.
Target uses TP_R:
long TP = entry + TP_R * (entry - SL),
short TP = entry - TP_R * (SL - entry).

HTF filter

If HTF_FILTER enabled, apply v7-style HTF gate/veto using H1_BIAS_MAP.
Gate allows only aligned direction.
Veto blocks opposite direction.

Defaults

ATR_PERIOD = 50
K_ATR_EXPANSION = 2.0
TP_R = 1.8
MIN_SL_PIPS = 8.0
MAX_SL_PIPS = 40.0
MAX_TRADES_PER_DAY = 1

Strategy v12 (H1 trend pullback continuation)

Step 1 — H1 trend

Load H1 candles for current symbol.
Compute EMA(H1_EMA_PERIOD).
Long if close > EMA; short if close < EMA.

Step 2 — H1 pullback

For long trend: pullback exists if last H1_PULLBACK_MIN_CANDLES are bearish.
For short trend: last H1_PULLBACK_MIN_CANDLES are bullish.
If no pullback, no trade.

Step 3 — Entry on M5

After pullback detected:
Long: enter when M5 breaks above previous M5 high.
Short: enter when M5 breaks below previous M5 low.

Step 4 — Stop & target

Long SL = lowest low of pullback H1 candles.
Short SL = highest high of pullback H1 candles.
Require MIN_SL_PIPS <= sl_pips <= MAX_SL_PIPS.
TP = entry +/- TP_R * risk.

Defaults

H1_EMA_PERIOD = 200
H1_PULLBACK_MIN_CANDLES = 2
MIN_SL_PIPS = 15
MAX_SL_PIPS = 200
MAX_TRADES_PER_DAY = 1

Strategy v13 (H1 trend + M5 sweep reclaim continuation)

Step 1 - H1 trend

Compute H1 EMA and ATR.
Long if H1 close > EMA and EMA slope over EMA_SLOPE_LOOKBACK_H1 is positive.
Short if H1 close < EMA and EMA slope is negative.
Require abs(H1 close - EMA) >= MIN_TREND_DIST_ATR * ATR.

Step 2 - M5 sweep and reclaim

Use last M5_LOOKBACK_BARS ending at eval time.
Long: sweep when a bar low is below reference low by SWEEP_BUFFER_PIPS.
Reclaim when close (or wick if RECLAIM_MODE=wick) is back above reference low
within MAX_ENTRY_DELAY_BARS. Enter at reclaim close.
Short: mirror above reference high and reclaim below.

Step 3 - Risk

Long stop = sweep low - SL_BUFFER_PIPS.
Short stop = sweep high + SL_BUFFER_PIPS.
Require MIN_SL_PIPS <= sl_pips <= MAX_SL_PIPS.
Target uses TP_R * risk distance.

Step 4 - Timing and limits

Skip entries that occur within MIN_MINUTES_BEFORE_TIME_EXIT of 23:55 UTC.
Apply COOLDOWN_H1_BARS between entries.
MAX_TRADES_PER_DAY default 1.
Evaluation time: evaluate once at the latest eligible time (latest closed M5 / day_end_ts).
Signal age: reject entries older than MAX_SIGNAL_AGE_MINUTES relative to eval time.

Defaults

H1_EMA_PERIOD = 200
H1_ATR_PERIOD = 14
EMA_SLOPE_LOOKBACK_H1 = 12
MIN_TREND_DIST_ATR = 0.2
COOLDOWN_H1_BARS = 6
M5_LOOKBACK_BARS = 96
SWEEP_BUFFER_PIPS = 0.2
RECLAIM_MODE = close
ENTRY_MODE = market
MAX_ENTRY_DELAY_BARS = 12
TP_R = 1.8
MIN_SL_PIPS = 6
MAX_SL_PIPS = 40
SL_BUFFER_PIPS = 0.2
MIN_MINUTES_BEFORE_TIME_EXIT = 60
MAX_TRADES_PER_DAY = 1
