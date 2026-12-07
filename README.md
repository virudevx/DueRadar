# DuesRadar — Delayed-Payment Recovery Copilot for MSMEs

## Vertical
Industries

## Problem identified
Micro and small suppliers in India routinely wait 60 to 120 days for payment on invoices that are legally due in 45 days. Most do not know that the buyer owes them compound interest at three times the RBI bank rate from day 46, that the buyer loses an income-tax deduction under Section 43B(h) if it pays them late, or that they can file a reference with their State's MSE Facilitation Council through the MSME Samadhaan portal. Tracking overdue invoices in spreadsheets, calculating interest, and writing firm but polite follow-ups takes time a two-person business does not have, so money stays uncollected and working capital dries up.

## Target audience
- **Primary user:** Owner or accountant of a Udyam-registered micro or small enterprise (manufacturer or service provider) with 5 to 200 open invoices across 3 to 30 buyers.
- **Persona:** Sunita Patil, 41, runs a 12-person precision-machining shop in Talegaon (Pune) with Udyam registration as a Small enterprise. ₹38 lakh is outstanding across 6 buyers (18 invoices). She uses Tally for accounting and WhatsApp for follow-ups, has no legal team, and does not know what MSEFC is.
- **Secondary user:** A chartered accountant managing receivables and Section 43B(h) reconciliations for several MSME clients.

## Proposed solution
DuesRadar is a deterministic delayed-payment recovery copilot for Indian micro and small suppliers. Upload an invoice CSV (or load the built-in 18-invoice Pune precision-machining sample) to get a priority-ranked buyer ledger showing statutory overdue days, Section 16 compound interest accrued, and Section 43B(h) buyer tax-deduction exposure. For each buyer, the engine explains its score and recommended next action in plain English, generates stage-calibrated Email and WhatsApp reminders, and compiles a downloadable MSEFC-ready case summary. Every figure updates dynamically when you change the as-of date, RBI bank rate assumption, or record a payment.

## Approach and logic
All business logic runs in pure, side-effect-free functions under `engine/` with zero external API calls on the critical path. Every output includes a `reasons: list[str]` audit trail.

- **45-day statutory clock & 15/45-day Section 43B(h) clock (`engine/clock.py`, `engine/constants.py`):**
  - `acceptance_date` defaults to `invoice_date` when omitted (flagged with `acceptance_assumed = True` and labelled `(assumption)` in the UI).
  - `statutory_due_date = acceptance_date + 45 days` (`DAYS_STATUTORY = 45`, Section 15/16 MSMED Act).
  - `agreed_due_date = acceptance_date + min(agreed_credit_days, 45)` when a written agreement exists; else `acceptance_date + 15 days` (`DAYS_NO_AGREEMENT = 15`, Section 43B(h) Income-tax Act / Section 37 Income-tax Act, 2025).
  - `overdue_days = max(0, as_of_date - statutory_due_date)` (0 if settled in full).
  - `fy_end_after(agreed_due_date)` resolves the next `31 March` on or after the 43B(h) deadline.
- **Compound interest with monthly rests (`engine/interest.py`):**
  - Annual rate `r = 3 × bank_rate` (`RATE_MULTIPLIER = 3`; `DEFAULT_BANK_RATE = 0.065` -> `19.50% p.a.`, user-editable assumption).
  - Monthly rate `m = r / 12`. Interest runs from `statutory_due_date + 1 day` to `min(as_of_date, payment_date)` inclusive.
  - Full monthly rests use 30-day blocks (`n = total_days // 30`, bounded at `MAX_INTEREST_MONTHS = 60`): `balance = principal × (1 + m)^n`.
  - Remaining days `d = total_days % 30` add simple interest: `balance × m × (d / 30)` (`PARTIAL_MONTH_DAYS = 30`). Intermediate balances remain unrounded; final figures round to 2 decimals.
  - Partial payments compute pre-payment interest on original principal through `payment_date` and post-payment interest on remaining outstanding from `payment_date + 1 day`.
- **Section 43B(h) buyer exposure (`engine/exposure.py`):**
  - Active only when `as_of_date > agreed_due_date`, `outstanding > 0`, `supplier_classification in {"Micro", "Small"}`, `not supplier_is_trader`, and `udyam_registered` is `True`.
