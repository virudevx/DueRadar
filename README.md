# DuesRadar — Delayed-Payment Recovery Copilot for MSMEs

> Upload invoices, compute MSMED Act Section 16 compound interest and Section 43B(h) buyer tax exposure in one click, and open prefilled Gmail/WhatsApp recovery drafts or an MSEFC-ready case summary.

## Vertical
**Industries** *(Hack2skill — "Campus & Industries | Build Smarter Ecosystems")*

## Problem identified
Micro and small suppliers in India routinely wait 60 to 120 days for payment on invoices that are legally due in 45 days. Most do not know that the buyer owes them compound interest at three times the RBI bank rate from day 46, that the buyer loses an income-tax deduction under Section 43B(h) if it pays them late, or that they can file a reference with their State's MSE Facilitation Council through the MSME Samadhaan portal. Tracking overdue invoices in spreadsheets, calculating interest, and writing firm but polite follow-ups takes time a two-person business does not have, so money stays uncollected and working capital dries up.

## Target audience
- **Primary user:** Owner or accountant of a Udyam-registered micro or small enterprise (manufacturer or service provider) with 5 to 200 open invoices across 3 to 30 buyers.
- **Persona:** Sunita Patil, 41, runs a 12-person precision-machining shop in Talegaon (Pune) with Udyam registration as a Small enterprise. ₹38 lakh is outstanding across 6 buyers (18 invoices). She uses Tally for accounting and WhatsApp for follow-ups, has no legal team, and does not know what MSEFC is.
- **Secondary user:** A chartered accountant managing receivables and Section 43B(h) reconciliations for several MSME clients.

## Proposed solution & key features
DuesRadar is a deterministic delayed-payment recovery copilot for Indian micro and small suppliers.
- **1-click sample dataset & CSV import:** Validate uploaded CSVs (2 MB / 2,000-row cap, strict date checks, per-buyer deduplication) with a formula-safe downloadable rejection report, or load 18 realistic Pune precision-machining invoices across 6 buyers immediately.
- **Priority-ranked buyer recovery ledger:** Scores every buyer `0–100` using transparent `40/30/20/10` weights with plain-English `reasons` and highlights active Section 43B(h) buyer tax-deduction exposure.
- **Section 16 compound interest schedules:** Computes monthly compound rests at `3 × RBI bank rate` (default `6.50%` assumption → `19.50% p.a.`) with full month-by-month audit tables.
- **Live context-aware recalculation:** Changing `As-of date`, `RBI Bank Rate`, supplier classification, or recording a partial/full payment recalculates every metric, stage, priority score, and recommended action.
- **Prefilled Gmail & WhatsApp drafts:** Generates stage-appropriate Email and `< 900`-char WhatsApp notices with explicit review gating and safe URL encoding (`mail.google.com` & `wa.me`) — never sending automatically.
- **MSEFC case summary export:** Produces a structured Markdown summary (`Parties`, `Udyam Details`, `Invoice Schedule`, `Interest Computation Table`, `Total Claim`, `Statement of Facts`, `Document Checklist`) ready for CA verification.

## Architecture & approach
```mermaid
flowchart LR
    CSV["CSV Upload / Sample Data"] --> Loader["services/loader.py\n(Size & Row Caps, Pydantic Validation)"]
    Loader -->|Valid Invoices + Warnings| State["st.session_state + @st.cache_data\n(SHA-256 Keyed)"]
    Settings["3_Settings.py\n(As-of Date, Bank Rate, Udyam Profile)"] --> State
    State --> Pipeline["engine/pipeline.py\nclock → interest → exposure → stage → priority → actions"]
    Pipeline --> Dash["1_Dashboard.py\n(KPI Bento, Ranked Ledger, Altair Bar Chart)"]
    Pipeline --> Detail["2_Buyer_Detail.py\n(Clocks, Schedules, Mark Paid)"]
    Detail --> Docs["engine/documents.py + services/deep_links.py\n(Gmail / WhatsApp URLs, MSEFC .md)"]
```

