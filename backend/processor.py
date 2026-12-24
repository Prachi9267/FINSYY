from io import BytesIO
import re

import pandas as pd
import pdfplumber

# =========================================================
# CATEGORY RULES
# =========================================================

RULES = [
    (
        "Utilities",
        [
            "ELECTRICITY",
            "WATER",
            "RECHARGE",
            "AIRTEL",
            "INTERNET",
            "BROADBAND",
            "AWS",
            "AMAZON WEB SERVICES",
            "AMAZON CLOUD",
            "GAS BILL",
            "MOBILE BILL",
            "TELEPHONE BILL",
        ],
    ),
    (
        "Groceries",
        [
            "AMAZON PAY GROCERIES",
            "AMAZON FRESH",
            "BLINKIT",
            "BIGBASKET",
            "GROCERY",
            "GROCERIES",
            "ZEPTO",
            "INSTAMART",
            "DMART",
            "ALL MART",
            "SUPERMARKET",
        ],
    ),
    (
        "Food & Dining",
        [
            "ZOMATO",
            "SWIGGY",
            "RESTAURANT",
            "SNACKS",
            "CAFE",
            "DHABA",
            "KITCHEN",
            "HALDI RAM",
            "HALDIRAM",
            "JUMBOKING",
            "DOMINOS",
            "DOMINO'S",
            "PIZZA HUT",
            "MCDONALDS",
            "MCDONALD'S",
            "BURGER KING",
            "KFC",
            "STARBUCKS",
        ],
    ),
    (
        "Travel & Fuel",
        [
            "UBER",
            "OLA",
            "PETROL",
            "FUEL",
            "TRAVEL",
            "RAPIDO",
            "IRCTC",
            "INDIAN RAILWAYS",
            "FASTAG",
            "METRO",
            "TOLL",
        ],
    ),
    (
        "Online Shopping",
        [
            "AMAZON",
            "FLIPKART",
            "MYNTRA",
            "AJIO",
            "NYKAA",
            "H AND M",
            "HANDM",
            "TIRA BEAUTY",
            "TIRABEAUTY",
            "ZUDIO",
            "CLOTHING",
        ],
    ),
    (
        "Investments",
        [
            "INSURANCE",
            "SIP",
            "MUTUAL FUND",
            "GROWW",
            "ZERODHA",
            "UPSTOX",
            "ANGEL ONE",
            "KUVERA",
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
            "MEDICALSTORE",
            "MEDICAL STORE",
            "PHARMA",
        ],
    ),
]


# More specific merchant names must be checked before broader names.
# For example, SWIGGYINSTAMART must be checked before SWIGGY.
MERCHANT_OVERRIDES = {
    # Groceries
    "SWIGGYINSTAMART": "Groceries",
    "AMAZON PAY GROCERIES": "Groceries",
    "AMAZON FRESH": "Groceries",
    "BLINKIT": "Groceries",
    "BIGBASKET": "Groceries",
    "INSTAMART": "Groceries",
    "ZEPTO": "Groceries",
    "DMART": "Groceries",
    # Food & Dining
    "ZOMATO": "Food & Dining",
    "SWIGGY": "Food & Dining",
    # Travel & Fuel
    "DELHI METRO RAIL": "Travel & Fuel",
    "DMRC": "Travel & Fuel",
    "UBER": "Travel & Fuel",
    "OLA": "Travel & Fuel",
    "RAPIDO": "Travel & Fuel",
    # Online Shopping
    "TIRA BEAUTY": "Online Shopping",
    "TIRABEAUTY": "Online Shopping",
    "TIRA": "Online Shopping",
    "MYNTRA": "Online Shopping",
    "FLIPKART": "Online Shopping",
    "NYKAA": "Online Shopping",
    "ZUDIO": "Online Shopping",
    "AMAZON": "Online Shopping",
    "HENNESANDM": "Online Shopping",
}


# =========================================================
# TEXT CLEANING AND NORMALIZATION
# =========================================================