- **Recovery stages 0–4 (`engine/stage.py`):**
  - Stage `0` (**Not due**): `0` days overdue (`none`)
  - Stage `1` (**Just due**): `1–15` days (`gentle`, no interest mention)
  - Stage `2` (**Overdue**): `16–45` days (`firm`, states Section 16 interest accruing and amount)
  - Stage `3` (**Seriously overdue**): `46–90` days (`final notice`, quotes accrued interest, daily accrual, and Section 43B(h) 31 March risk when eligible)
  - Stage `4` (**Escalate**): `>= 91` days overdue or `buyer_unresponsive = True` (`MSEFC pre-filing notice`, cites 7-day window, 90-day MSEFC decision, and 75% appeal deposit)
- **Buyer priority score (`engine/priority.py`, 0–100):**
  - `40%` × `(buyer outstanding / max buyer outstanding)`
  - `30%` × `(min(oldest_overdue_days, 180) / 180)`
  - `20%` × `(buyer interest / total accrued interest)`
  - `10` bonus points if Section 43B(h) exposure is active
- **Recommended-action rules (`engine/actions.py`):**
  - Softens by one stage if the buyer paid `>= 1` invoice within the last 30 days (`RECENT_PAYMENT_SOFTEN_DAYS = 30`).
  - Triggers `"Consolidate into a single statement and send one firm notice"` when `>= 3` open invoices are at Stage `>= 2`.
  - Recommends MSEFC Samadhaan reference (`MSEFC_DECISION_DAYS = 90`, `APPEAL_DEPOSIT_PCT = 75`) at Stage 4 when Udyam-registered, or `"Register on Udyam first"` when not Udyam-registered.
- **Input validation rules (`services/loader.py`):**
  - Enforces `MAX_FILE_MB = 2` MB and `MAX_ROWS = 2000` rows before parsing.
  - Required columns: `invoice_no`, `buyer_name`, `invoice_date`, `amount`. Optional: `buyer_gstin` (15-char check), `buyer_email`, `buyer_whatsapp`, `acceptance_date`, `written_agreement`, `agreed_credit_days`, `paid_amount`, `payment_date`, `buyer_unresponsive`.
  - Strict date formats `YYYY-MM-DD` or `DD/MM/YYYY`; `amount > 0`; `0 <= paid_amount <= amount`; `payment_date >= invoice_date`; rejects duplicate `invoice_no` within normalized `buyer_name`; returns row-level rejections CSV without raising. Invalid optional `buyer_email` / `buyer_whatsapp` values are ignored with loader warnings so valid invoices still import.
- **Prefilled Gmail & WhatsApp drafts (`services/deep_links.py`, `engine/documents.py`):**
  - Deterministic `reminder_subject(buyer_result, settings)` matches Stages `0–4` and summarises counts when `> 3` invoices are open.
  - `validate_email` rejects spaces, missing/extra `@`, empty parts, and `\r`/`\n` header-injection attempts; `build_gmail_compose_url` uses `urllib.parse.urlencode` for `https://mail.google.com/mail/?view=cm&fs=1&...` (with a compact summary fallback if the URL exceeds `7,000` characters).
  - `normalise_whatsapp_number` normalises digits to E.164 format (default `+91` India without double-prefixing `91`, bounded to `7–15` digits); `build_whatsapp_url` uses `urllib.parse.quote` for `https://wa.me/{E164_NUMBER}?text=...` (keeping messages under `900` characters).
  - Explicit user review checkboxes are required before either external link is enabled; nothing is sent automatically and no credentials or OAuth are used.