### Deterministic logic & legal sources
All business rules live in pure Python functions under `engine/` with zero Streamlit imports and zero external network calls:
- **45-day statutory & 15/45-day Section 43B(h) clocks (`engine/clock.py`, `engine/constants.py`):**
  - `acceptance_date` defaults to `invoice_date` when omitted (`acceptance_assumed = True`, labelled `(assumption)`).
  - `statutory_due_date = acceptance_date + 45 days` (`DAYS_STATUTORY = 45`, Section 15/16 MSMED Act).
  - `agreed_due_date = acceptance_date + min(agreed_credit_days, 45)` with written agreement; else `acceptance_date + 15 days` (`DAYS_NO_AGREEMENT = 15`, Section 43B(h) Income-tax Act / Section 37 Income-tax Act, 2025).
  - `fy_end_after(agreed_due_date)` locates the next `31 March` on or after the 43B(h) deadline.
- **Section 16 compound interest (`engine/interest.py`):**
  - Annual rate `r = 3 × bank_rate` (`DEFAULT_BANK_RATE = 0.065` → `19.50% p.a.` assumption); monthly rate `m = r / 12`.
  - Runs from `statutory_due_date + 1 day` to `min(as_of_date, payment_date)` inclusive using 30-day monthly rests (`n = total_days // 30`, bounded at `MAX_INTEREST_MONTHS = 60`): `balance = principal × (1 + m)^n`, plus simple interest `balance × m × (d / 30)` for remaining days.
  - Partial payments accrue pre-payment interest on original principal through `payment_date` and post-payment interest on remaining principal from `payment_date + 1 day`.