def clean_text(value):
    if value is None:
        return ""

    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass

    return re.sub(r"\s+", " ", str(value)).strip()


def normalize_header(value):
    if value is None:
        return ""

    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass

    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def normalize_category(category):
    """
    Normalize legacy category names and empty values.
    """

    category = clean_text(category)

    if not category:
        return "Others"

    if category.lower() in {"unclassified", "other", "others"}:
        return "Others"

    return category


def normalize_merchant_key(value):
    """
    Normalize a merchant name/key for matching saved mappings.

    Removes UPI handles and punctuation while preserving
    meaningful merchant words.
    """

    value = clean_text(value).upper()

    # Remove UPI handles while retaining the merchant before @.
    value = re.sub(r"@[\w.-]+", "", value)

    value = re.sub(r"[^A-Z0-9& ]", " ", value)
    value = re.sub(r"\s+", " ", value).strip()

    return value


def compact_text(value):
    """
    Remove spaces and punctuation for joined-merchant matching.

    Example:
        SWIGGY INSTAMART -> SWIGGYINSTAMART
    """

    return re.sub(r"[^A-Z0-9]", "", clean_text(value).upper())


def clean_for_category(value):
    """
    Remove payment-system identifiers and bank references while
    retaining the actual merchant name.

    Examples:
        UPI/DR/12345/BLINKIT@OKAXIS -> BLINKIT
        UPI/DR/12345/ZOMATO/Payment -> ZOMATO
    """

    text = clean_text(value).upper()

    if not text:
        return ""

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
        "DR",
        "CR",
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
        "KKBK",
        "AIRP",
        "NSPB",
        "PUNB",
        "UTIB",
        "BARB",
        "SBIN",
    }

    for part in parts:
        part = part.strip()

        if not part:
            continue

        # Keep the merchant portion of a UPI handle.
        if "@" in part:
            part = part.split("@", 1)[0].strip()

        if not part or part in ignored:
            continue

        # Remove transaction/reference identifiers.
        if re.fullmatch(r"[A-Z]{2,}\d{4,}[A-Z0-9]*", part):
            continue

        if re.fullmatch(r"\d{6,}", part):
            continue

        if re.fullmatch(r"\d+", part):
            continue

        if re.fullmatch(
            r"(?:YESB|HDFC|ICICI|SBI|INDB|KKBK|"
            r"AIRP|NSPB|PUNB|UTIB|BARB|SBIN)[A-Z0-9]*",
            part,
        ):
            continue

        # Keep alphabetic merchant text and common merchant symbols.
        if re.fullmatch(r"[A-Z][A-Z0-9&'. ]*", part):
            cleaned_parts.append(part)

    result = []

    for part in cleaned_parts:
        if not result or result[-1] != part:
            result.append(part)

    return " ".join(result).strip()


# =========================================================
# CATEGORY KEYWORD MATCHING
# =========================================================


def keyword_matches(keyword, text):
    """
    Match both normal and joined merchant names.

    Normal:
        ZOMATO PAYMENT -> ZOMATO

    Joined:
        ZOMATOPAYMENT123 -> ZOMATO
        SWIGGYINSTAMARTPRI -> SWIGGYINSTAMART

    Short keywords use word-boundary matching only to reduce
    false positives (for example, OLA inside another word).
    """

    keyword = clean_text(keyword).upper()
    text = clean_text(text).upper()

    if not keyword or not text:
        return False

    # Normal word-boundary matching.
    pattern = r"(?<![A-Z0-9])" + re.escape(keyword) + r"(?![A-Z0-9])"

    if re.search(pattern, text):
        return True

    # Joined matching is only used for longer merchant names.
    # This avoids false matches for short words such as OLA.
    compact_keyword = compact_text(keyword)
    compact_value = compact_text(text)

    if len(compact_keyword) >= 4:
        return compact_keyword in compact_value

    return False


# =========================================================
# MERCHANT EXTRACTION
# =========================================================


