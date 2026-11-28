"""
====================================================================
STAGE 2: CLEAN DATA
====================================================================
What this script does, in plain English:

  1. LOAD the raw CSV file we created in Stage 1.
  2. FIX the "Date" column so Python understands it's actually a
     date, not just text.
  3. REMOVE any duplicate rows (same stock, same day, appearing
     twice by accident).
  4. REMOVE any rows with missing (empty) critical values.
  5. SORT everything neatly: by stock symbol, then by date.
  6. SAVE the result as a new "cleaned" CSV file — the raw file is
     never overwritten, so we always keep the original as a backup.

Think of Stage 1 as "bringing groceries home from the market."
This stage is "washing the vegetables and throwing out anything
spoiled" — before we start cooking (analyzing) in Stage 3.
====================================================================
"""

import pandas as pd   # Our table/data-handling tool (see Stage 1)
import os             # Lets us work with file paths and folders


# ---- STEP 1: Define our file paths ----
DATA_FOLDER = "../data"
INPUT_FILE = os.path.join(DATA_FOLDER, "raw_stock_data.csv")
OUTPUT_FILE = os.path.join(DATA_FOLDER, "cleaned_stock_data.csv")


# ---- STEP 2: Load the raw data we saved in Stage 1 ----
# pd.read_csv() reads a CSV file from disk and turns it into a
# pandas DataFrame (a table we can work with in Python).
print("Loading raw data ...")
df = pd.read_csv(INPUT_FILE)
# We're naming our table "df" — short for "DataFrame." This is a
# very common nickname used in almost all pandas code, so you'll
# see it everywhere once you start reading other people's projects.

print(f"Raw data loaded: {len(df)} rows, {len(df.columns)} columns")
# len(df) = number of rows in the table.
# len(df.columns) = number of columns in the table.


# ---- STEP 3: Fix the Date column's data type ----
# When pandas reads a CSV, it doesn't automatically know that the
# "Date" column contains dates — it might just treat it as plain
# text (a "string"). pd.to_datetime() converts it into a real date
# type, which lets us later do things like "sort chronologically"
# or "calculate how many days between two dates" correctly.
#
# Our raw dates look like "2024-10-30 00:00:00+05:30". The part
# after the date (time + "+05:30" India time zone) is useless to us
# because stock data is ONE row per DAY. So we keep only the first
# 10 characters ("2024-10-30") using .str[:10], then convert that
# to a real date. This also avoids time zone conversion shifting
# dates back by one day.
df["Date"] = pd.to_datetime(df["Date"].str[:10])


# ---- STEP 4: Remove duplicate rows ----
# A "duplicate" here means the exact same stock, on the exact same
# date, appearing more than once. That shouldn't happen, but it's
# good practice to check and remove it if it does.
#
# subset=["Date", "Symbol"] tells pandas: "only look at these two
# columns to decide if two rows are duplicates" (ignore Open/High/
# etc. — if the Date+Symbol combo repeats, it's a duplicate).
before = len(df)
df = df.drop_duplicates(subset=["Date", "Symbol"])
after = len(df)
print(f"Removed {before - after} duplicate rows")


# ---- STEP 5: Remove rows with missing critical values ----
# .dropna() removes any row that has a missing (NaN/empty) value
# in the columns we list. We only check the columns we truly need
# — if "Close" price is missing, that row is useless to us.
critical_columns = ["Date", "Symbol", "Open", "High", "Low", "Close", "Volume"]

before = len(df)
df = df.dropna(subset=critical_columns)
after = len(df)
print(f"Removed {before - after} rows with missing values")


# ---- STEP 6: Sort the data neatly ----
# .sort_values() reorders rows. We sort by "Symbol" first (so all
# of HDFC Bank's rows are grouped together, then all of ICICI
# Bank's, etc.), and within each symbol, by "Date" (oldest to
# newest). This ordering makes every later calculation (like "what
# was yesterday's price?") straightforward and reliable.
df = df.sort_values(by=["Symbol", "Date"])

# After sorting, the row numbers (index) are jumbled. reset_index
# renumbers them cleanly from 0 upward. drop=True means "don't
# keep the old jumbled numbers as a new column" — just discard them.
df = df.reset_index(drop=True)


# ---- STEP 7: Quick sanity check before saving ----
# This isn't required, but it's good practice: print a short
# summary so you can visually confirm things look right before
# trusting the file for later stages.
print("\n--- Sanity Check ---")
print("Date range:", df["Date"].min(), "to", df["Date"].max())
print("Stocks included:", df["Symbol"].unique())
# .unique() lists each distinct value in a column, with no repeats
# — so this shows us every stock symbol that made it into our
# cleaned data.


# ---- STEP 8: Save the cleaned data ----
df.to_csv(OUTPUT_FILE, index=False)
print(f"\nDone! Saved {len(df)} clean rows to {OUTPUT_FILE}")
