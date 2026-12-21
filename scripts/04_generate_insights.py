"""
====================================================================
STAGE 4: AI INSIGHT LAYER  (an AI writes the daily risk brief)
====================================================================
What this script does, in plain English:

  1. LOAD the transformed CSV from Stage 3.
  2. FIND the most recent trading day in the data.
  3. WORK OUT the key facts for that day using pandas
     (best/worst stocks, flagged stocks, most volatile, etc.).
  4. SEND those facts to an AI (Gemini free, or Claude) for a short written brief.
  5. SAVE the brief to a CSV (for Tableau) and a text file (to read).

GOLDEN RULE OF THIS SCRIPT:
  Python does the MATH. The AI only writes the WORDS.
  (AI models can invent numbers if asked to calculate, so we give
   Claude a finished fact sheet and tell it to use ONLY that.)

SETUP NEEDED (one time):
  You need an API key for the AI you chose in AI_PROVIDER, stored in
  an environment variable:
      gemini -> GEMINI_API_KEY      (free from Google AI Studio)
      claude -> ANTHROPIC_API_KEY   (needs paid credit)
  If no key is found, the script still works: it saves a basic
  non-AI summary instead, so it never crashes.
====================================================================
"""

import os                    # file paths + reading environment variables
import re                    # pattern matching, used to read version numbers in model names
import pandas as pd          # table handling
from datetime import datetime


# ---- STEP 1: Settings ----
DATA_FOLDER = "../data"
INPUT_FILE = os.path.join(DATA_FOLDER, "transformed_stock_data.csv")
INSIGHTS_FILE = os.path.join(DATA_FOLDER, "daily_insights.csv")
LATEST_BRIEF_FILE = os.path.join(DATA_FOLDER, "latest_brief.txt")

# WHICH AI WRITES THE BRIEF? Choose ONE word: "gemini" or "claude".
#   "gemini" = Google's Gemini. Has a FREE tier (no credit card needed).
#   "claude" = Anthropic's Claude. Needs paid API credit.
# Everything else in the script works the same for both.
AI_PROVIDER = "gemini"

# Model names. AI companies rename/retire models often, so these are
# settings you can change in one place.
# If you get a "model not found" error, open Google AI Studio
# (aistudio.google.com), look at the list of models, and paste a current
# free "Flash" or "Flash-Lite" model name below.
GEMINI_MODEL = "gemini-2.5-flash-lite"
CLAUDE_MODEL = "claude-haiku-5-5"

MAX_TOKENS = 600           # maximum answer length for Claude (~450 words)
GEMINI_MAX_TOKENS = 2000   # Gemini counts its internal "thinking" in this limit too,
                           # so we give it extra room so the brief isn't cut off
TOP_N = 3            # how many "best / worst / most volatile" stocks to list


# ---- STEP 2: The "job description" we give Claude ----
# This is the SYSTEM PROMPT. It tells Claude who it is and the rules.
# Notice the strict rules: they stop Claude from inventing facts or
# giving investment advice, which would be unprofessional and risky.
SYSTEM_PROMPT = """You are a market risk analyst at an Indian brokerage, writing a short daily brief on the Nifty Bank sector for a junior analyst who is new to finance.

Rules:
1. Use ONLY the numbers in the fact sheet. Never invent prices, news, or causes.
2. Do not give buy/sell advice and do not predict the future.
3. If you use a finance term (volatility, z-score, drawdown), explain it in a few simple words.
4. Use exactly this format:

Headline: (one sentence summarizing the day)

What stands out:
- (exactly 2 short bullet points based on the facts)

Worth checking:
- (exactly 1 follow-up question an analyst should investigate, e.g. whether a volume spike could relate to an index rebalancing or a news event)

Keep the whole brief under 100 words. Use plain text only, with no asterisks or markdown."""


