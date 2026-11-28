"""
====================================================================
STAGE 3: TRANSFORM DATA  (create the risk metrics)
====================================================================
What this script does, in plain English:

  1. LOAD the cleaned CSV from Stage 2.
  2. CREATE new columns that measure risk:
        - Daily_Return     : how much the price changed today (%)
        - Volatility_7d    : how "jumpy" the last 7 trading days were
        - Volatility_30d   : how "jumpy" the last 30 trading days were
        - Return_ZScore    : is today's move unusual FOR THIS STOCK?
        - Volume_Ratio     : is today busier than normal?
        - Drawdown_Pct     : how far below its recent peak is the price?
        - Anomaly_Flag     : True if today looks unusual (needs a look)
  3. SAVE the result as a new CSV (Tableau will read this one).

Stage 1 = bring groceries home.   Stage 2 = wash them.
Stage 3 = COOK. The raw prices become real insight here.
====================================================================
"""

import pandas as pd   # our table-handling tool
import os             # file path helper


# ---- STEP 1: Settings (all the "knobs" you can tweak, in one place) ----
# Keeping settings at the TOP of a script is good practice: if you
# later want a 14-day window instead of 7, you change ONE number
# here instead of hunting through the whole file.

DATA_FOLDER = "../data"
INPUT_FILE = os.path.join(DATA_FOLDER, "cleaned_stock_data.csv")
OUTPUT_FILE = os.path.join(DATA_FOLDER, "transformed_stock_data.csv")

BENCHMARK = "^NSEBANK"        # the Nifty Bank index (our comparison point)

SHORT_WINDOW = 7              # "recent" = last 7 trading days
LONG_WINDOW = 30              # "medium term" = last 30 trading days
VOLUME_WINDOW = 20            # normal volume = average of last 20 days
DRAWDOWN_WINDOW = 90          # "recent peak" = highest price in last 90 days

MIN_HISTORY = 10              # need at least 10 past days before we judge
                              # whether today is "unusual"

RETURN_Z_THRESHOLD = 2.5      # |z-score| above this = unusual price move
VOLUME_RATIO_THRESHOLD = 2.5  # volume above 2.5x normal = unusual activity


# ---- STEP 2: Load the cleaned data ----
print("Loading cleaned data ...")
df = pd.read_csv(INPUT_FILE)

# CSV files store dates as plain text, so we convert the Date column
# back into a real date type (same idea as Stage 2).
df["Date"] = pd.to_datetime(df["Date"])

# We only need these 7 columns. "Dividends" and "Stock Splits" are
# mostly zeros and not useful for our risk analysis, so we drop them
# by simply selecting only the columns we want to keep.
df = df[["Date", "Symbol", "Open", "High", "Low", "Close", "Volume"]]

# Sort again to be safe: grouped by stock, oldest -> newest date.
# Rolling calculations ONLY make sense if rows are in time order.
df = df.sort_values(by=["Symbol", "Date"]).reset_index(drop=True)
print(f"Loaded {len(df)} rows")


# ---- STEP 3: Daily Return ----
# groupby("Symbol") splits the table into one mini-table per stock,
# so each stock is calculated separately (HDFC never mixes with ICICI).
#
# .pct_change() = "percentage change from the previous row."
#   (today's Close - yesterday's Close) / yesterday's Close
# We multiply by 100 to show it as a normal percentage (2.0, not 0.02).
#
# The very first row of each stock has no "yesterday", so its
# return is empty (NaN). That's expected and fine.
df["Daily_Return"] = df.groupby("Symbol")["Close"].pct_change() * 100


# ---- STEP 4: Rolling Volatility ("jumpiness score") ----
# .transform(...) runs a calculation on each stock's mini-table and
# puts the answers back in the correct rows of our big table.
#
# lambda s: ...  is a tiny one-line function. "s" stands for "the
# column of one stock." We say: take a rolling window of N days, and
# measure how spread out (.std = standard deviation) the returns are.
#
# The first 6 days of each stock stay empty for the 7-day version —
# there aren't yet 7 days of history to measure. Totally normal.
df["Volatility_7d"] = df.groupby("Symbol")["Daily_Return"].transform(
    lambda s: s.rolling(SHORT_WINDOW).std()
)
df["Volatility_30d"] = df.groupby("Symbol")["Daily_Return"].transform(
    lambda s: s.rolling(LONG_WINDOW).std()
)