def extract_merchant(cleaned_narration, original_narration=""):
    """
    Extract a stable merchant key from a cleaned narration.

    Known merchants are detected first. For other merchants,
    the first three meaningful words are used as the key.

    This helps similar narrations share saved merchant mappings.
    """

    text = normalize_merchant_key(cleaned_narration)

    if not text:
        text = normalize_merchant_key(clean_for_category(original_narration))

    if not text:
        return "UNKNOWN"

    # Specific joined merchant names must be checked first.
    if keyword_matches("SWIGGYINSTAMART", text):
        return "SWIGGYINSTAMART"

    if keyword_matches("AMAZON PAY GROCERIES", text):
        return "AMAZON PAY GROCERIES"

    if keyword_matches("AMAZON FRESH", text):
        return "AMAZON FRESH"

    if keyword_matches("DELHI METRO RAIL", text):
        return "DELHI METRO RAIL"

    # Prefer known merchant names, longest match first.
    known_merchants = sorted(
        MERCHANT_OVERRIDES.keys(),
        key=len,
        reverse=True,
    )

    for merchant in known_merchants:
        if keyword_matches(merchant, text):
            return merchant

    # Handle common aliases.
    aliases = {
        "TIRA BEAUTY": "TIRA",
        "TIRABEAUTY": "TIRA",
        "AMAZON OAY GROCERIES": "AMAZON PAY GROCERIES",
        "AMAZON WEB SERVICES": "AWS",
    }

    for alias, canonical in aliases.items():
        if keyword_matches(alias, text):
            return canonical

    # Remove generic payment words and bank identifiers.
    ignored = {
        "UPI",
        "NEFT",
        "IMPS",
        "RTGS",
        "PAYMENT",
        "TRANSFER",
        "REF",
        "NO",
        "DR",
        "CR",
        "PAYTM",
        "PHONEPE",
        "GPAY",
        "GOOGLEPAY",
        "BHIM",
        "YESB",
        "HDFC",
        "ICICI",
        "SBI",
        "INDB",
        "KKBK",
        "AIRP",
        "NSPB",
        "PUNB",
        "UTIB",
        "BARB",
        "SBIN",
        "PAYU",
        "RAZORPAY",
    }

    tokens = []

    for token in text.split():
        token = token.strip()

        if not token or token in ignored:
            continue

        if token.isdigit():
            continue

        if re.fullmatch(r"[A-Z]{2,}\d+", token):
            continue

        tokens.append(token)

    if not tokens:
        return "UNKNOWN"

    # Use up to three initial words for unknown merchants.
    return " ".join(tokens[:3])


# =========================================================
# CATEGORY MATCHING
# =========================================================


def local_category(cleaned_narration):
    """
    Apply local classification rules.

    Priority:
    1. Specific merchant exceptions.
    2. Merchant overrides.
    3. General category keywords.
    4. Others.
    """

    text = normalize_merchant_key(cleaned_narration)

    if not text:
        return "Others"

    # Swiggy Instamart must be checked before regular Swiggy.
    if keyword_matches("SWIGGYINSTAMART", text):
        return "Groceries"

    # DMRC and Delhi Metro must always be Travel & Fuel.
    if keyword_matches("DMRC", text) or keyword_matches("DELHI METRO RAIL", text):
        return "Travel & Fuel"

    # AWS is a utility/cloud-service expense, not shopping.
    if any(
        keyword_matches(k, text)
        for k in [
            "AWS",
            "AMAZON WEB SERVICES",
            "AMAZON CLOUD",
        ]
    ):
        return "Utilities"

    # Amazon grocery purchases must be checked before Amazon.
    if any(
        keyword_matches(k, text)
        for k in [
            "AMAZON PAY GROCERIES",
            "AMAZON FRESH",
            "AMAZON OAY GROCERIES",
        ]
    ):
        return "Groceries"

    # Merchant-specific rules.
    for merchant in sorted(
        MERCHANT_OVERRIDES,
        key=len,
        reverse=True,
    ):
        if keyword_matches(merchant, text):
            return MERCHANT_OVERRIDES[merchant]

    # General category rules.
    for category, keywords in RULES:
        for keyword in keywords:
            if keyword_matches(keyword, text):
                return category

    return "Others"