- **Sources:** Ministry of MSME [Samadhaan Portal](https://samadhaan.msme.gov.in/) (Sections 15, 16, 18, 19 MSMED Act 2006); Income-tax Act Section 43B(h) (Section 37 of the Income-tax Act, 2025 from 1 April 2026). The RBI bank rate (`6.50%` default) is a user-editable assumption; confirm the prevailing rate on `rbi.org.in`.

## Technology stack
Python 3.11, Streamlit (`1.68.0`), pandas (`3.1.2`), pydantic v2 (`2.14.4`), pytest (`9.2.0`); Streamlit Community Cloud. Zero database, zero authentication, zero external runtime dependencies.

## How it works
1. Open DuesRadar to land on Home with **Upload invoices CSV** and **Load sample data**.
2. Click **Load sample data** to load 18 realistic invoices across 6 buyers (`₹38,00,000.00` total principal outstanding as of `2026-12-08`), or upload your own CSV (invalid rows are isolated into a downloadable rejection CSV).
3. View the **Recovery Dashboard** with four KPI cards (`Total outstanding`, `Overdue outstanding`, `Statutory interest accrued`, `Buyers with 43B(h) exposure`), the priority-sorted buyer ledger table, and a single bar chart of outstanding principal by buyer.
4. Select any buyer and click **Open Buyer Detail** to inspect priority score breakdown, recommended next action with audit reasons, per-invoice 45-day and 43B(h) clocks, and month-by-month interest schedule expanders.
5. In **Send the reminder**, switch between the **Email** and **WhatsApp** tabs, enter the buyer's email or WhatsApp number (default `+91` India), review or edit the engine-generated draft, check the confirmation box, and click **Open in Gmail** or **Open in WhatsApp** to open a prefilled draft (or copy/download `.txt` as fallback).
6. Click **Generate MSEFC case summary** to preview and download a structured Markdown summary (`Parties`, `Udyam Details`, `Invoice Schedule`, `Interest Computation Table`, `Total Claim`, `Statement of Facts`, `Document Checklist`).
7. Open **Settings** to change the **As-of date**, **RBI Bank Rate (assumption)**, or supplier profile (`Micro`/`Small`/`Medium`, trader toggle, Udyam status) and watch every calculation and recommendation recalculate immediately.
8. Return to **Buyer Detail** and submit **Mark payment received** on an invoice to freeze interest on that payment date and see the buyer's priority and recommended action downgrade.
9. Review **About** for statutory references, documented calculation assumptions, data privacy (session-only memory), and the informational disclaimer.

## Deployment instructions (local)
```bash
git clone <your-repo-url>
cd DueRadar
python -m venv venv
# Windows PowerShell: .\venv\Scripts\Activate.ps1
# macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
pytest -v
streamlit run app.py
```

## Assumptions and limitations
- Missing `acceptance_date` defaults to `invoice_date` and is flagged as `(assumption)`.
- The RBI bank rate default (`6.50% p.a.`, yielding `19.50% p.a.` at `3 ×`) is an editable assumption; verify on `rbi.org.in` before relying on figures.
- Monthly rests use 30-day monthly intervals (`PARTIAL_MONTH_DAYS = 30`, bounded to 60 months); partial payments apply pre-payment accrual on original amount and post-payment accrual on remaining principal.
- **Informational only:** Not legal or tax advice; verify all calculations with a chartered accountant before filing.
- No persistence, database, authentication, OAuth, WhatsApp Business API, or automated sending (session memory only; contact details are never written to disk).
- **Gmail & WhatsApp draft link limitations:** Users must already be signed in to Gmail or WhatsApp/WhatsApp Web; browser URL length limits (~7,000 chars for Gmail) and WhatsApp character caps (900 chars) trigger compact fallbacks while preserving full copy/download access; DuesRadar cannot confirm whether a message was sent, delivered, or read.

## Live application link
`https://<your-app>.streamlit.app` *(Deploy branch `main`, file `app.py` on Streamlit Community Cloud after pushing to GitHub, then replace this placeholder with your live URL.)*

## Testing evidence
- **Automated unit & integration tests (`pytest -v`):** 36/36 tests passing across `tests/test_clock.py`, `tests/test_interest.py`, `tests/test_exposure.py`, `tests/test_stage_priority.py`, `tests/test_loader.py`, `tests/test_documents.py`, and `tests/test_deep_links.py` (including known-answer Section 16 calculations, payment-stop checks, agreement capping, 43B(h) exclusions, all stage boundaries, 2 MB / 2,000-row limits, sample CSV 0-rejection check, optional invalid contact warning handling, all 4 reminder tones + subject lines + `< 900` char WhatsApp validation, URL encoding & Gmail/WhatsApp safety bounds, MSEFC summary completeness, and zero Streamlit imports under `engine/` or `services/deep_links.py`).
- **Local interactive verification:** Verified via headless browser across desktop (`1280×800`) and mobile (`390×844`) viewports: sample data load (`₹38,00,000.00` total, `4` exposed buyers), Settings bank-rate recalculation (`6.50%` → `8.00%`) and as-of date shift, Buyer Detail interest schedules and Mark Payment Received downgrade, Send the reminder (Email & WhatsApp validation, review gating, exact `mail.google.com` and `wa.me` prefilled URLs, cross-buyer contact isolation, `.txt` / `.md` downloads), and broken CSV row-level rejection handling without crashes.
