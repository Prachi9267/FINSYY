from io import BytesIO
import re
import pandas as pd

# =========================================================
# CATEGORY RULES
# =========================================================

RULES = [
    (
        "Utilities",
        [
            "ELECTRICITY",
            "WATER",
            "BILL",
            "RECHARGE",
            "AIRTEL",
            "RENT",
            "INTERNET",
            "AWS",
            "AMAZON WEB SERVICES",
            "AMAZON CLOUD",
        ],
    ),
    (
        "Groceries",
        [
            "AMAZON PAY GROCERIES",
            "AMAZON FRESH",
            "AMAZON OAY GROCERIES",
            "BLINKIT",
            "BIGBASKET",
            "GROCERY",
            "MART",
            "ZEPTO",
            "INSTAMART",
            "DMART",
            "ALL MART",
        ],
    ),
    (
        "Food & Dining",
        [
            "ZOMATO",
            "SWIGGY",
            "FOOD",
            "RESTAURANT",
            "SNACKS",
            "CAFE",
            "DHABA",
            "KITCHEN",
            "HALDI RAM",
        ],
    ),
    (
        "Travel & Fuel",
        [
            "DMRC",
            "UBER",
            "OLA",
            "CAB",
            "PETROL",
            "FUEL",
            "TRAVEL",
            "RAPIDO",
        ],
    ),
    (
        "Online Shopping",
        [
            "AMAZON",
            "FLIPKART",
            "MYNTRA",
            "AJIO",
            "SHOP",
            "NYKAA",
            "H AND M",
            "HANDM",
            "TIRA BEAUTY",
            "TIRABEAUTY",
            "ZUDIO",
            "TIRA",
        ],
    ),
    (
        "Investments",
        [
            "INSURANCE",
            "SIP",
            "MUTUAL FUND",
            "GROWW",
        ],
    ),
    (
        "Health",
        [
            "PHARMACY",
            "MEDICAL",
            "MEDICINE",
            "HOSPITAL",
            "CLINIC",
            "DOCTOR",
            "APOLLO",
            "MAX HEALTH",
            "DIAGNOSTIC",
            "DIAGNOSTICS",
            "PATHOLOGY",
            "HEALTH",
        ],
    ),
]


# =========================================================
# MERCHANT OVERRIDES
# =========================================================

# Exact merchant matching takes priority over general rules.
# Add manually verified merchants here.

MERCHANT_OVERRIDES = {
    "DMRC": "Travel & Fuel",
    "BLINKIT": "Groceries",
    "TIRABEAUTY": "Online Shopping",
    "TIRA BEAUTY": "Online Shopping",
    "ZOMATO": "Food & Dining",
    "SWIGGY": "Food & Dining",
    "ZEPTO": "Groceries",
    "BIGBASKET": "Groceries",
    "INSTAMART": "Groceries",
    "MYNTRA": "Online Shopping",
    "FLIPKART": "Online Shopping",
    "NYKAA": "Online Shopping",
    "ZUDIO": "Online Shopping",
}


# =========================================================
# TEXT CLEANING
# =========================================================


def clean_text(value):

    if pd.isna(value):
        return ""

    return re.sub(r"\s+", " ", str(value)).strip()