# =========================================================
# SAVED MERCHANT MAPPING HELPERS
# =========================================================


def normalize_saved_categories(saved_categories):
    """
    Normalize saved merchant mappings.

    Supports the existing dictionary format:
        {
            "DELHI METRO RAIL": "Travel & Fuel",
            "ZOMATO": "Food & Dining"
        }
    """

    normalized = {}

    if not isinstance(saved_categories, dict):
        return normalized

    for key, value in saved_categories.items():
        normalized_key = normalize_merchant_key(key)
        normalized_value = normalize_category(value)

        if normalized_key:
            normalized[normalized_key] = normalized_value

    return normalized


def find_saved_category(merchant_key, cleaned_narration, saved_categories):
    """
    Find a manually saved category.

    Matching order:
    1. Exact canonical merchant key.
    2. Exact cleaned narration key (legacy mappings).
    3. Conservative merchant-key containment for longer keys.

    The containment check is deliberately conservative to avoid
    assigning one merchant's category to an unrelated merchant.
    """

    merchant_key = normalize_merchant_key(merchant_key)
    cleaned_key = normalize_merchant_key(cleaned_narration)

    if merchant_key and merchant_key in saved_categories:
        return saved_categories[merchant_key]

    if cleaned_key and cleaned_key in saved_categories:
        return saved_categories[cleaned_key]

    # Only use containment for sufficiently descriptive keys.
    # For example, DELHI METRO RAIL can match
    # DELHI METRO RAIL PAYMENT.
    if merchant_key and len(merchant_key) >= 8:
        compact_merchant = compact_text(merchant_key)
        compact_narration = compact_text(cleaned_key)

        matches = []

        for saved_key, category in saved_categories.items():
            compact_saved = compact_text(saved_key)

            if len(compact_saved) < 8:
                continue

            if (
                compact_saved in compact_narration
                or compact_merchant in compact_saved
                or compact_saved in compact_merchant
            ):
                matches.append((len(compact_saved), category))

        if matches:
            # Prefer the most specific/longest matching saved key.
            matches.sort(key=lambda item: item[0], reverse=True)
            return matches[0][1]

    return None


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

    for alias in normalized_aliases:
        if alias in normalized:
            return normalized[alias]

    for name, original in normalized.items():
        if any(alias in name for alias in normalized_aliases):
            return original

    return None


# =========================================================
# EXCEL HEADER DETECTION
# =========================================================


def read_excel_statement(file_bytes, filename):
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
# PDF HELPERS
# =========================================================


def parse_pdf_date(value):
    value = clean_text(value)

    if not value:
        return None

    match = re.search(
        r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b",
        value,
    )

    if not match:
        return None

    parsed = pd.to_datetime(
        match.group(0),
        errors="coerce",
        dayfirst=True,
    )

    return None if pd.isna(parsed) else parsed


def parse_pdf_money(value):
    value = clean_text(value)

    if not value or value in {"-", "--", "—"}:
        return None

    value = (
        value.replace(",", "")
        .replace("₹", "")
        .replace("INR", "")
        .replace("Rs.", "")
        .replace("Rs", "")
        .strip()
    )

    negative = value.startswith("(") and value.endswith(")")
    value = value.replace("(", "").replace(")", "")

    number = pd.to_numeric(value, errors="coerce")

    if pd.isna(number):
        return None

    number = float(number)

    return -abs(number) if negative else number