# ---- STEP 3: A small helper to format numbers safely ----
# Some cells can be empty (NaN). This function turns a number into
# clean text like "+1.25", or "n/a" if the number is missing.
def fmt(value, decimals=2, show_sign=False):
    """Formats a number as text. Returns 'n/a' if the value is missing."""
    if pd.isna(value):          # pd.isna() checks "is this value empty?"
        return "n/a"
    if show_sign:
        return f"{value:+.{decimals}f}"   # the + forces a sign: +1.25 / -1.25
    return f"{value:.{decimals}f}"


def clean_name(symbol):
    """Turns 'HDFCBANK.NS' into 'HDFCBANK' (shorter, easier to read)."""
    return symbol.replace(".NS", "")


# ---- STEP 4: FUNCTION that builds the fact sheet (pure pandas math) ----
def build_facts(df):
    """
    Looks at the most recent trading day and writes a plain-text
    fact sheet about it.

    Input:  df = the full transformed table
    Output: (latest_date_text, fact_sheet_text, number_of_flagged_stocks)
    """

    # Find the newest date in the data, and keep only that day's rows.
    latest_date = df["Date"].max()
    today = df[df["Date"] == latest_date]

    # Split today's rows into the 10 stocks and the 1 index row.
    stocks = today[today["Asset_Type"] == "Stock"]
    index_rows = today[today["Asset_Type"] == "Index"]

    lines = []   # we'll collect the fact sheet line by line in this list
    lines.append(f"DATE: {latest_date.date()}")

    # --- The benchmark (Nifty Bank index) ---
    if len(index_rows) > 0:
        idx = index_rows.iloc[0]   # .iloc[0] = "take the first row"
        lines.append(
            f"NIFTY BANK INDEX: return {fmt(idx['Daily_Return'], 2, True)}%, "
            f"7-day volatility {fmt(idx['Volatility_7d'])}, "
            f"drawdown from 90-day peak {fmt(idx['Drawdown_Pct'])}%"
        )

    # --- Breadth: how many stocks went up vs down ---
    up_count = int((stocks["Daily_Return"] > 0).sum())
    down_count = int((stocks["Daily_Return"] < 0).sum())
    lines.append(f"BREADTH: {up_count} of {len(stocks)} bank stocks rose, {down_count} fell")

    # --- Best and worst performers today ---
    # .nlargest(n, column) = the n rows with the biggest values.
    # .nsmallest(n, column) = the n rows with the smallest values.
    best = stocks.nlargest(TOP_N, "Daily_Return")
    worst = stocks.nsmallest(TOP_N, "Daily_Return")
    lines.append("BEST TODAY: " + "; ".join(
        f"{clean_name(r.Symbol)} {fmt(r.Daily_Return, 2, True)}%" for r in best.itertuples()
    ))
    lines.append("WORST TODAY: " + "; ".join(
        f"{clean_name(r.Symbol)} {fmt(r.Daily_Return, 2, True)}%" for r in worst.itertuples()
    ))

    # --- Most volatile stocks over the last 7 days ---
    jumpy = stocks.nlargest(TOP_N, "Volatility_7d")
    lines.append("MOST VOLATILE (7-day): " + "; ".join(
        f"{clean_name(r.Symbol)} {fmt(r.Volatility_7d)}" for r in jumpy.itertuples()
    ))

    # --- Deepest drawdowns (furthest below their 90-day peak) ---
    deep = stocks.nsmallest(TOP_N, "Drawdown_Pct")
    lines.append("DEEPEST DRAWDOWN: " + "; ".join(
        f"{clean_name(r.Symbol)} {fmt(r.Drawdown_Pct)}%" for r in deep.itertuples()
    ))

    # --- The flagged (anomaly) stocks: the most important part ---
    flagged = stocks[stocks["Anomaly_Flag"] == True]
    if len(flagged) == 0:
        lines.append("FLAGGED ANOMALIES: none today")
    else:
        lines.append(f"FLAGGED ANOMALIES: {len(flagged)} stock(s)")
        for r in flagged.itertuples():
            # Build a list of reasons why this stock was flagged.
            reasons = []
            if r.Return_Anomaly:
                reasons.append("unusual price move")
            if r.Volume_Anomaly:
                reasons.append("unusual trading volume")
            lines.append(
                f"  - {clean_name(r.Symbol)}: return {fmt(r.Daily_Return, 2, True)}%, "
                f"z-score {fmt(r.Return_ZScore)}, volume {fmt(r.Volume_Ratio, 1)}x normal "
                f"({' and '.join(reasons)})"
            )

    fact_sheet = "\n".join(lines)   # glue all lines into one text block
    return str(latest_date.date()), fact_sheet, len(flagged)