def normalize_header(value):

    if pd.isna(value):
        return ""

    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def clean_for_category(value):
    """
    Extract meaningful merchant/person information.

    Important:
    - Splits narration before removing UPI IDs.
    - Preserves merchant names before UPI handles.
    - Removes payment gateways and bank identifiers.
    - Removes long transaction reference numbers.
    - Does not modify original narration.
    """

    text = clean_text(value).upper()

    if not text:
        return ""

    # Split narration into individual components first.
    parts = re.split(r"[-_/|]+", text)

    cleaned_parts = []

    ignored = {
        "UPI",
        "NEFT",
        "IMPS",
        "RTGS",
        "POS",
        "ATM",
        "PAYMENT",
        "TRANSFER",
        "REF",
        "NO",
        "PAYTM",
        "PHONEPE",
        "GPAY",
        "GOOGLEPAY",
        "BHIM",
        "PAYU",
        "RAZORPAY",
        "YESB",
        "HDFC",
        "ICICI",
        "SBI",
        "INDB",
        "MERCHA",
        "OIDFY",
    }

    for part in parts:

        part = part.strip()

        if not part:
            continue

        # Remove only the component containing a UPI handle.
        if "@" in part:
            continue

        # Remove known payment/bank identifiers.
        if part in ignored:
            continue

        # Remove bank codes and alphanumeric references.
        if re.fullmatch(r"[A-Z]{2,}\d{4,}[A-Z0-9]*", part):
            continue

        # Remove long transaction reference numbers.
        if re.fullmatch(r"\d{6,}", part):
            continue

        # Remove numeric-only components.
        if re.fullmatch(r"\d+", part):
            continue

        # Remove common bank/payment suffixes.
        if re.fullmatch(
            r"(?:YESB|HDFC|ICICI|SBI|INDB|KKBK|"
            r"AIRP|NSPB|PUNB|UTIB|BARB|SBIN)"
            r"[A-Z0-9]*",
            part,
        ):
            continue

        # Keep meaningful merchant/person names.
        if re.fullmatch(r"[A-Z][A-Z&'. ]*", part):
            cleaned_parts.append(part)

    # Remove duplicate consecutive merchant components.
    result = []

    for part in cleaned_parts:

        if not result or result[-1] != part:
            result.append(part)

    return " ".join(result).strip()


# =========================================================
# CATEGORY MATCHING HELPERS
# =========================================================


def keyword_matches(keyword, text):
    """
    Match complete keywords rather than arbitrary substrings.
    """

    keyword = keyword.upper().strip()

    pattern = r"(?<![A-Z0-9])" + re.escape(keyword) + r"(?![A-Z0-9])"

    return bool(re.search(pattern, text))


def local_category(cleaned_narration):
    """
    Categorise using already-cleaned narration.
    """

    text = clean_text(cleaned_narration).upper()

    if not text:
        return "Unclassified"

    # -----------------------------------------------------
    # PRIORITY 1: DMRC
    # -----------------------------------------------------

    if keyword_matches("DMRC", text):
        return "Travel & Fuel"

    # -----------------------------------------------------
    # PRIORITY 2: AWS EXCEPTIONS
    # -----------------------------------------------------

    if any(
        keyword_matches(keyword, text)
        for keyword in [
            "AWS",
            "AMAZON WEB SERVICES",
            "AMAZON CLOUD",
        ]
    ):
        return "Utilities"

    # -----------------------------------------------------
    # PRIORITY 3: AMAZON GROCERY EXCEPTIONS
    # -----------------------------------------------------

    if any(
        keyword_matches(keyword, text)
        for keyword in [
            "AMAZON PAY GROCERIES",
            "AMAZON FRESH",
            "AMAZON OAY GROCERIES",
        ]
    ):
        return "Groceries"

    # -----------------------------------------------------
    # PRIORITY 4: MERCHANT OVERRIDES
    # -----------------------------------------------------

    # Check longer names first to avoid partial conflicts.
    for merchant in sorted(MERCHANT_OVERRIDES, key=len, reverse=True):

        if keyword_matches(merchant, text):
            return MERCHANT_OVERRIDES[merchant]

    # -----------------------------------------------------
    # PRIORITY 5: GENERAL CATEGORY RULES
    # -----------------------------------------------------

    for category, keywords in RULES:

        for keyword in keywords:

            if keyword_matches(keyword, text):
                return category

    # -----------------------------------------------------
    # PRIORITY 6: UNKNOWN MERCHANT
    # -----------------------------------------------------

    return "Unclassified"


# =========================================================
# COLUMN DETECTION
# =========================================================


def detect_column(columns, aliases):

    normalized_aliases = [normalize_header(alias) for alias in aliases]

    normalized = {
        normalize_header(column): column
        for column in columns
        if normalize_header(column)
    }

    # Exact match first.
    for alias in normalized_aliases:

        if alias in normalized:
            return normalized[alias]

    # Partial match second.
    for name, original in normalized.items():

        if any(alias in name for alias in normalized_aliases):
            return original

    return None


# =========================================================
# AUTOMATIC EXCEL HEADER DETECTION
# =========================================================


