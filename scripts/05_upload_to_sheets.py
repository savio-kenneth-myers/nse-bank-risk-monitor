"""
====================================================================
STAGE 5: UPLOAD TO GOOGLE SHEETS
====================================================================
What this script does, in plain English:

  1. LOG IN to Google as our "robot" (a service account).
  2. OPEN our Google Sheet.
  3. COPY our data into it, in two tabs:
        - "stock_data" : the transformed table from Stage 3
        - "insights"   : the daily AI briefs from Stage 4
  4. Each run REPLACES the old contents, so the sheet always shows
     the latest data (no duplicates piling up).

WHY GOOGLE SHEETS?
  Tableau Public can't see files on your laptop, but it CAN read a
  Google Sheet and refresh itself from it automatically (once a day).
  The sheet is the "bridge" between our pipeline and the dashboard.

SETUP NEEDED (one time): a Google Cloud service account + a shared
sheet. See the step-by-step instructions in our chat.
====================================================================
"""

import os                  # file paths + environment variables
import sys                 # lets us stop the script with an "error" signal
import json                # reads JSON text (the robot's key is a JSON file)
import pandas as pd        # table handling
import gspread             # the library that talks to Google Sheets


# ---- STEP 1: Settings ----
DATA_FOLDER = "../data"
STOCK_FILE = os.path.join(DATA_FOLDER, "transformed_stock_data.csv")
INSIGHTS_FILE = os.path.join(DATA_FOLDER, "daily_insights.csv")

# The Sheet ID is the long code inside your sheet's web address:
#   https://docs.google.com/spreadsheets/d/  THIS_LONG_CODE  /edit
# Paste yours between the quotes below. (The script also accepts it
# from an environment variable called GOOGLE_SHEET_ID, which we'll
# use later when the pipeline runs automatically on GitHub.)
SHEET_ID = os.environ.get("GOOGLE_SHEET_ID", "PASTE_YOUR_SHEET_ID_HERE")

# Where the robot's secret key file lives (downloaded from Google Cloud).
# "../" means "one folder up", so it sits in the main project folder.
CREDENTIALS_FILE = "../service_account.json"

# Names of the two tabs (worksheets) inside the Google Sheet.
STOCK_TAB = "stock_data"
INSIGHTS_TAB = "insights"


# ---- STEP 2: FUNCTION to log in and open the sheet ----
def connect():
    """Logs in as the robot and returns the opened Google Sheet."""

    # Option A: the key's CONTENTS are stored in an environment variable
    # (this is how GitHub Actions will provide it later, since we can't
    # upload the key file itself to GitHub).
    key_text = os.environ.get("GOOGLE_CREDENTIALS_JSON")

    if key_text:
        # json.loads() converts JSON text into a Python dictionary.
        client = gspread.service_account_from_dict(json.loads(key_text))
    else:
        # Option B (what you use on your laptop): read the key FILE.
        if not os.path.exists(CREDENTIALS_FILE):
            raise FileNotFoundError(
                f"Could not find the robot key file at {CREDENTIALS_FILE}"
            )
        client = gspread.service_account(filename=CREDENTIALS_FILE)

    # Open the sheet using its ID. This only works if the sheet was
    # SHARED with the robot's email address.
    return client.open_by_key(SHEET_ID)


# ---- STEP 3: FUNCTION to turn a table into rows Google understands ----
def dataframe_to_rows(df):
    """
    Converts a pandas table into a list of rows (a "list of lists"),
    with the column names as the first row.
    Empty cells (NaN) become blank text, because Google Sheets can't
    receive "NaN" values.
    """
    # .astype(object) lets a column hold mixed types (numbers AND blanks).
    # .where(df.notna(), "") means: keep the value if it's not empty,
    # otherwise put an empty string "" in its place.
    clean = df.astype(object).where(df.notna(), "")

    # First row = column names. Then every data row after it.
    return [list(clean.columns)] + clean.values.tolist()


# ---- STEP 4: FUNCTION to write one table into one tab ----
def write_tab(spreadsheet, tab_name, df):
    """Replaces the contents of one tab with the given table."""

    rows = dataframe_to_rows(df)
    n_rows = len(rows)
    n_cols = len(rows[0])

    # Find the tab by name. If it doesn't exist yet, create it.
    try:
        tab = spreadsheet.worksheet(tab_name)
    except gspread.WorksheetNotFound:
        tab = spreadsheet.add_worksheet(title=tab_name, rows=n_rows, cols=n_cols)

    tab.clear()                             # wipe the old contents
    tab.resize(rows=n_rows, cols=n_cols)    # make the tab exactly big enough
                                            # (new sheets only have 1000 rows!)

    # Write everything starting at cell A1.
    # raw=False means "let Google interpret the values like a human typing
    # them", so "2026-10-30" becomes a REAL date (not plain text) and
    # TRUE/FALSE become real checkboxes-style booleans. Tableau needs this.
    tab.update(values=rows, range_name="A1", raw=False)

    print(f"  Wrote {n_rows - 1} rows to tab '{tab_name}'")


# ---- STEP 5: The main program ----
def main():

    # Safety check: did you paste your Sheet ID yet?
    if SHEET_ID == "PASTE_YOUR_SHEET_ID_HERE":
        print("Please paste your Google Sheet ID into SHEET_ID at the top of this file.")
        sys.exit(1)   # stop here; the "1" signals that something went wrong

    print("Loading data from CSV files ...")
    stock_df = pd.read_csv(STOCK_FILE)
    # The insights file only exists after Stage 4 has run at least once.
    insights_df = pd.read_csv(INSIGHTS_FILE) if os.path.exists(INSIGHTS_FILE) else None

    # try / except: if something goes wrong, show a friendly hint
    # instead of a scary wall of error text.
    try:
        print("Connecting to Google Sheets ...")
        spreadsheet = connect()

        print("Uploading ...")
        write_tab(spreadsheet, STOCK_TAB, stock_df)
        if insights_df is not None:
            write_tab(spreadsheet, INSIGHTS_TAB, insights_df)
        else:
            print("  (No insights file found, skipping the insights tab)")

        print(f"\nDone! Open your sheet here:\n{spreadsheet.url}")

    except FileNotFoundError as error:
        print(f"\nPROBLEM: {error}")
        print("Check that service_account.json is in the main project folder.")
        sys.exit(1)

    except gspread.exceptions.SpreadsheetNotFound:
        print("\nPROBLEM: Google can't find that sheet.")
        print("Check the Sheet ID, and make sure you SHARED the sheet with the")
        print("robot's email address (as Editor).")
        sys.exit(1)

    except gspread.exceptions.APIError as error:
        print(f"\nPROBLEM: Google refused the request: {error}")
        print("Common causes: the Google Sheets API isn't enabled in your Google")
        print("Cloud project, or the sheet isn't shared with the robot as Editor.")
        sys.exit(1)


# Run main() only when this file is run directly (see Stage 4 for why).
if __name__ == "__main__":
    main()
