# FINSYY — web version

This project converts the Streamlit prototype into a React + FastAPI website.

## What it does

- Accepts one XLS/XLSX statement at a time.
- Detects common date, narration, amount, debit and credit column headers locally.
- Validates that all parsed transactions belong to one calendar month.
- Applies the original keyword rules locally, including AWS and Amazon grocery exceptions.
- Shows every debit category, the highest individual debit, the most expensive category, broad roll-ups, and a transaction verification table.
- Saves only monthly aggregates in SQLite. Transaction rows and narrations are never inserted into the database.
- Compares saved months by category.
- Uses a single shared password for private personal access.

## Important differences / review before deployment

1. The original Streamlit app used GPT-4o to infer arbitrary spreadsheet layouts and extract transactions. This version deliberately does **not** upload the spreadsheet to OpenAI. It parses locally using common column-header names. If your bank uses different headers, add those exact header names to the alias lists in `backend/processor.py` rather than sending the statement to an external AI service.
2. Existing keyword rules are preserved. Health is an added category with common pharmacy, hospital, clinic and medical keywords. Review this list and adjust it to your own statements.
3. Unknown narrations use a local short-name fallback; they are not sent to an AI model. Person names may therefore become a short category label, matching the intent of the original fallback.
4. The original app extracted payment modes with AI. This version currently shows `Unknown` for payment mode because payment-mode parsing is not required for the requested verification table. It can be added locally if your statement has a payment mode column.
5. Broad roll-up: Health → Health; Utilities → Utilities; Investments → Investments; all remaining categories → Expenses. These are mutually exclusive.
6. The current analysis table is held in browser memory for the active session only. Do not keep the page open on a shared/public computer.

## Run locally

### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Set FINSYY_APP_PASSWORD and DB_PATH=./finsyy.db in .env for local testing
uvicorn main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
cp .env.example .env
# Set VITE_API_URL=http://localhost:8000
npm run dev
```

## Deploy

### Render backend
- Create a Python Web Service with `backend` as the Root Directory.
- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn main:app --host 0.0.0.0 --port $PORT`
- Add environment variables:
  - `FINSYY_APP_PASSWORD`: long unique password
  - `FRONTEND_ORIGIN`: exact Vercel site URL
  - `DB_PATH`: `/var/data/finsyy.db`
- Attach a Render persistent disk mounted at `/var/data`. SQLite history will not persist on Render's ephemeral filesystem. Persistent disks may require a paid Render service.

### Vercel frontend
- Import the repository and set Root Directory to `frontend`.
- Framework: Vite.
- Build command: `npm run build`
- Output directory: `dist`
- Environment variable: `VITE_API_URL=https://YOUR-RENDER-SERVICE.onrender.com`
- Redeploy after adding/changing environment variables.

## Privacy notes

- The Excel file is processed in backend memory and is not saved to disk by the application.
- No transaction-level rows, narrations, account details or original Excel files are written to SQLite.
- The database contains month, highest debit amount/category, most expensive category, all category totals and broad category totals.
- This app avoids OpenAI calls in the default implementation. That means no statement narration is sent to OpenAI by this version.
- Hosting providers still process infrastructure/network data. Protect the website with the password, use HTTPS, keep the Render API private behind the password, and never commit `.env` files.