def _group_pdf_words_into_lines(words, tolerance=3):
    """
    Groups PDF words by vertical position while preserving
    their horizontal positions.
    """

    if not words:
        return []

    sorted_words = sorted(
        words,
        key=lambda word: (word["top"], word["x0"]),
    )

    lines = []

    for word in sorted_words:
        if not lines or abs(word["top"] - lines[-1]["top"]) > tolerance:
            lines.append(
                {
                    "top": word["top"],
                    "words": [word],
                }
            )
        else:
            lines[-1]["words"].append(word)

    for line in lines:
        line["words"].sort(key=lambda word: word["x0"])

    return lines


def _find_pdf_header_centers(line):
    """
    Locates the horizontal centers of PDF column headings.
    """

    aliases = {
        "date": [
            "date",
            "transactiondate",
            "txndate",
        ],
        "narration": [
            "narration",
            "description",
            "particulars",
            "details",
            "transactiondetails",
            "remarks",
        ],
        "cheque": [
            "chqrefno",
            "chequerefno",
            "referenceno",
        ],
        "value_date": [
            "valuedt",
            "valuedate",
        ],
        "debit": [
            "withdrawalamt",
            "withdrawalamount",
            "withdrawal",
            "debit",
            "paidout",
        ],
        "credit": [
            "depositamt",
            "depositamount",
            "deposit",
            "credit",
            "paidin",
        ],
        "balance": [
            "closingbalance",
            "balance",
        ],
    }

    words = line["words"]
    normalized = [normalize_header(word["text"]) for word in words]

    centers = {}

    for column, column_aliases in aliases.items():
        found = None

        for alias in column_aliases:
            for start in range(len(words)):
                combined = ""

                for end in range(
                    start,
                    min(start + 3, len(words)),
                ):
                    combined += normalized[end]

                    if combined == alias:
                        x0 = words[start]["x0"]
                        x1 = words[end]["x1"]
                        found = (x0 + x1) / 2
                        break

                    if len(combined) > len(alias):
                        break

                if found is not None:
                    break

            if found is not None:
                break

        if found is not None:
            centers[column] = found

    if "date" not in centers or "narration" not in centers:
        return None

    if "debit" not in centers and "credit" not in centers:
        return None

    return centers


def _assign_pdf_words_to_columns(line, centers):
    """
    Assigns words to the nearest detected column center.
    """

    ordered_columns = sorted(
        centers.items(),
        key=lambda item: item[1],
    )

    result = {column: [] for column in centers}

    for word in line["words"]:
        center = (word["x0"] + word["x1"]) / 2

        nearest_column = min(
            ordered_columns,
            key=lambda item: abs(item[1] - center),
        )[0]

        result[nearest_column].append(word["text"])

    return {column: clean_text(" ".join(values)) for column, values in result.items()}


def _is_pdf_footer(text):
    normalized = normalize_header(text)

    footer_markers = [
        "closingbalanceincludes",
        "contentsofthisstatement",
        "stateaccountbranchgstn",
        "hdfcbankgstinnumber",
        "registeredofficeaddress",
        "summary",
        "openingbalance",
        "generatedon",
        "hdfcbanklimited",
    ]

    return any(marker in normalized for marker in footer_markers)


def _is_pdf_reference(value):
    digits = re.sub(r"\D", "", value or "")
    return len(digits) >= 10