- **Section 43B(h) exposure (`engine/exposure.py`):** Fires only when `as_of_date > agreed_due_date`, `outstanding > 0`, `supplier_classification in {"Micro", "Small"}`, `not supplier_is_trader`, and `udyam_registered` is `True`.
- **Recovery stages 0–4 (`engine/stage.py`):** `0` Not due (`0` days), `1` Just due (`1–15` days, gentle — no interest mention), `2` Overdue (`16–45` days, firm), `3` Seriously overdue (`46–90` days, final notice + 43B(h) when eligible), `4` Escalate (`>= 91` days or `buyer_unresponsive = True`, MSEFC pre-filing notice citing `90`-day decision and `75%` appeal deposit).
- **Buyer priority score (`engine/priority.py`, 0–100):** `40%` normalised outstanding (`buyer / max`), `30%` oldest overdue days (capped at `180`), `20%` interest share (`buyer / total`), `+10` bonus if 43B(h) exposure is active.
- **Recommended-action rules (`engine/actions.py`):** Softens by one stage if the buyer paid within the last `30` days; consolidates when `>= 3` open invoices are at Stage `>= 2`; recommends MSEFC Samadhaan reference when Stage 4 and Udyam-registered (or `"Register on Udyam first"` otherwise).
- **Sources:** Ministry of MSME [Samadhaan Portal](https://samadhaan.msme.gov.in/) (Sections 15, 16, 18, 19 MSMED Act 2006); Income-tax Act Section 43B(h) (Section 37 of the Income-tax Act, 2025 from 1 April 2026). Confirm current RBI bank rate on `rbi.org.in`.

## Technology stack
- **App & UI:** Python `3.11`, Streamlit (`1.68.0`), Altair (`6.4.0` bundled with Streamlit)
- **Data & Validation:** pandas (`3.1.2`), Pydantic v2 (`2.14.4`)
- **Quality & Testing:** pytest (`9.2.0`), Ruff, GitHub Actions CI, Streamlit Community Cloud

## How it works
1. Open DuesRadar to land on **Home** with **Upload invoices CSV** and **Load sample data →**.
2. Click **Load sample data →** (30-second tour) or upload a CSV (invalid rows export safely in a formula-neutralized rejection CSV).
3. Review the **Recovery Dashboard** (`Total outstanding`, `Overdue outstanding`, `Statutory interest`, `43B(h) buyers`, sortable buyer ledger, and single `Outstanding principal by buyer` bar chart).
4. Open **Buyer Detail** for priority breakdown with score-weight pills, invoice 45-day / 43B(h) clocks, month-by-month interest schedules, and **Mark payment received**.
5. Under **Send the reminder**, switch between **Email** (`Open in Gmail`) and **WhatsApp** (`Open in WhatsApp`, `< 900` chars), enter buyer contact info, review the warm-paper draft, check the confirmation box, and open the prefilled external draft (or copy/download `.txt`).
6. Click **Generate MSEFC case summary** to preview on a warm-paper document card and download `.md`.
7. Open **Settings** to change `As-of date`, `RBI Bank Rate (assumption)`, or Udyam profile and watch every number recalculate live.
8. Check **About** for legal constants, assumptions, session-only privacy statement, and disclaimer.

## Screenshots

| Recovery Dashboard | Buyer Detail & Action Audit Trail |
|---|---|
| ![DuesRadar Recovery Dashboard](docs/dashboard.png) | ![DuesRadar Buyer Detail](docs/buyer_detail.png) |

## Project structure
```text
DueRadar/
├── app.py                     # Streamlit entry point, cached state sync, Home page
├── pages/
│   ├── 1_Dashboard.py         # KPI bento row, ranked buyer ledger, Altair bar chart
│   ├── 2_Buyer_Detail.py      # Clocks, schedules, mark paid, Gmail/WhatsApp, MSEFC .md
│   ├── 3_Settings.py          # As-of date, RBI bank rate assumption, supplier profile
│   └── 4_About.py             # Legal stat tiles, methodology, privacy, disclaimer
├── engine/                    # Pure Python business logic (zero Streamlit imports)
│   ├── constants.py           # Statutory constants and Indian Rupee formatter
│   ├── models.py              # Pydantic v2 Invoice, Settings, and Result schemas
│   ├── clock.py               # 45-day / 15-45 day clocks & FY-end helper
│   ├── interest.py            # Section 16 compound interest with monthly rests
│   ├── exposure.py            # Section 43B(h) eligibility & exposure logic
│   ├── stage.py               # Stage 0–4 classification
│   ├── priority.py            # 0–100 priority scoring with plain-English reasons
│   ├── actions.py             # Recommended next action rules
│   ├── documents.py           # Reminder subject/body, compact fallbacks, MSEFC summary
│   └── pipeline.py            # run_all(invoices, settings) -> EngineResult
├── services/
│   ├── loader.py              # CSV cap/schema validator, formula-safe rejection export
│   ├── deep_links.py          # Pure email/WhatsApp validation & URL encoding
│   ├── state.py               # Shared session-state init, SHA-256 cache & dataset sync
│   ├── ui.py                  # Neo-Fintech Stitch theme CSS, st.html cards & badges
│   └── ai.py                  # Disabled optional AI stub (no network calls)
├── data/
│   ├── sample_invoices.csv    # 18 realistic invoices across 6 Pune buyers
│   └── sample_profile.json    # Sample supplier profile (Patil Precision Works)
├── docs/                      # Compressed UI screenshots for documentation
├── tests/                     # Pytest unit, integration, security, and AppTest E2E
├── .streamlit/config.toml     # Neo-Fintech dark theme configuration
├── .github/workflows/ci.yml   # CI lint + pytest workflow on main
├── .env.example               # Environment variable template (none required)
├── pyproject.toml             # Ruff, pytest, and coverage configuration
├── requirements.txt           # Pinned runtime dependencies
└── LICENSE                    # MIT License
```

## Setup and run instructions (local)
```bash
git clone https://github.com/virudevx/DueRadar.git
cd DueRadar
python -m venv venv
# Windows PowerShell: .\venv\Scripts\Activate.ps1
# macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Environment variables
No environment variables or API keys are required to run DuesRadar. See [.env.example](.env.example) if extending optional features in the future; never commit `.env` or `.streamlit/secrets.toml`.

## Testing and linting
```bash
pytest -v
uvx ruff check .
uvx ruff format --check .
uvx pip-audit -r requirements.txt
```

## Live application link
- **Public App:** https://dueradar-hc9akg5eszsaftrklm9pme.streamlit.app/
- **Repository:** https://github.com/virudevx/DueRadar

## Assumptions, limitations, and future scope
- **Assumptions:** Blank `acceptance_date` defaults to `invoice_date` (`(assumption)`); `bank_rate` defaults to `6.50% p.a.` (`19.50% p.a.` at `3×`) as an editable assumption; Section 16 monthly rests use 30-day blocks bounded to 60 months; partial payments apply pre-payment interest on original principal and post-payment interest on remaining principal.
- **Limitations:** Informational only — not legal or tax advice; verify all figures with a chartered accountant before filing. Session-memory only (no database, user auth, or automated message sending). Gmail compose URLs exceeding `7,000` characters and WhatsApp drafts exceeding `900` characters fall back to compact summaries while preserving full copy/download access.
- **Future scope:** Optional persistence for CA multi-client portfolios, Tally XML/JSON import adapter, and verified multilingual reminder templates.

## Contributing & license
Pull requests and issues targeting deterministic MSMED Act calculations or validation improvements should run `pytest -v` and `ruff check .` on `main`. Released under the [MIT License](LICENSE).
