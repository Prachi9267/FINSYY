from io import BytesIO
import re
import pandas as pd

# Keep the existing keyword rules and exceptions. Health is an additional
# explicit category so health-related purchases do not become person/merchant labels.
RULES = [
    ("Utilities", ["ELECTRICITY", "WATER", "BILL", "RECHARGE", "AIRTEL", "RENT", "INTERNET", "AWS", "AMAZON WEB SERVICES", "AMAZON CLOUD"]),
    ("Groceries", ["AMAZON PAY GROCERIES", "AMAZON FRESH", "AMAZON OAY GROCERIES", "BLINKIT", "BIGBASKET", "GROCERY", "MART", "ZEPTO", "INSTAMART", "DMART", "ALL MART"]),
    ("Food & Dining", ["ZOMATO", "SWIGGY", "FOOD", "RESTAURANT", "SNACKS", "CAFE", "DHABA", "KITCHEN", "HALDI RAM"]),
    ("Travel & Fuel", ["DMRC", "UBER", "OLA", "CAB", "PETROL", "FUEL", "TRAVEL", "RAPIDO"]),
    ("Online Shopping", ["AMAZON", "FLIPKART", "MYNTRA", "AJIO", "SHOP", "NYKAA", "H AND M", "HANDM", "TIRA BEAUTY", "TIRABEAUTY", "ZUDIO", "TIRA"]),
    ("Investments", ["INSURANCE", "SIP", "MUTUAL FUND", "GROWW"]),
    ("Health", ["PHARMACY", "MEDICAL", "MEDICINE", "HOSPITAL", "CLINIC", "DOCTOR", "APOLLO", "MAX HEALTH", "DIAGNOSTIC", "DIAGNOSTICS", "PATHOLOGY", "HEALTH"]),
]

def clean_text(value):
    if pd.isna(value):
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()

def detect_column(columns, aliases):
    normalized = {str(c).strip().lower(): c for c in columns}
    for alias in aliases:
        if alias in normalized:
            return normalized[alias]
    for name, original in normalized.items():
        if any(alias in name for alias in aliases):
            return original
    return None

def numeric_amount(series):
    # Bank exports may contain numeric cells or formatted strings such as ₹1,250.00.
    cleaned = series.astype(str).str.strip()
    negative_parentheses = cleaned.str.match(r"^\(.*\)$")
    cleaned = (cleaned.str.replace(",", "", regex=False)
                      .str.replace("₹", "", regex=False)
                      .str.replace("INR", "", regex=False)
                      .str.replace("Rs.", "", regex=False)
                      .str.replace("Rs", "", regex=False)
                      .str.replace("(", "", regex=False)
                      .str.replace(")", "", regex=False)
                      .str.replace(" ", "", regex=False))
    values = pd.to_numeric(cleaned, errors="coerce")
    return values.where(~negative_parentheses, -values.abs())

def parse_amounts(df):
    debit_col = detect_column(df.columns, ["withdrawal amt.", "withdrawal amt", "withdrawal", "withdrawals", "debit", "paid out"])
    credit_col = detect_column(df.columns, ["deposit amt.", "deposit amt", "deposit", "deposits", "credit", "paid in"])
    amount_col = detect_column(df.columns, ["transaction amount", "txn amount", "amount", "value"])
    if debit_col or credit_col:
        debit = numeric_amount(df[debit_col]).fillna(0).abs() if debit_col else 0
        credit = numeric_amount(df[credit_col]).fillna(0).abs() if credit_col else 0
        return credit - debit
    if amount_col:
        return numeric_amount(df[amount_col])
    return None

def local_category(narration):
    text = clean_text(narration).upper()
    # Exceptions must be checked before generic AMAZON matching.
    if any(x in text for x in ["AWS", "AMAZON WEB SERVICES", "AMAZON CLOUD"]):
        return "Utilities"
    if any(x in text for x in ["AMAZON PAY GROCERIES", "AMAZON FRESH", "AMAZON OAY GROCERIES"]):
        return "Groceries"
    for category, keywords in RULES:
        if any(keyword in text for keyword in keywords):
            return category
    # Preserve the existing short merchant/person fallback without sending
    # personal names or narrations to an external model.
    words = re.findall(r"[A-Za-z][A-Za-z&'-]*", clean_text(narration))
    if not words:
        return "Unclassified"
    ignored = {"UPI", "NEFT", "IMPS", "RTGS", "POS", "PAYMENT", "TRANSFER", "REF", "NO"}
    words = [w for w in words if w.upper() not in ignored]
    return " ".join(words[:2]).title() if words else "Unclassified"