def read_statement(file_bytes, filename):

    try:

        engine = "openpyxl" if filename.lower().endswith(".xlsx") else "xlrd"

        raw = pd.read_excel(
            BytesIO(file_bytes),
            engine=engine,
            header=None,
            dtype=object,
        )

    except Exception as exc:

        raise ValueError(f"Could not read this Excel file: {exc}")

    raw = raw.dropna(how="all").reset_index(drop=True)

    if raw.empty:

        raise ValueError("The uploaded spreadsheet has no transaction rows.")

    date_aliases = [
        "date",
        "transaction date",
        "txn date",
        "value date",
        "posting date",
    ]

    narration_aliases = [
        "narration",
        "description",
        "particulars",
        "details",
        "transaction details",
        "remarks",
        "merchant",
    ]

    header_index = None

    for index, row in raw.iterrows():

        values = row.tolist()

        date_found = any(
            detect_column(values, [alias]) is not None for alias in date_aliases
        )

        narration_found = any(
            detect_column(values, [alias]) is not None for alias in narration_aliases
        )

        if date_found and narration_found:

            header_index = index
            break

    if header_index is None:

        raise ValueError(
            "Could not locate the header row containing Date and Narration."
        )

    headers = [
        clean_text(value) if clean_text(value) else f"Unnamed_{i}"
        for i, value in enumerate(raw.iloc[header_index].tolist())
    ]

    df = raw.iloc[header_index + 1 :].copy()

    df.columns = headers

    df = df.dropna(how="all").reset_index(drop=True)

    df = df.loc[:, ~df.columns.astype(str).str.startswith("Unnamed_")]

    if df.empty:

        raise ValueError("No transaction rows were found below the headers.")

    return df


# =========================================================
# AMOUNT EXTRACTION
# =========================================================


def numeric_amount(series):

    cleaned = series.astype(str).str.strip()

    negative_parentheses = cleaned.str.match(r"^\(.*\)$")

    cleaned = (
        cleaned.str.replace(",", "", regex=False)
        .str.replace("₹", "", regex=False)
        .str.replace("INR", "", regex=False)
        .str.replace("Rs.", "", regex=False)
        .str.replace("Rs", "", regex=False)
        .str.replace("(", "", regex=False)
        .str.replace(")", "", regex=False)
        .str.replace(" ", "", regex=False)
    )

    values = pd.to_numeric(
        cleaned,
        errors="coerce",
    )

    return values.where(
        ~negative_parentheses,
        -values.abs(),
    )


def parse_amounts(df):

    debit_col = detect_column(
        df.columns,
        [
            "withdrawal amt.",
            "withdrawal amt",
            "withdrawal",
            "withdrawals",
            "debit",
            "paid out",
        ],
    )

    credit_col = detect_column(
        df.columns,
        [
            "deposit amt.",
            "deposit amt",
            "deposit",
            "deposits",
            "credit",
            "paid in",
        ],
    )

    amount_col = detect_column(
        df.columns,
        [
            "transaction amount",
            "txn amount",
            "amount",
            "value",
        ],
    )

    if debit_col is not None or credit_col is not None:

        debit = (
            numeric_amount(df[debit_col]).fillna(0).abs()
            if debit_col is not None
            else 0
        )

        credit = (
            numeric_amount(df[credit_col]).fillna(0).abs()
            if credit_col is not None
            else 0
        )

        return credit - debit

    if amount_col is not None:

        return numeric_amount(df[amount_col])

    return None


# =========================================================
# BROAD CATEGORY MAPPING
# =========================================================


def broad_category(category):

    c = str(category).strip().lower()

    if c == "health":
        return "Health"

    if c == "utilities":
        return "Utilities"

    if c == "investments":
        return "Investments"

    return "Expenses"


# =========================================================
# MAIN STATEMENT ANALYSIS
# =========================================================