# ---- STEP 5: FUNCTION that asks Claude to write the brief ----
def ask_claude(fact_sheet):
    """
    Sends the fact sheet to Claude and returns the brief as text.
    Returns None if anything goes wrong (the caller handles that).
    """

    # Look for the secret key in the environment variable.
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("No ANTHROPIC_API_KEY found, skipping the AI step.")
        return None

    # try / except: "try this; if it fails, don't crash, run the
    # except part instead."
    try:
        # We import here (not at the top) so the script still works
        # for people who haven't installed the library yet.
        import anthropic

        # Create the "connection" to Claude. It automatically finds
        # the key in the environment variable.
        client = anthropic.Anthropic()

        # Send our request.
        #   model      = which Claude to use
        #   max_tokens = maximum length of the answer
        #   system     = the "job description" from earlier
        #   messages   = the actual conversation; here, just our facts
        response = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=MAX_TOKENS,
            system=SYSTEM_PROMPT,
            messages=[
                {"role": "user", "content": "Here is today's fact sheet:\n\n" + fact_sheet}
            ],
        )

        # Claude's answer comes back as a list of "blocks". The text
        # is in the first block, so we take [0] and read .text
        return response.content[0].text

    except Exception as error:
        # If ANYTHING goes wrong (no internet, bad key, no credit...)
        # we print the reason and return None instead of crashing.
        print(f"AI step failed: {error}")
        return None


# ---- STEP 5b: FUNCTION that asks Gemini (the FREE option) ----
def find_gemini_models(client):
    """
    Asks Google which models exist TODAY and returns their names, best first.
    "Best" = stable (not preview) > "lite" (cheap, fast) > higher version.
    Models change names often, so we ask instead of guessing.
    """
    ranked = []
    for m in client.models.list():
        name = str(m.name).replace("models/", "")
        low = name.lower()
        actions = getattr(m, "supported_actions", None) or []
        if actions and "generateContent" not in actions:
            continue                       # cannot write text, skip
        if "flash" not in low:
            continue                       # we want the fast, cheap family
        if any(bad in low for bad in ("image", "tts", "audio", "live", "embedding",
                                      "robotics", "computer", "learnlm", "gemma", "native", "dialog")):
            continue                       # special-purpose models, skip
        stable = not ("preview" in low or "exp" in low)
        lite = "lite" in low
        numbers = re.findall(r"\d+(?:\.\d+)?", low)
        version = float(numbers[0]) if numbers else 0.0
        ranked.append(((stable, lite, version), name))
    ranked.sort(reverse=True)
    return [name for _, name in ranked]