def broad_category(category):
    c = str(category).strip().lower()
    if c == "health":
        return "Health"
    if c == "utilities":
        return "Utilities"
    if c == "investments":
        return "Investments"
    return "Expenses"

def analyze_statement(file_bytes: bytes, filename: str):
    try:
        if filename.endswith(".xlsx"):
            df = pd.read_excel(BytesIO(file_bytes), engine="openpyxl")
        else:
            df = pd.read_excel(BytesIO(file_bytes), engine="xlrd")
    except Exception as exc:
        raise ValueError(f"Could not read this Excel file: {exc}")

    df = df.dropna(how="all")
    if df.empty:
        raise ValueError("The uploaded spreadsheet has no transaction rows.")

    date_col = detect_column(df.columns, ["date", "transaction date", "txn date", "value date", "posting date"])
    narration_col = detect_column(df.columns, ["narration", "description", "particulars", "details", "transaction details", "remarks", "merchant"])
    if not date_col or not narration_col:
        raise ValueError(
            "I couldn't identify the date and narration columns. Please use column headers such as "
            "'Date' and 'Narration' (or 'Description'/'Particulars'). Your spreadsheet is not sent to an AI service."
        )

    amounts = parse_amounts(df)
    if amounts is None:
        raise ValueError("I couldn't identify an Amount, Debit, or Credit column. Please check your Excel headers.")

    dates = pd.to_datetime(df[date_col], errors="coerce", dayfirst=True)
    valid = dates.notna() & amounts.notna()
    work = pd.DataFrame({
        "date": dates[valid].dt.strftime("%Y-%m-%d"),
        "narration": df.loc[valid, narration_col].map(clean_text),
        "amount": amounts[valid].astype(float),
    })
    work = work[(work["narration"] != "") & (work["amount"] != 0)].reset_index(drop=True)
    if work.empty:
        raise ValueError("No valid transactions were found. Check the date, narration and amount columns.")

    months = pd.to_datetime(work["date"]).dt.strftime("%Y-%m").unique().tolist()
    if len(months) != 1:
        raise ValueError("This statement contains transactions from more than one month. Upload one month's statement at a time.")
    month = months[0]

    work["category"] = work["narration"].map(local_category)
    work["payment_mode"] = "Unknown"
    debit = work[work["amount"] < 0].copy()
    debit["debit_amount"] = debit["amount"].abs()

    if debit.empty:
        highest_amount, highest_category = 0.0, "N/A"
        category_totals = {}
        most_expensive_category, most_expensive_amount = "N/A", 0.0
    else:
        idx = debit["debit_amount"].idxmax()
        highest_amount = round(float(debit.loc[idx, "debit_amount"]), 2)
        highest_category = str(debit.loc[idx, "category"])
        grouped = debit.groupby("category")["debit_amount"].sum().sort_values(ascending=False)
        category_totals = {str(k): round(float(v), 2) for k, v in grouped.items()}
        most_expensive_category = str(grouped.index[0])
        most_expensive_amount = round(float(grouped.iloc[0]), 2)

    broad = {}
    for category, amount in category_totals.items():
        rollup = broad_category(category)
        broad[rollup] = round(broad.get(rollup, 0.0) + amount, 2)

    # Verification rows are returned to the browser for this session only.
    # They are never written to SQLite.
    transactions = []
    for row in work.to_dict(orient="records"):
        transactions.append({
            "date": row["date"],
            "narration": row["narration"],
            "category": row["category"],
            "amount": round(float(row["amount"]), 2),
            "payment_mode": row["payment_mode"],
        })

    return {
        "month": month,
        "highest_transaction": highest_amount,
        "highest_category": highest_category,
        "most_expensive_category": most_expensive_category,
        "most_expensive_category_amount": most_expensive_amount,
        "category_totals": category_totals,
        "broad_category_totals": broad,
        "transactions": transactions,
    }
