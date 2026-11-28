"""
====================================================================
STAGE 1: FETCH DATA
====================================================================
What this script does, in plain English:

  1. We make a LIST of bank stocks we care about (+ the Nifty Bank
     index, which we use as our "benchmark" / point of comparison).
  2. For each one, we ASK Yahoo Finance (via the yfinance library)
     for its daily price history.
  3. We STACK all of that into one big table (DataFrame).
  4. We SAVE that table to a CSV file on your computer, so later
     scripts (cleaning, analysis, AI insights) can read it.

Think of this script as "go to the market and bring back the
groceries (raw data)." We are NOT cooking (analyzing) anything yet
— that happens in later stages.
====================================================================
"""

# ---- STEP 0: Import the tools (libraries) we need ----
# "import" just means "bring this pre-written toolbox into my script
# so I can use its features."

import yfinance as yf   # yfinance = our tool for fetching stock data.
                         # We're giving it the nickname "yf" so we
                         # don't have to type "yfinance" every time.

import pandas as pd     # pandas = our tool for working with tables
                         # of data. Nicknamed "pd" by convention —
                         # almost every Python data project does this.

import os                # os = lets our script interact with the
                         # computer's file system (e.g., check if a
                         # folder exists, create one if not).

import time              # time = lets our script wait a few seconds between retries

from datetime import datetime
# This lets us grab "today's date" — useful for logging when we
# fetched the data.


# ---- STEP 1: Define WHICH stocks we want ----
# A Python "list" is just an ordered collection of items, written
# inside square brackets [ ], separated by commas.
#
# Each ticker below ends in ".NS" — that suffix tells yfinance
# "this stock trades on India's National Stock Exchange (NSE)."
# Without ".NS", yfinance would look for a US stock with that name
# instead, and it would fail to find these.

BANK_STOCKS = [
    "HDFCBANK.NS",   # HDFC Bank
    "ICICIBANK.NS",  # ICICI Bank
    "KOTAKBANK.NS",  # Kotak Mahindra Bank
    "AXISBANK.NS",   # Axis Bank
    "SBIN.NS",       # State Bank of India (SBI)
    "INDUSINDBK.NS", # IndusInd Bank
    "BANKBARODA.NS", # Bank of Baroda
    "PNB.NS",        # Punjab National Bank
    "IDFCFIRSTB.NS", # IDFC First Bank
    "AUBANK.NS",     # AU Small Finance Bank
]

# This is our "benchmark" — the Nifty Bank index itself.
# We'll compare individual stocks against this later, to answer
# "is this stock doing better or worse than banks overall?"
BENCHMARK = "^NSEBANK"

# We combine the two lists into one, using the "+" operator.
# In Python, "+" between two lists just glues them together.
ALL_SYMBOLS = BANK_STOCKS + [BENCHMARK]


# ---- STEP 2: Define WHERE to save the data ----
# This is just a variable holding a file path (a string of text).
# "../data/" means "go up one folder, then into the data folder."
DATA_FOLDER = "../data"
OUTPUT_FILE = os.path.join(DATA_FOLDER, "raw_stock_data.csv")
# os.path.join() safely combines folder + filename into one path,
# handling the "/" for us correctly on any operating system.


# ---- STEP 3: Write a FUNCTION to fetch one stock's data ----
# A "function" is a reusable mini-recipe. We define it once with
# "def function_name(inputs):" and can call it many times later.
#
# This function takes ONE ticker symbol as input, and gives back
# (returns) a table of that stock's price history.

def fetch_one_stock(ticker_symbol):
    """
    Fetches historical daily price data for a single stock.

    Input:  ticker_symbol (text) — e.g. "HDFCBANK.NS"
    Output: a pandas DataFrame (table) with columns like
            Open, High, Low, Close, Volume — one row per day.
    """

    print(f"Fetching data for {ticker_symbol} ...")
    # The f"..." is called an "f-string" — it lets us insert a
    # variable's value directly into a text message. This just
    # prints a friendly status update to the screen as we go.

    # yf.Ticker(...) creates a "connection" to that specific stock.
    stock = yf.Ticker(ticker_symbol)

    # .history(...) asks Yahoo Finance for the actual price data.
    # period="2y" means "give me the last 2 years of daily data."
    #
    # RETRY LOOP: on GitHub's computers, Yahoo sometimes answers with an
    # EMPTY table (it is busy, or throttling requests). So we try up to
    # 3 times, waiting a bit longer each time, before giving up.
    history_table = None
    for attempt in range(1, 4):
        try:
            history_table = stock.history(period="2y", interval="1d")
        except Exception as error:      # any network hiccup lands here
            print(f"  Problem on try {attempt} of 3: {error}")
            history_table = None
        if history_table is not None and len(history_table) > 0:
            break                       # got real data, stop retrying
        print(f"  No data on try {attempt} of 3. Waiting {attempt * 5} seconds ...")
        time.sleep(attempt * 5)

    # Still nothing after 3 tries? STOP with an error. This makes the whole
    # GitHub run turn red, so you notice, instead of quietly publishing
    # old or empty data.
    if history_table is None or len(history_table) == 0:
        raise RuntimeError(f"No data came back for {ticker_symbol}. Yahoo may be down or blocking us.")

    # The table we get back doesn't say WHICH stock it belongs to
    # (once we combine multiple stocks together, we'd lose track).
    # So we add a new column called "Symbol" and fill every row
    # with the ticker name, like a name tag.
    history_table["Symbol"] = ticker_symbol

    # "return" sends this table back to whoever called the function.
    return history_table


# ---- STEP 4: Fetch data for EVERY stock in our list ----
# We'll collect each stock's table into a Python list first,
# then glue them all into one big table at the end.

all_tables = []  # an empty list — we'll add each stock's table here

# A "for loop" repeats the indented code once for every item in a
# list. Here, "symbol" is a temporary variable that takes on each
# ticker's value, one at a time, as the loop runs.
for symbol in ALL_SYMBOLS:
    one_stock_table = fetch_one_stock(symbol)
    all_tables.append(one_stock_table)
    # .append() adds one item to the end of a list.


# ---- STEP 5: Combine all individual tables into one big table ----
# pd.concat() = pandas' way of "stacking" multiple tables on top of
# each other (like stapling several spreadsheets into one).
combined_table = pd.concat(all_tables)

# Right now, the "date" is stored as the table's index (row label)
# rather than a normal column. reset_index() turns it into a
# regular column named "Date", which is easier to work with later.
combined_table = combined_table.reset_index()


# ---- STEP 6: Save the combined table to a CSV file ----
# First, make sure the "data" folder actually exists.
# os.makedirs(..., exist_ok=True) creates the folder if missing,
# and does nothing (no error) if it already exists.
os.makedirs(DATA_FOLDER, exist_ok=True)

# .to_csv() writes our table out to a CSV file (a simple, universal
# spreadsheet format that Excel, Tableau, and Python can all read).
# index=False means "don't write pandas' internal row numbers into
# the file" — we don't need them.
combined_table.to_csv(OUTPUT_FILE, index=False)

print(f"\nDone! Saved {len(combined_table)} rows to {OUTPUT_FILE}")
print(f"Fetched on: {datetime.now()}")