def ask_gemini(fact_sheet):
    """
    Sends the fact sheet to Google's Gemini and returns the brief as text.
    Returns None if anything goes wrong (the caller handles that).
    If the model name is not found (404), it asks Google for the current
    model list and tries the best ones.
    """

    # Look for the secret key in an environment variable named GEMINI_API_KEY.
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("No GEMINI_API_KEY found, skipping the AI step.")
        return None

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        to_try = [GEMINI_MODEL]     # start with the model named at the top
        asked_google = False        # have we asked for the model list yet?
        position = 0

        while position < len(to_try) and position < 6:    # at most 6 attempts
            model = to_try[position]
            position += 1
            try:
                response = client.models.generate_content(
                    model=model,
                    contents="Here is today's fact sheet:\n\n" + fact_sheet,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        max_output_tokens=GEMINI_MAX_TOKENS,
                    ),
                )
                if response.text:
                    print(f"Gemini model used: {model}")
                    return response.text
                print(f"  Model {model} gave an empty answer.")
            except Exception as error:
                text = str(error)
                print(f"  Model {model} failed: {text[:200]}")
                if "API key" in text or "PERMISSION" in text or "401" in text or "403" in text:
                    return None     # key problem: other models will fail too
                if ("404" in text or "NOT_FOUND" in text) and not asked_google:
                    asked_google = True
                    found = find_gemini_models(client)
                    print("  Models available today (best first):", found[:6])
                    to_try += [m for m in found if m not in to_try]
        return None

    except Exception as error:
        print(f"AI step failed: {error}")
        return None


# ---- STEP 5c: The "switchboard": picks which AI to call ----
def ask_ai(fact_sheet):
    """Calls whichever AI is chosen in AI_PROVIDER at the top of the file."""
    if AI_PROVIDER == "gemini":
        return ask_gemini(fact_sheet)
    elif AI_PROVIDER == "claude":
        return ask_claude(fact_sheet)
    else:
        print(f"Unknown AI_PROVIDER '{AI_PROVIDER}'. Use 'gemini' or 'claude'.")
        return None


# ---- STEP 6: FUNCTION that saves the result ----
def save_insight(date_text, flagged_count, brief_text, source):
    """Saves the brief to daily_insights.csv (one row per day) and latest_brief.txt."""

    new_row = pd.DataFrame([{
        "Date": date_text,
        "Flagged_Count": flagged_count,
        "Source": source,                       # "Claude" or "Fallback (no AI)"
        "Generated_At": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "Insight": brief_text,
    }])

    # If the file already exists, load it, remove any old brief for the
    # SAME date (so re-running the script never creates duplicates),
    # then add the new row.
    if os.path.exists(INSIGHTS_FILE):
        old = pd.read_csv(INSIGHTS_FILE)
        old = old[old["Date"] != date_text]
        combined = pd.concat([old, new_row], ignore_index=True)
    else:
        combined = new_row

    combined = combined.sort_values("Date")
    combined.to_csv(INSIGHTS_FILE, index=False)

    # Also write the newest brief to a plain text file for easy reading.
    with open(LATEST_BRIEF_FILE, "w", encoding="utf-8") as f:
        f.write(f"Daily Risk Brief: {date_text}  (source: {source})\n\n{brief_text}\n")


# ---- STEP 7: The main program: runs the steps in order ----
def main():
    print("Loading transformed data ...")
    df = pd.read_csv(INPUT_FILE)
    df["Date"] = pd.to_datetime(df["Date"])

    print("Building fact sheet ...")
    date_text, fact_sheet, flagged_count = build_facts(df)
    print("\n--- FACT SHEET (what we send to the AI) ---")
    print(fact_sheet)

    print(f"\nAsking {AI_PROVIDER.capitalize()} to write the brief ...")
    brief = ask_ai(fact_sheet)

    if brief is not None:
        source = AI_PROVIDER.capitalize()   # "Gemini" or "Claude"
    else:
        # Backup plan: no AI, just save the raw fact sheet so the
        # pipeline still produces something useful.
        source = "Fallback (no AI)"
        brief = "AI brief unavailable. Raw facts:\n" + fact_sheet

    print("\n--- DAILY BRIEF ---")
    print(brief)

    save_insight(date_text, flagged_count, brief, source)
    print(f"\nDone! Saved to {INSIGHTS_FILE} and {LATEST_BRIEF_FILE}")


# This odd-looking line means: "only run main() when this file is run
# directly (python 04_generate_insights.py)." It's standard Python
# practice, and it lets other files borrow our functions without
# accidentally running the whole script.
if __name__ == "__main__":
    main()