def analyze_statement(file_bytes: bytes, filename: str, saved_categories=None):

    df = read_statement(file_bytes, filename)

    # -----------------------------------------------------
    # IDENTIFY DATE COLUMN
    # -----------------------------------------------------

    date_col = detect_column(
        df.columns,
        [
            "date",
            "transaction date",
            "txn date",
            "value date",
            "posting date",
        ],
    )

    # -----------------------------------------------------
    # IDENTIFY NARRATION COLUMN
    # -----------------------------------------------------

    narration_col = detect_column(
        df.columns,
        [
            "narration",
            "description",
            "particulars",
            "details",
            "transaction details",
            "remarks",
            "merchant",
        ],
    )

    if date_col is None or narration_col is None:

        raise ValueError("Could not identify Date and Narration columns.")

    # -----------------------------------------------------
    # EXTRACT AMOUNTS
    # -----------------------------------------------------

    amounts = parse_amounts(df)

    if amounts is None:

        raise ValueError("Could not identify an Amount, Debit, or Credit column.")

    # -----------------------------------------------------
    # PARSE DATES
    # -----------------------------------------------------

    dates = pd.to_datetime(
        df[date_col],
        errors="coerce",
        dayfirst=True,
    )

    valid = dates.notna() & amounts.notna()

    # -----------------------------------------------------
    # CREATE WORKING DATAFRAME
    # -----------------------------------------------------

    work = pd.DataFrame(
        {
            "date": dates[valid].dt.strftime("%Y-%m-%d"),
            # Preserve original narration.
            "narration": df.loc[valid, narration_col].map(clean_text),
            "amount": amounts[valid].astype(float),
        }
    )

    work = work[(work["narration"] != "") & (work["amount"] != 0)].reset_index(
        drop=True
    )

    if work.empty:

        raise ValueError(
            "No valid transactions were found. "
            "Check the date, narration and amount columns."
        )

    # -----------------------------------------------------
    # SINGLE-MONTH VALIDATION
    # -----------------------------------------------------

    months = pd.to_datetime(work["date"]).dt.strftime("%Y-%m").unique().tolist()

    if len(months) != 1:

        raise ValueError(
            "This statement contains transactions from more than one month. "
            "Upload one month's statement at a time."
        )

    month = months[0]

    # -----------------------------------------------------
    # CLEANED NARRATION
    # -----------------------------------------------------

    # Original narration remains untouched.
    # Cleaned narration is used for classification.

    work["cleaned_narration"] = work["narration"].map(clean_for_category)

    # -----------------------------------------------------
    # CATEGORY ASSIGNMENT
    # -----------------------------------------------------

    # Saved user mappings take priority over automatic keyword rules.
    saved_categories = saved_categories or {}
    saved_categories = {
        re.sub(r"\s+", " ", str(key)).strip().upper(): str(value).strip()
        for key, value in saved_categories.items()
        if str(key).strip() and str(value).strip()
    }

    work["merchant_key"] = work["cleaned_narration"].map(
        lambda value: re.sub(r"\s+", " ", str(value)).strip().upper()
    )

    work["category"] = work.apply(
        lambda row: saved_categories.get(
            row["merchant_key"], local_category(row["cleaned_narration"])
        ),
        axis=1,
    )

    work["payment_mode"] = "Unknown"

    # =====================================================
    # DEBIT ANALYSIS
    # =====================================================

    debit = work[work["amount"] < 0].copy()

    debit["debit_amount"] = debit["amount"].abs()

    if debit.empty:

        highest_amount = 0.0
        highest_category = "N/A"

        category_totals = {}

        most_expensive_category = "N/A"
        most_expensive_amount = 0.0

    else:

        idx = debit["debit_amount"].idxmax()

        highest_amount = round(
            float(debit.loc[idx, "debit_amount"]),
            2,
        )

        highest_category = str(debit.loc[idx, "category"])

        grouped = (
            debit.groupby("category")["debit_amount"].sum().sort_values(ascending=False)
        )

        category_totals = {str(k): round(float(v), 2) for k, v in grouped.items()}

        most_expensive_category = str(grouped.index[0])

        most_expensive_amount = round(
            float(grouped.iloc[0]),
            2,
        )

    # =====================================================
    # BROAD CATEGORY TOTALS
    # =====================================================

    broad = {}

    for category, amount in category_totals.items():

        rollup = broad_category(category)

        broad[rollup] = round(
            broad.get(rollup, 0.0) + amount,
            2,
        )

    # =====================================================
    # TRANSACTION VERIFICATION
    # =====================================================

    transactions = []

    for row in work.to_dict(orient="records"):

        transactions.append(
            {
                "date": row["date"],
                # Original bank narration.
                "narration": row["narration"],
                # Cleaned merchant/person narration.
                "cleaned_narration": row["cleaned_narration"],
                "merchant_key": row["merchant_key"],
                # Category based on cleaned narration.
                "category": row["category"],
                "amount": round(
                    float(row["amount"]),
                    2,
                ),
                "payment_mode": row["payment_mode"],
            }
        )

    # =====================================================
    # FINAL RESULT
    # =====================================================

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
