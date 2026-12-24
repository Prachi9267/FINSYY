import os
import hashlib
import logging
from typing import Optional

from fastapi import FastAPI, UploadFile, File, Header, HTTPException, Form
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from processor import analyze_statement
from database import (
    init_db,
    save_month,
    get_history,
    get_month,
    compare_months,
    get_merchant_categories,
    save_merchant_category,
    delete_month,
)

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("finsyy")

app = FastAPI(title="FINSYY API", version="1.4.0")

frontend_origin = os.getenv("FRONTEND_ORIGIN", "*")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[x.strip() for x in frontend_origin.split(",") if x.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "X-App-Password"],
)


@app.on_event("startup")
def startup():
    init_db()
    logger.info("FINSYY API started.")


def require_password(x_app_password: Optional[str]):
    expected = os.getenv("FINSYY_APP_PASSWORD")

    if not expected:
        raise HTTPException(
            status_code=503,
            detail="FINSYY_APP_PASSWORD is not configured.",
        )

    if x_app_password != expected:
        raise HTTPException(
            status_code=401,
            detail="Incorrect app password.",
        )


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/analyze")
async def analyze(
    file: UploadFile = File(...),
    pdf_password: Optional[str] = Form(default=None),
    x_app_password: Optional[str] = Header(default=None),
):
    require_password(x_app_password)

    original_filename = file.filename or "uploaded_statement"
    filename = original_filename.lower()

    if not filename.endswith((".xlsx", ".xls", ".pdf")):
        raise HTTPException(
            status_code=400,
            detail="Please upload an XLS, XLSX, or PDF file.",
        )

    content = await file.read()

    if not content:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")

    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File exceeds the 10 MB limit.")

    file_hash = hashlib.sha256(content).hexdigest()

    logger.info(
        "FINSYY UPLOAD | filename=%s | size=%s bytes | sha256=%s",
        original_filename,
        len(content),
        file_hash,
    )

    try:
        saved_categories = get_merchant_categories()

        result = analyze_statement(
            content,
            filename,
            saved_categories,
            pdf_password=pdf_password,
        )

        logger.info(
            "FINSYY RESULT | filename=%s | sha256=%s | month=%s | transactions=%s",
            original_filename,
            file_hash,
            result.get("month"),
            len(result.get("transactions") or []),
        )

        return result

    except ValueError as exc:
        message = str(exc)

        logger.warning(
            "FINSYY VALIDATION ERROR | filename=%s | sha256=%s | error=%s",
            original_filename,
            file_hash,
            message,
        )

        if message.startswith("PDF_PASSWORD_REQUIRED:"):
            raise HTTPException(
                status_code=422,
                detail=message.replace("PDF_PASSWORD_REQUIRED:", "", 1).strip(),
            )

        if message.startswith("PDF_PASSWORD_INVALID:"):
            raise HTTPException(
                status_code=422,
                detail=message.replace("PDF_PASSWORD_INVALID:", "", 1).strip(),
            )

        raise HTTPException(status_code=422, detail=message)

    except Exception:
        logger.exception(
            "FINSYY ANALYSIS ERROR | filename=%s | sha256=%s",
            original_filename,
            file_hash,
        )

        raise HTTPException(
            status_code=500,
            detail="Could not analyse the statement. Please check the file and try again.",
        )


@app.get("/merchant-categories")
def merchant_categories(
    x_app_password: Optional[str] = Header(default=None),
):
    require_password(x_app_password)
    return {"mappings": get_merchant_categories(as_list=True)}


@app.post("/merchant-categories")
def create_or_update_merchant_category(
    payload: dict,
    x_app_password: Optional[str] = Header(default=None),
):
    require_password(x_app_password)

    merchant_key = str(payload.get("merchant_key", "")).strip()
    display_name = str(payload.get("display_name", merchant_key)).strip()
    category = str(payload.get("category", "")).strip()

    if not merchant_key or not category:
        raise HTTPException(
            status_code=400,
            detail="merchant_key and category are required.",
        )

    if len(merchant_key) > 160 or len(display_name) > 160 or len(category) > 80:
        raise HTTPException(
            status_code=400,
            detail="Merchant name or category is too long.",
        )

    try:
        return save_merchant_category(merchant_key, display_name, category)
    except Exception:
        logger.exception("FINSYY MERCHANT CATEGORY SAVE ERROR")
        raise HTTPException(
            status_code=500,
            detail="Could not save merchant category.",
        )


@app.get("/monthly-history")
def monthly_history(
    x_app_password: Optional[str] = Header(default=None),
):
    require_password(x_app_password)
    return get_history()


@app.get("/month/{month}")
def monthly_detail(
    month: str,
    x_app_password: Optional[str] = Header(default=None),
):
    require_password(x_app_password)

    result = get_month(month)

    if result is None:
        raise HTTPException(status_code=404, detail="No saved summary for this month.")

    return result


@app.delete("/month/{month}")
def delete_month_endpoint(
    month: str,
    x_app_password: Optional[str] = Header(default=None),
):
    require_password(x_app_password)

    try:
        deleted = delete_month(month)

        if not deleted:
            raise HTTPException(
                status_code=404,
                detail="No saved summary exists for this month.",
            )

        return {
            "deleted": True,
            "month": month,
            "message": "Monthly summary deleted. Merchant mappings were preserved.",
        }

    except HTTPException:
        raise
    except Exception:
        logger.exception("FINSYY MONTHLY SUMMARY DELETE ERROR")
        raise HTTPException(
            status_code=500,
            detail="Could not delete this monthly summary.",
        )


@app.post("/save-month")
def save_month_endpoint(
    payload: dict,
    x_app_password: Optional[str] = Header(default=None),
):
    require_password(x_app_password)

    required = {
        "month",
        "highest_transaction",
        "highest_category",
        "most_expensive_category",
        "most_expensive_category_amount",
        "category_totals",
        "broad_category_totals",
    }

    if not required.issubset(payload):
        raise HTTPException(status_code=400, detail="Monthly summary is incomplete.")

    try:
        return save_month(
            payload,
            overwrite=bool(payload.get("overwrite", False)),
        )

    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    except Exception:
        logger.exception("FINSYY MONTHLY SUMMARY SAVE ERROR")
        raise HTTPException(
            status_code=500,
            detail="Could not save this monthly summary.",
        )


@app.get("/compare")
def compare(
    month1: str,
    month2: str,
    x_app_password: Optional[str] = Header(default=None),
):
    require_password(x_app_password)
    return compare_months(month1, month2)