def read_pdf_statement(file_bytes, pdf_password=None):
    """
    Extracts transactions from text-based PDFs using word coordinates.

    Supports:
    - Multi-line narration
    - Separate debit and credit columns
    - Repeated pages
    - Narration continuing onto the next page
    - Password-protected PDFs
    """

    try:
        pdf = pdfplumber.open(
            BytesIO(file_bytes),
            password=pdf_password or "",
        )

    except Exception as exc:
        message = str(exc).lower()

        if "password" in message or "encrypt" in message:
            if not pdf_password:
                raise ValueError(
                    "PDF_PASSWORD_REQUIRED: This PDF is password-protected. "
                    "Please enter its password."
                )

            raise ValueError("PDF_PASSWORD_INVALID: The PDF password is incorrect.")

        raise ValueError(
            "Could not open this PDF. Please check that it is a valid PDF."
        )

    transactions = []
    current = None
    previous_centers = None

    with pdf:
        for page in pdf.pages:

            words = page.extract_words(
                x_tolerance=2,
                y_tolerance=3,
                keep_blank_chars=False,
                use_text_flow=False,
            )

            if not words:
                continue

            lines = _group_pdf_words_into_lines(words)

            centers = None
            header_line_index = None

            for index, line in enumerate(lines):
                detected = _find_pdf_header_centers(line)

                if detected:
                    centers = detected
                    header_line_index = index
                    break

            if centers is not None:
                previous_centers = centers
                data_lines = lines[header_line_index + 1 :]

            elif previous_centers is not None:
                centers = previous_centers
                data_lines = lines

            else:
                continue

            page_rows = []

            for line in data_lines:
                line_text = clean_text(" ".join(word["text"] for word in line["words"]))

                if not line_text:
                    continue

                if _is_pdf_footer(line_text):
                    break

                fields = _assign_pdf_words_to_columns(
                    line,
                    centers,
                )

                date_text = fields.get("date", "")
                narration_text = fields.get("narration", "")
                reference_text = fields.get("cheque", "")
                value_date_text = fields.get("value_date", "")

                debit_text = fields.get("debit", "")
                credit_text = fields.get("credit", "")

                parsed_date = parse_pdf_date(date_text)
                parsed_value_date = parse_pdf_date(value_date_text)

                has_reference = _is_pdf_reference(reference_text)

                is_transaction_anchor = (
                    parsed_date is not None
                    or parsed_value_date is not None
                    or has_reference
                )

                page_rows.append(
                    {
                        "top": line["top"],
                        "fields": fields,
                        "date": parsed_date,
                        "narration": narration_text,
                        "debit": parse_pdf_money(debit_text),
                        "credit": parse_pdf_money(credit_text),
                        "anchor": is_transaction_anchor,
                    }
                )

            if not page_rows:
                continue

            first_anchor_index = next(
                (index for index, row in enumerate(page_rows) if row["anchor"]),
                None,
            )

            if first_anchor_index is None:
                if current is not None:
                    for row in page_rows:
                        narration = row["narration"]

                        if narration and not row["anchor"]:
                            current["narration"] = clean_text(
                                current["narration"] + " " + narration
                            )

                continue

            if current is not None and first_anchor_index > 0:
                first_anchor_top = page_rows[first_anchor_index]["top"]

                preceding_rows = page_rows[:first_anchor_index]

                nearby_rows = [
                    row
                    for row in preceding_rows
                    if (row["narration"] and first_anchor_top - row["top"] <= 35)
                ]

                for row in nearby_rows:
                    current["narration"] = clean_text(
                        current["narration"] + " " + row["narration"]
                    )

            for row in page_rows[first_anchor_index:]:

                if row["anchor"] and row["date"] is not None:

                    if current is not None and current["narration"]:
                        transactions.append(current)

                    current = {
                        "date": row["date"],
                        "narration": row["narration"],
                        "debit": row["debit"],
                        "credit": row["credit"],
                    }

                elif current is not None and row["narration"]:

                    current["narration"] = clean_text(
                        current["narration"] + " " + row["narration"]
                    )

                    if row["debit"] is not None:
                        current["debit"] = row["debit"]

                    if row["credit"] is not None:
                        current["credit"] = row["credit"]

    if current is not None and current["narration"]:
        transactions.append(current)

    if not transactions:
        raise ValueError(
            "No transactions could be extracted. This PDF may not have "
            "a readable transaction table. Only text-based PDFs are "
            "supported; scanned or image-only PDFs are not supported."
        )

    rows = []

    for transaction in transactions:
        debit = transaction["debit"]
        credit = transaction["credit"]

        debit = abs(float(debit)) if debit is not None else 0.0
        credit = abs(float(credit)) if credit is not None else 0.0

        amount = credit - debit

        if amount == 0:
            continue

        rows.append(
            {
                "Date": transaction["date"],
                "Narration": clean_text(transaction["narration"]),
                "Amount": amount,
            }
        )

    if not rows:
        raise ValueError("No valid non-zero transactions were found in the PDF.")

    return pd.DataFrame(rows)