# ---- STEP 5: Return Z-Score ("is today's move unusual?") ----
# Idea: compare today's return to this stock's own recent "normal."
#
#   z-score = (today's return - normal return) / normal jumpiness
#
# "Normal" = the average of the PAST 30 days.
# .shift(1) moves everything down one row, so the baseline uses
# only YESTERDAY and earlier — NOT today. (If today were included
# in its own baseline, a crazy day would partly hide itself.)
# min_periods=MIN_HISTORY means: start judging once we have at
# least 10 past days, instead of waiting for a full 30.
normal_return = df.groupby("Symbol")["Daily_Return"].transform(
    lambda s: s.rolling(LONG_WINDOW, min_periods=MIN_HISTORY).mean().shift(1)
)
normal_jumpiness = df.groupby("Symbol")["Daily_Return"].transform(
    lambda s: s.rolling(LONG_WINDOW, min_periods=MIN_HISTORY).std().shift(1)
)
df["Return_ZScore"] = (df["Daily_Return"] - normal_return) / normal_jumpiness


# ---- STEP 6: Volume Ratio ("is today busier than normal?") ----
# normal_volume = average volume of the previous 20 days (again
# shifted by 1 so today isn't part of its own comparison).
# Ratio = today's volume / normal volume.
#   1.0 = normal day,  3.0 = three times busier than usual.
normal_volume = df.groupby("Symbol")["Volume"].transform(
    lambda s: s.rolling(VOLUME_WINDOW, min_periods=MIN_HISTORY).mean().shift(1)
)
df["Volume_Ratio"] = df["Volume"] / normal_volume


# ---- STEP 7: Drawdown ("how far below the recent peak?") ----
# recent_peak = the highest Close price in the last 90 days.
# min_periods=1 lets it work from day one (using whatever history exists).
recent_peak = df.groupby("Symbol")["Close"].transform(
    lambda s: s.rolling(DRAWDOWN_WINDOW, min_periods=1).max()
)
# Drawdown = how far today's price is below that peak, in percent.
# It is 0 when the price IS at its peak, and negative when below it.
df["Drawdown_Pct"] = (df["Close"] / recent_peak - 1) * 100


# ---- STEP 8: Anomaly Flags ----
# .abs() ignores the +/- sign: a -4 z-score (big DROP) is just as
# unusual as +4 (big JUMP), so we check the size, not the direction.
#
# Comparisons like  >  give True/False for every row.
# Rows with empty (NaN) values simply give False — no crash.
df["Return_Anomaly"] = df["Return_ZScore"].abs() > RETURN_Z_THRESHOLD
df["Volume_Anomaly"] = df["Volume_Ratio"] > VOLUME_RATIO_THRESHOLD

# The "|" symbol means OR. A day is flagged if EITHER check is True.
df["Anomaly_Flag"] = df["Return_Anomaly"] | df["Volume_Anomaly"]


# ---- STEP 9: Label each row as "Stock" or "Index" ----
# Handy later in Tableau: lets us filter the benchmark in or out.
df["Asset_Type"] = df["Symbol"].apply(
    lambda sym: "Index" if sym == BENCHMARK else "Stock"
)


# ---- STEP 10: Tidy up the numbers ----
# Long decimals like 1.23456789012 are ugly. Round to 4 places.
numeric_columns = [
    "Daily_Return", "Volatility_7d", "Volatility_30d",
    "Return_ZScore", "Volume_Ratio", "Drawdown_Pct",
]
df[numeric_columns] = df[numeric_columns].round(4)


# ---- STEP 11: Quick summary so you can check the results ----
print("\n--- Summary ---")
print("Total rows:", len(df))
print("Flagged anomaly days:", int(df["Anomaly_Flag"].sum()))
# .sum() on True/False counts the Trues (True = 1, False = 0).

print("\nAnomaly days per stock:")
print(df.groupby("Symbol")["Anomaly_Flag"].sum())


# ---- STEP 12: Save ----
df.to_csv(OUTPUT_FILE, index=False)
print(f"\nDone! Saved to {OUTPUT_FILE}")
