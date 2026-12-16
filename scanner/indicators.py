from pathlib import Path
import pandas as pd
from click.globals import resolve_color_default
from jinja2.utils import missing

#project directories

BASE_DIR = Path(__file__).resolve().parent.parent
INPUT_DIR = BASE_DIR / "stocks_data"
OUTPUT_DIR = BASE_DIR / "data"/ "indicators"

TIMEFRAMES = ["5m", "15m", "30m","1h", "1d","1w"]
SYMBOLS = ["AAPL", "MSFT", "NVDA"]

def calculate_moving_averages(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calculates moving averages of stock data. EMA 20, EMA 50, and SMA 200.
    :param df:
    :return:
    """

    if "close" not in df.columns:
        raise ValueError("CSV must contain 'close' column.")

    df = df.copy()

    df["close"] = pd.to_numeric(df["close"], errors="coerce")

    if df["close"].isna().any():
        raise ValueError("Invalid or missing closing prices detected.")

    if ( df["close"] <= 0 ).any():
        raise ValueError("Non-positive closing prices detected.")


    #Exponential moving averages

    df["EMA_20"] = (
        df["close"].ewm(span=20, adjust=False, min_periods=20).mean()
    )

    df["EMA_50"] = (
        df["close"].ewm(span=50, adjust=False, min_periods=50).mean()
    )
    #Simple moving averages

    df["SMA_200"] = (
        df["close"].rolling(200, min_periods=200).mean()
    )

    return df


def calculate_rsi(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    """
    Calculate RSI using widler's smoothing method.
    :param df:
    :param perion:
    :return:
    """

    if "close" not in df.columns:
        raise ValueError("CSV must contain 'close' column.")

    df = df.copy()
    close = pd.to_numeric(df["close"], errors="coerce")

    if close.isna().any() or ( close<= 0).any():
        raise ValueError("Invalid or missing closing prices detected.")

    delta = close.diff()

    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(alpha=1/period, adjust=False, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1/period, adjust=False, min_periods=period).mean()

    rs = avg_gain/avg_loss
    rsi = 100 - ( 100/(1 + rs))

    rsi = rsi.mask((avg_loss == 0) & (avg_gain > 0), 100)
    rsi = rsi.mask((avg_gain == 0) & (avg_gain > 0), 100)
    rsi = rsi.mask((avg_loss == 0) & (avg_gain == 0), 50)

    df["RSI_14"] = rsi

    return df

def calculate_macd(
        df: pd.DataFrame,
        fast_period:int = 12,
        slow_period: int = 26,
        signal_period:int = 9
) -> pd.DataFrame:
    """
    Calculate MACD(12,26,9)
    Returns MACD Line, signal line, and histogram
    :param df:
    :param fast_period:
    :param slow_period:
    :param signal_period:
    :return:
    """

    if "close" not in df.columns:
        raise ValueError("CSV must contain 'close' column.")

    df = df.copy()
    close = pd.to_numeric(df["close"], errors="coerce")

    if close.isna().any() or ( close <= 0).any():
        raise ValueError("Invalid or missing closing prices detected.")

    if fast_period > slow_period:
        raise ValueError("Fast and Slow period cannot be greater than Slow period.")

    #Calculate fast and slow EMAs

    ema_fast = close.ewm(span=fast_period, adjust=False, min_periods=fast_period).mean()
    ema_slow = close.ewm(span=slow_period, adjust=False, min_periods=slow_period).mean()

    #MACD line
    df["MACD"] = ema_fast - ema_slow

    #Signal line

    df["MACD_SIGNAL"] = df["MACD"].ewm(
        span=signal_period, adjust=False, min_periods=signal_period
    ).mean()

    #MACD Histogram

    df["MACD_HISTOGRAM"] = (df["MACD"] - df["MACD_SIGNAL"])

    return df


def calculate_adx(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    """
    Calculate ADX, +DI and -DI using Wilder-style smoothing.
    """

    required = ["high", "low", "close"]

    for column in required:
        if column not in df.columns:
            raise ValueError(f"CSV must contain '{column}' column.")

    df = df.copy()

    for column in required:
        df[column] = pd.to_numeric(df[column], errors="coerce")

    if df[required].isna().any().any():
        raise ValueError("Invalid or missing OHLC values detected.")

    if (df[required] <= 0).any().any():
        raise ValueError("Non-positive OHLC values detected.")

    if (df["high"] < df["low"]).any():
        raise ValueError("High price cannot be lower than low price.")

    if ((df["close"] > df["high"]) |
        (df["close"] < df["low"])).any():
        raise ValueError("Close price must be between high and low.")

    high = df["high"]
    low = df["low"]
    close = df["close"]

    # Directional movement
    up_move = high.diff()
    down_move = -low.diff()

    plus_dm = pd.Series(0.0, index=df.index)
    minus_dm = pd.Series(0.0, index=df.index)

    plus_dm[(up_move > down_move) & (up_move > 0)] = (
        up_move[(up_move > down_move) & (up_move > 0)]
    )

    minus_dm[(down_move > up_move) & (down_move > 0)] = (
        down_move[(down_move > up_move) & (down_move > 0)]
    )

    # True Range
    previous_close = close.shift(1)

    true_range = pd.concat(
        [
            high - low,
            (high - previous_close).abs(),
            (low - previous_close).abs()
        ],
        axis=1
    ).max(axis=1)

    # Wilder-style smoothing
    atr = true_range.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period
    ).mean()

    smoothed_plus_dm = plus_dm.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period
    ).mean()

    smoothed_minus_dm = minus_dm.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period
    ).mean()

    atr = atr.replace(0, float("nan"))
    # Directional Indicators
    plus_di = 100 * smoothed_plus_dm / atr
    minus_di = 100 * smoothed_minus_dm / atr

    df["PLUS_DI_14"] = plus_di
    df["MINUS_DI_14"] = minus_di

    # Directional Index
    di_sum = plus_di + minus_di
    di_difference = (plus_di - minus_di).abs()

    dx = 100 * di_difference / di_sum
    dx = dx.mask(di_sum == 0, 0)

    # Average Directional Index
    df["ADX_14"] = dx.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period
    ).mean()

    return df


def calculate_volume_indicators(
    df: pd.DataFrame,
    period: int = 20
) -> pd.DataFrame:
    """
    Calculate average volume and relative volume.
    """

    if "volume" not in df.columns:
        raise ValueError("CSV must contain a volume column.")

    df = df.copy()

    df["volume"] = pd.to_numeric(
        df["volume"], errors="coerce"
    )

    if df["volume"].isna().any():
        raise ValueError("Invalid or missing volume values.")

    if (df["volume"] < 0).any():
        raise ValueError("Negative volume values detected.")

    # Average volume over the previous 20 candles,
    # excluding the current candle.
    df["AVG_VOLUME_20"] = (
        df["volume"]
        .shift(1)
        .rolling(window=period, min_periods=period)
        .mean()
    )

    # Relative volume
    df["RVOL_20"] = (
        df["volume"] / df["AVG_VOLUME_20"]
    )

    df.loc[df["AVG_VOLUME_20"] == 0, "RVOL_20"] = float("nan")

    return df

def detect_trend(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    required = [
        "close",
        "EMA_20",
        "EMA_50",
        "SMA_200",
        "RSI_14",
        "MACD",
        "MACD_SIGNAL",
        "ADX_14",
    ]

    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(f"Missing trend columns: {missing}")

    df["BULLISH_SCORE"] = 0
    df["BEARISH_SCORE"] = 0

    # Moving average direction
    df["BULLISH_SCORE"] += (df["EMA_20"] > df["EMA_50"]).astype(int)
    df["BEARISH_SCORE"] += (df["EMA_20"] < df["EMA_50"]).astype(int)

    # Long-term price direction
    df["BULLISH_SCORE"] += (df["close"] > df["SMA_200"]).astype(int)
    df["BEARISH_SCORE"] += (df["close"] < df["SMA_200"]).astype(int)

    # RSI momentum
    df["BULLISH_SCORE"] += (df["RSI_14"] > 50).astype(int)
    df["BEARISH_SCORE"] += (df["RSI_14"] < 50).astype(int)

    # MACD momentum
    df["BULLISH_SCORE"] += (df["MACD"] > df["MACD_SIGNAL"]).astype(int)
    df["BEARISH_SCORE"] += (df["MACD"] < df["MACD_SIGNAL"]).astype(int)

    # Trend strength
    df["TREND_STRENGTH"] = "Weak"
    df.loc[df["ADX_14"] >= 25, "TREND_STRENGTH"] = "Strong"
    df.loc[
        (df["ADX_14"] >= 20) & (df["ADX_14"] < 25),
        "TREND_STRENGTH"
    ] = "Moderate"

    # Direction classification
    df["TREND"] = "Developing"

    bullish = (
        (df["BULLISH_SCORE"] >= 3)
        & (df["BULLISH_SCORE"] > df["BEARISH_SCORE"])
    )

    bearish = (
        (df["BEARISH_SCORE"] >= 3)
        & (df["BEARISH_SCORE"] > df["BULLISH_SCORE"])
    )

    sideways = (
        (df["BULLISH_SCORE"] <= 2)
        & (df["BEARISH_SCORE"] <= 2)
    )

    df.loc[bullish, "TREND"] = "Bullish"
    df.loc[bearish, "TREND"] = "Bearish"
    df.loc[sideways, "TREND"] = "Sideways"

    # Do not classify rows without all required indicators
    df.loc[df[required].isna().any(axis=1), "TREND"] = "Insufficient Data"

    return df

def calculate_overall_trend(timeframe_trends: dict) -> dict:
    weights = {
        "1w": 0.30,
        "1d": 0.30,
        "1h": 0.20,
        "30m": 0.10,
        "15m": 0.07,
        "5m": 0.03,
    }

    direction_scores = {
        "Bullish": 1,
        "Sideways": 0,
        "Bearish": -1,
    }

    weighted_score = 0.0
    available_weight = 0.0

    bullish_weight = 0.0
    bearish_weight = 0.0
    sideways_weight = 0.0

    timeframes_used = []
    timeframes_excluded = []

    for timeframe, weight in weights.items():

        trend = timeframe_trends.get(timeframe)

        if trend not in direction_scores:
            timeframes_excluded.append(timeframe)
            continue

        score = direction_scores[trend]

        weighted_score += score * weight
        available_weight += weight

        if trend == "Bullish":
            bullish_weight += weight
        elif trend == "Bearish":
            bearish_weight += weight
        else:
            sideways_weight += weight

        timeframes_used.append(timeframe)

    if available_weight == 0:
        return {
            "OVERALL_TREND": "Insufficient Data",
            "OVERALL_SCORE": None,
            "BULLISH_PERCENT": None,
            "BEARISH_PERCENT": None,
            "SIDEWAYS_PERCENT": None,
            "TIMEFRAMES_USED": [],
            "TIMEFRAMES_EXCLUDED": timeframes_excluded,
        }

    overall_score = weighted_score / available_weight

    bullish_percent = bullish_weight / available_weight * 100
    bearish_percent = bearish_weight / available_weight * 100
    sideways_percent = sideways_weight / available_weight * 100

    if overall_score >= 0.50:
        overall_trend = "Bullish"
    elif overall_score >= 0.20:
        overall_trend = "Mildly Bullish"
    elif overall_score <= -0.50:
        overall_trend = "Bearish"
    elif overall_score <= -0.20:
        overall_trend = "Mildly Bearish"
    else:
        overall_trend = "Mixed / Neutral"

    return {
        "OVERALL_TREND": overall_trend,
        "OVERALL_SCORE": round(overall_score, 3),
        "BULLISH_PERCENT": round(bullish_percent, 2),
        "BEARISH_PERCENT": round(bearish_percent, 2),
        "SIDEWAYS_PERCENT": round(sideways_percent, 2),
        "TIMEFRAMES_USED": timeframes_used,
        "TIMEFRAMES_EXCLUDED": timeframes_excluded,
    }

def detect_trend_alignment(timeframe_trends: dict) -> dict:
    """
    Detect alignment between short-, medium-, and long-term trends.

    Timeframe priority:
        1w, 1d, 1h, 30m, 15m, 5m
    """

    weights = {
        "1w": 0.30,
        "1d": 0.30,
        "1h": 0.20,
        "30m": 0.10,
        "15m": 0.07,
        "5m": 0.03,
    }

    bullish = "Bullish"
    bearish = "Bearish"
    sideways = "Sideways"

    valid_trends = {}

    for tf in weights:
        trend = timeframe_trends.get(tf)

        if trend in (bullish, bearish, sideways):
            valid_trends[tf] = trend

    # Weekly, daily and hourly data are essential
    core_timeframes = ["1w", "1d", "1h"]

    missing_core = [
        tf for tf in core_timeframes
        if tf not in valid_trends
    ]

    if missing_core:
        return {
            "TREND_ALIGNMENT": "Insufficient Data",
            "ALIGNMENT_SCORE": 0.0,
            "ALIGNMENT_REASON": (
                f"Missing core timeframes: {missing_core}"
            ),
            "TIMEFRAMES_USED": list(valid_trends),
            "TIMEFRAMES_EXCLUDED": missing_core,
        }

    # Check complete bullish/bearish alignment
    all_valid_trends = list(valid_trends.values())


    if len(valid_trends) == len(weights) and all(
            t == bullish for t in all_valid_trends
    ):
        alignment = "Strong Bullish Alignment"

    elif len(valid_trends) == len(weights) and all(
            t == bearish for t in all_valid_trends
    ):
        alignment = "Strong Bearish Alignment"

    # Check bullish pullback
    elif (
        valid_trends["1w"] == bullish
        and valid_trends["1d"] in (bullish, sideways)
        and valid_trends["1h"] == bearish
    ):
        alignment = "Bullish Pullback"

    # Check bearish bounce
    elif (
        valid_trends["1w"] == bearish
        and valid_trends["1d"] in (bearish, sideways)
        and valid_trends["1h"] == bullish
    ):
        alignment = "Bearish Bounce"

    # Core timeframe alignment
    elif all(
        valid_trends[tf] == bullish
        for tf in core_timeframes
    ):
        alignment = "Bullish Alignment"

    elif all(
        valid_trends[tf] == bearish
        for tf in core_timeframes
    ):
        alignment = "Bearish Alignment"

    else:
        alignment = "Mixed / Neutral"

    # Calculate weighted alignment score
    available_weight = sum(
        weights[tf] for tf in valid_trends
    )

    score_values = {
        bullish: 1,
        sideways: 0,
        bearish: -1,
    }

    alignment_score = sum(
        weights[tf] * score_values[trend]
        for tf, trend in valid_trends.items()
    ) / available_weight

    return {
        "TREND_ALIGNMENT": alignment,
        "ALIGNMENT_SCORE": round(alignment_score, 2),
        "ALIGNMENT_REASON": (
            f"Weekly: {valid_trends['1w']}, "
            f"Daily: {valid_trends['1d']}, "
            f"Hourly: {valid_trends['1h']}"
        ),
        "TIMEFRAMES_USED": list(valid_trends),
        "TIMEFRAMES_EXCLUDED": missing_core,
    }


def calculate_trend_agreement_score(timeframe_trends):
    """
    Calculate Trend Agreement Score (TAS)
    based on weighted multi-timeframe trend agreement.
    """

    weights = {
        "1w": 30,
        "1d": 30,
        "1h": 20,
        "30m": 10,
        "15m": 7,
        "5m": 3,
    }

    bullish_weight = 0
    bearish_weight = 0
    sideways_weight = 0
    valid_weight = 0

    for timeframe, weight in weights.items():

        trend_data = timeframe_trends.get(timeframe)

        if not trend_data:
            continue

        trend = trend_data

        if trend == "Bullish":
            bullish_weight += weight
            valid_weight += weight

        elif trend == "Bearish":
            bearish_weight += weight
            valid_weight += weight

        elif trend == "Sideways":
            sideways_weight += weight
            valid_weight += weight

    # Avoid division by zero
    if valid_weight == 0:
        return {
            "TAS_SCORE": 0,
            "TAS_DIRECTION": "Insufficient Data",
            "TAS_STRENGTH": "Unavailable",
            "TAS_COVERAGE": 0,
            "BULLISH_WEIGHT": 0,
            "BEARISH_WEIGHT": 0,
            "SIDEWAYS_WEIGHT": 0,
        }

    dominant_weight = max(
        bullish_weight,
        bearish_weight
    )

    tas_score = round(
        (dominant_weight / valid_weight) * 100, 2
    )

    directional_weight = bullish_weight + bearish_weight

    if directional_weight > 0:
        dar_score = round(
            abs(bullish_weight - bearish_weight)
            /directional_weight * 100, 2
        )
    else:
        dar_score = 0

    if bullish_weight > bearish_weight:
        direction = "Bullish"

    elif bearish_weight > bullish_weight:
        direction = "Bearish"

    else:
        direction = "No Direction"

    if tas_score >= 85:
        strength = "Very Strong Agreement"
    elif tas_score >= 70:
        strength = "Strong Agreement"
    elif tas_score >= 55:
        strength = "Moderate Agreement"
    elif tas_score >= 40:
        strength = "Weak Agreement"
    else:
        strength = "Very Weak Agreement"

    if directional_weight == 0:
        dar_strength = "No Direction"
    elif dar_score >= 70:
        dar_strength = "Strong Dominance"
    elif dar_score >= 40:
        dar_strength = "Moderate Dominance"
    elif dar_score>= 20:
        dar_strength = "Weak Dominance"
    else:
        dar_strength = "Balance"

    coverage = round(valid_weight / 100 * 100, 2)

    return {
        "TAS_SCORE": tas_score,
        "TAS_DIRECTION": direction,
        "TAS_STRENGTH": strength,
        "TAS_COVERAGE": coverage,
        "BULLISH_WEIGHT": bullish_weight,
        "BEARISH_WEIGHT": bearish_weight,
        "SIDEWAYS_WEIGHT": sideways_weight,
        "DAR_SCORE": dar_score,
        "DAR_STRENGTH": dar_strength,
    }

def classify_trend_quality(overall, alignment, tas):
    """
    Classify overall trend quality using:
    Overall Trend, Trend Alignment, TAS and DAR.
    """

    overall_trend = overall.get("OVERALL_TREND", "Mixed / Neutral")

    alignment_type = alignment.get(
        "TREND_ALIGNMENT", "Mixed / Neutral"
    )

    tas_score = tas.get("TAS_SCORE", 0)
    tas_direction = tas.get("TAS_DIRECTION", "No Direction")
    tas_coverage = tas.get("TAS_COVERAGE", 0)
    dar_score = tas.get("DAR_SCORE", 0)

    sideways_percent = overall.get("SIDEWAYS_PERCENT", 0)

    classification = "Mixed / Conflicting"
    reason = ""

    # 1. Data coverage check
    if tas_coverage < 80:
        classification = "Insufficient Data"
        reason = "Insufficient timeframe coverage"

    # 2. Sideways market
    elif (
        overall_trend == "Sideways"
        or (
            sideways_percent >= 55
            and tas_direction == "No Direction"
        )
    ):
        classification = "Sideways / Consolidation"
        reason = "Sideways conditions dominate"

    # 3. Bullish structure
    elif overall_trend == "Bullish":

        if alignment_type == "Bullish Pullback":
            classification = "Bullish Pullback"
            reason = "Bullish overall structure with short-term weakness"

        elif tas_direction != "Bullish":
            classification = "Mixed / Conflicting"
            reason = "Overall bullish trend conflicts with timeframe direction"

        elif tas_score >= 70 and dar_score >= 40:
            classification = "Strong Bullish Trend"
            reason = "Strong bullish timeframe agreement and dominance"

        else:
            classification = "Weak Bullish Trend"
            reason = "Bullish trend without sufficient agreement or dominance"

    # 4. Bearish structure
    elif overall_trend == "Bearish":

        if alignment_type == "Bearish Bounce":
            classification = "Bearish Bounce"
            reason = "Bearish overall structure with short-term strength"

        elif tas_direction != "Bearish":
            classification = "Mixed / Conflicting"
            reason = "Overall bearish trend conflicts with timeframe direction"

        elif tas_score >= 70 and dar_score >= 40:
            classification = "Strong Bearish Trend"
            reason = "Strong bearish timeframe agreement and dominance"

        else:
            classification = "Weak Bearish Trend"
            reason = "Bearish trend without sufficient agreement or dominance"

    else:
        classification = "Mixed / Conflicting"
        reason = "No sufficiently clear overall trend direction"

    return {
        "TQC_CLASSIFICATION": classification,
        "TQC_REASON": reason,
    }


def generate_trend_summary(symbol, timeframe_trends):
    """Generate overall trend and alignment summary."""

    overall = calculate_overall_trend(timeframe_trends)

    alignment = detect_trend_alignment(timeframe_trends)

    confidence = classify_trend_confidence(overall)

    tas = calculate_trend_agreement_score(timeframe_trends)

    tqc = classify_trend_quality(overall, alignment, tas)

    summary = {
        "SYMBOL": symbol,
        **overall,
        **alignment,
        **confidence,
        **tas,
        **tqc,
    }
    output_dir = OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file = output_dir / f"{symbol}_trend_summary.csv"

    pd.DataFrame([summary]).to_csv(output_file, index=False)

    print(f"\n Trend summary saved to {output_file}")
    print(summary)
    return summary


def classify_trend_confidence(overall):
    """Classify overall trend strength and timeframe consensus."""

    score = abs(overall.get("OVERALL_SCORE", 0))

    overall_trend = overall.get("OVERALL_TREND", "Mixed / Neutral")

    # Overall trend strength
    if overall_trend == "Mixed / Neutral":
        strength = "Neutral"
    elif score >= 0.50:
        strength = "Strong"
    elif score >= 0.25:
        strength = "Moderate"
    elif score >= 0.10:
        strength = "Weak"
    else:
        strength = "Very Weak"

    # Directional consensus
    bullish = overall.get("BULLISH_PERCENT", 0)
    bearish = overall.get("BEARISH_PERCENT", 0)

    dominant_support = max(bullish, bearish)

    if bullish > bearish:
        dominant_direction = "Bullish"
    elif bearish > bullish:
        dominant_direction = "Bearish"
    else:
        dominant_direction = "Balanced"

    if dominant_support >= 60:
        confidence = "High"
    elif dominant_support >= 45:
        confidence = "Moderate"
    else:
        confidence = "Low"

    return {
        "OVERALL_TREND_STRENGTH": strength,
        "TREND_CONFIDENCE": confidence,
        "DOMINANT_DIRECTION": dominant_direction,
        "DIRECTIONAL_SUPPORT_PERCENT": dominant_support,
    }

def main():

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    print("="*55)
    print("AAPL MOVING AVERAGES TEST")
    print("="*55)

    success = 0

    timeframe_trends = {
        symbol : {} for symbol in SYMBOLS
    }

    for symbol in SYMBOLS:
        print("\n" + "=" * 65)
        print(f"PROCESSING SYMBOL: {symbol}")
        print("=" * 65)

        for timeframe in TIMEFRAMES:
            input_file = INPUT_DIR / f"{symbol}_{timeframe}.csv"

            if not input_file.exists():
                print(f"\nMISSING: {input_file}")
                continue

            print(f"\nProcessing {input_file}")

            try:
                df = pd.read_csv(input_file)

                # Sort data chronologically
                if "timestamp" in df.columns:
                    df["timestamp"] = pd.to_datetime(
                        df["timestamp"], utc=True
                    )
                    df = df.sort_values("timestamp").reset_index(drop=True)

                elif "timeframe" in df.columns:
                    df["timeframe"] = pd.to_datetime(
                        df["timeframe"], utc=True
                    )
                    df = df.sort_values("timeframe").reset_index(drop=True)

                result = calculate_moving_averages(df)
                result = calculate_rsi(result)
                result = calculate_macd(result)
                result = calculate_adx(result)
                result = calculate_volume_indicators(result)
                result = detect_trend(result)

                print("Calculated columns:", result.columns.tolist())

                # Save output using the current symbol
                output_file = OUTPUT_DIR / f"{symbol}_{timeframe}_indicators.csv"

                result.to_csv(output_file, index=False)

                latest = result.iloc[-1]

                timeframe_trends[symbol][timeframe] = latest["TREND"]

                print(f"EMA 20: {latest['EMA_20']}")
                print(f"EMA 50: {latest['EMA_50']}")
                print(f"SMA 200: {latest['SMA_200']}")
                print(f"RSI 14: {latest['RSI_14']}")
                print(f"MACD: {latest['MACD']}")
                print(f"MACD SIGNAL: {latest['MACD_SIGNAL']}")
                print(f"MACD_Histogram: {latest['MACD_HISTOGRAM']}")
                print(f"PLUS DI 14: {latest['PLUS_DI_14']}")
                print(f"MINUS DI 14: {latest['MINUS_DI_14']}")
                print(f"ADX 14: {latest['ADX_14']}")
                print(f"Volume: {latest['volume']}")
                print(f"Avg Volume: {latest['AVG_VOLUME_20']}")
                print(f"RVOL 20: {latest['RVOL_20']}")
                print(f"BULLISH_SCORE: {latest['BULLISH_SCORE']}")
                print(f"BEARISH_SCORE: {latest['BEARISH_SCORE']}")
                print(f"TREND_STRENGTH: {latest['TREND_STRENGTH']}")
                print(f"TREND: {latest['TREND']}")
                print(f"Saved: {output_file}")

                success += 1

            except Exception as exc:
                print(f"ERROR: {type(exc).__name__}: {exc}")


    print("\n" + "="*55)
    print("MULTI-TIMEFRAME TREND ANALYSIS")
    print("="*55)
    for symbol in SYMBOLS:
        summary = generate_trend_summary(symbol, timeframe_trends[symbol])

    print("\n" + "="*55)
    expected = len(SYMBOLS) * len(TIMEFRAMES)
    print(f"COMPLETED: {success}/{expected} timeframes")
    print("="*55)

if __name__ == "__main__":
    main()