# =========================================================
# STATEMENT READER
# =========================================================


def read_statement(file_bytes, filename, pdf_password=None):
    if filename.lower().endswith(".pdf"):
        return read_pdf_statement(
            file_bytes,
            pdf_password=pdf_password,
        )

    if filename.lower().endswith((".xls", ".xlsx")):
        return read_excel_statement(file_bytes, filename)

    raise ValueError("Unsupported file format.")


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

    values = pd.to_numeric(cleaned, errors="coerce")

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
    c = normalize_category(category).lower()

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


def analyze_statement(
    file_bytes: bytes,
    filename: str,
    saved_categories=None,
    pdf_password=None,
):
    df = read_statement(
        file_bytes,
        filename,
        pdf_password=pdf_password,
    )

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

    amounts = parse_amounts(df)

    if amounts is None:
        raise ValueError("Could not identify an Amount, Debit, or Credit column.")

    dates = pd.to_datetime(
        df[date_col],
        errors="coerce",
        dayfirst=True,
    )

    valid = dates.notna() & amounts.notna()

    work = pd.DataFrame(
        {
            "date": dates[valid].dt.strftime("%Y-%m-%d"),
            "narration": df.loc[valid, narration_col].map(clean_text),
            "amount": amounts[valid].astype(float),
        }
    )

    work = work[(work["narration"] != "") & (work["amount"] != 0)].reset_index(
        drop=True
    )

    if work.empty:
        raise ValueError(
            "No valid transactions were found. Check the date, "
            "narration and amount columns."
        )

    months = pd.to_datetime(work["date"]).dt.strftime("%Y-%m").unique().tolist()

    if len(months) != 1:
        raise ValueError(
            "This statement contains transactions from more than one month. "
            "Upload one month's statement at a time."
        )

    month = months[0]

    # Clean narration while retaining the original narration.
    work["cleaned_narration"] = work["narration"].map(clean_for_category)

    # -----------------------------------------------------
    # Normalize saved merchant mappings.
    # -----------------------------------------------------

    normalized_saved_categories = normalize_saved_categories(saved_categories)

    # -----------------------------------------------------
    # Extract stable merchant keys.
    # -----------------------------------------------------

    work["merchant_key"] = work.apply(
        lambda row: extract_merchant(
            row["cleaned_narration"],
            row["narration"],
        ),
        axis=1,
    )

    # -----------------------------------------------------
    # Category assignment.
    #
    # Priority:
    # 1. Saved mapping for canonical merchant key.
    # 2. Saved mapping for legacy full narration key.
    # 3. Local merchant/category rules.
    # 4. Others.
    # -----------------------------------------------------

    def classify_transaction(row):
        merchant_key = normalize_merchant_key(row["merchant_key"])

        legacy_key = normalize_merchant_key(row["cleaned_narration"])

        saved_category = find_saved_category(
            merchant_key,
            legacy_key,
            normalized_saved_categories,
        )

        if saved_category is not None:
            return normalize_category(saved_category)

        return normalize_category(local_category(row["cleaned_narration"]))

    work["category"] = work.apply(
        classify_transaction,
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

        highest_category = normalize_category(debit.loc[idx, "category"])

        grouped = (
            debit.groupby("category")["debit_amount"].sum().sort_values(ascending=False)
        )

        category_totals = {
            normalize_category(k): round(float(v), 2) for k, v in grouped.items()
        }

        most_expensive_category = normalize_category(grouped.index[0])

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
                "narration": row["narration"],
                "cleaned_narration": row["cleaned_narration"],
                "merchant_key": row["merchant_key"],
                "category": normalize_category(row["category"]),
                "amount": round(float(row["amount"]), 2),
                "payment_mode": row["payment_mode"],
            }
        )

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
