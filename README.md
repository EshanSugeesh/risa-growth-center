# CampusFest Growth Command Center & Embedded AI Copilot

**RISA Labs Growth APM Assignment — Challenge A: Attendee Growth (Bengaluru)**  
**Author:** Eshan Sugeesh | [GitHub](https://github.com/EshanSugeesh) • [LinkedIn](https://www.linkedin.com/in/eshan-sugeesh/)

* **Live Working Product:** [Launch CampusFest Growth Command Center]([YOUR_STREAMLIT_APP_URL])
* **Strategy Deck:** 3-Slide PDF submitted alongside this repository (`Eshan_Sugeesh_RISA_Growth_APM_Strategy.pdf`)

---

## 1. Executive Summary & Strategic Choice

### Why Challenge A (Attendee Growth) in Bengaluru?
1. **End-to-End Growth Funnel Fidelity:** Unlike the Sponsorship dataset (where campaign spend is absent and reported partnership INR values are explicitly not proof of bank cash receipt), the Attendee dataset captures the complete acquisition-to-attendance funnel—net posted spend, daily marketing activity, person-level interactions, full-state registration status history, and verified gate check-ins.
2. **Clear Diagnostic Leverage:** Historical audit shows **Paid Social (`C02`)** and **Creator Partners (`C03`)** consumed **55.5% of total spend (₹1,52,000)** while delivering only **25.1% of unique external visitors (515 at ₹295.15/visitor)** and **69.9% of all nurture opt-outs**. Conversely, peer and institutional channels (`C01, C04–C07`) drove **68.8% of visitors (1,410)** at **₹86.52/visitor**.
3. **Why Tier 1 City = Bengaluru:** ~2.5L target college students across 100+ Tier-1/2 campuses (IISc, RVCE, BMSCE, PES, MSRIT, Christ, IIIT-B, Jain) connected by Namma Metro and high tech/cultural club density—minimizing Day-1 commute drop-off and amplifying bulk club entry and squad referral loops.

---

## 2. Historical Data Audit & Integrity Rules (`Attendee Dataset.xlsx`)

The application ingests the **exact original `Attendee Dataset.xlsx`** (11 sheets, 27,000+ rows) into SQLite on initialization and strictly enforces all 7 data-integrity constraints documented in `Read me` and `Field guide`:

| # | Integrity Rule | Verified Finding in Source Data | How Our Engine Enforces It |
| :--- | :--- | :--- | :--- |
| 1 | **Deduplicate Import Retries** | `Daily Marketing` (483 → **481** `activity_id`), `Registration History` (5,911 → **5,907** `history_id`), `Check-ins` (3,390 → **3,370** `event_id`). | Deduplicated deterministically by stable primary ID on ETL load. |
| 2 | **External-Only Attendee Metrics** | `People` has 3,685 rows = **3,625 `external`** + 40 `internal` + 10 `staff` + 10 `test`. | All funnel KPIs join `people` and filter `person_type = 'external'`. |
| 3 | **Stable `person_id` Counting** | Three display names repeat across distinct people (`Harsh Kapoor`, `Karan Batra`, `Pranav Menon`). | All unique counts aggregate on `COUNT(DISTINCT person_id)`, never `person_name`. |
| 4 | **Valid Verified Attendance** | 3,370 deduped check-ins include 50 `denied`, 30 `pending/unverified`, and 40 non-external rows. Remaining **3,250** valid scans = **2,775 person-days** = **2,050 unique external visitors** (1,925 registered + 125 walk-ins; 725 attended both days = 35.4% Day-2 retention). | Filters `person_type='external'`, `result='admitted'`, `verification='verified'`, distinct `person_id`. |
| 5 | **Net Posted Spend & Credits** | Total net spend as of 20 Apr 2025 is **₹2,74,000** after 4 negative adjustment credits totaling **-₹6,500** (`C01` -₹1,000, `C02` -₹3,000, `C03` -₹2,000, `C05` -₹500). | Sums raw signed INR postings + live user `budget_delta_inr` overrides. |
| 6 | **Point-in-Time (Zero Leakage)** | Targets revised on **15 Mar 2025** (`1,800` visitors / `₹2.4L` → `2,200` visitors / `₹3.0L`). | Sidebar **Time-Travel Snapshot** filters every table (`<= YYYY-MM-DD 23:59:59 IST`) and takes the latest `registration_history` state as of that cutoff. |
| 7 | **Observational Attribution** | `reported_reach` / `impressions` are anonymous platform counts; email opens do not prove causality. | Explicitly separated in both UI labels and AI Copilot system guardrails. |

### Verified Historical Baseline (As of 20 Apr 2025, Deduped External-Only)

| Campaign | Net Spend (₹) | Identified | Regs | Confirmed | Unique Visitors | Show-Up % | Cost/Visitor (₹) | Opt-Outs | Signal |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| **C05: Student Referrals** | 19,000 | 410 | 350 | 320 | 275 | 85.9% | **69.09** | 14 | `SCALE` |
| **C06: Organic Search** | 14,000 | 290 | 250 | 225 | 195 | 86.7% | **71.79** | 11 | `SCALE` |
| **C04: College Partnerships** | 31,000 | 500 | 450 | 420 | 385 | **91.7%** | **80.52** | 16 | `SCALE` |
| **C07: Community Groups** | 16,000 | 250 | 200 | 185 | 165 | 89.2% | **96.97** | 10 | `SCALE` |
| **C01: Campus Ambassadors** | 42,000 | 600 | 520 | 480 | 390 | 81.3% | **107.69** | 18 | `CHANGE` |
| **C02: Paid Social** | **93,000** | 960 | 680 | 580 | 340 | **58.6%** | **273.53** | **117** | `STOP / CUT` |
| **C03: Creator Partners** | **59,000** | 490 | 350 | 290 | 175 | **60.3%** | **337.14** | **43** | `STOP / CUT` |
| *Walk-Ins (Unattributed)* | 0 | 125 | 0 | 0 | 125 | — | 0.00 | 0 | — |
| **TOTAL** | **₹2,74,000** | **3,625** | **2,800** | **2,500** | **2,050** | **77.0%** *(attr.)* | **₹133.66** | **229** | **93.2% of 2,200 Goal** |

---

## 3. Growth Model: Observed Data vs. Explicit Assumptions

| Metric | Historical `[Observed Data]` | Bengaluru Base `[Assumed]` | Bengaluru Stretch `[Assumed]` | Basis / Constraint |
| :--- | ---: | ---: | ---: | :--- |
| **Marketing Budget** | ₹2,74,000 *(of ₹3.0L)* | **₹3,00,000** | **₹3,00,000** | Fixed at revised CampusFest budget. |
| **External Registrations** | 2,800 | **4,900** | **6,350** | Reallocating 64% of Paid/Creator spend into Clubs + Squad Loop. |
| **Confirmed → Show-Up %** | 77.0% *(attributed)* | **83.2%** | **86.7%** | Driven by ₹99 refundable commitment pass + 72h/24h WA QR reminders. |
| **Unique External Visitors** | 2,050 | **3,810** *(+85.9%)* | **5,274** *(+157.3%)* | Includes 180 Base / 250 Stretch walk-ins. |
| **Blended CAC / Visitor** | ₹133.66 | **₹78.74** | **₹56.88** | Peer/club channels historically operate at ₹69–₹81/visitor. |
| **Peak Day-1 Attendance** | 1,430 *(69.8% of total)* | **~2,667** | **~3,691** | Safely within **4,500/day venue capacity** (18% safety buffer). |

### Prioritization Framework (RICE-Adapted)
`RICE Score = (Base Incremental Attendees × Confidence %) ÷ Effort (Person-Weeks)`

1. **Show-Up Activation Engine (₹99 Refundable Pass + WA QR):** `+420` lift | `₹20K` | `2.0 PW` | `85% conf` → **178.5 (DOUBLE DOWN)**
2. **Inter-College Club Alliances & Bulk Entry:** `+560` lift | `₹65K` | `3.5 PW` | `90% conf` → **144.0 (DOUBLE DOWN)**
3. **Viral 3+1 Squad Referral Loop:** `+490` lift | `₹60K` | `3.0 PW` | `85% conf` → **138.8 (DOUBLE DOWN)**
4. **Outcome-Linked Campus Ambassadors (Pay-Per-Check-in):** `+290` lift | `₹65K` | `4.5 PW` | `75% conf` → **48.3 (SCALE SELECTIVELY)**
5. **Broad Paid Social & Macro-Creator Blitz:** `+140` lift | `₹90K` | `3.5 PW` | `45% conf` → **18.0 (REJECT / CUT 64%)**

*(Funded Bets #1–#4 add `+1,760` over the 2,050 baseline = **3,810 Base**. Remaining ₹90K funds baseline Community/SEO ₹35K + strictly bounded warm retargeting ₹55K.)*

---

## 4. System Architecture & Embedded AI Copilot

```mermaid
flowchart LR
    XLSX[Attendee Dataset.xlsx\n11 Raw Sheets] --> ETL[data_engine.py\nDeduplication & Time-Travel]
    ETL --> DB[(SQLite DB\nRead + Persistent Edits)]
    DB --> UI[app.py — Streamlit UI\nFunnel, Diagnostics, Simulator, Tasks]
    UI -->|Live Spend / Target / Task Edits| DB
    UI <--> Copilot[ai_copilot.py\nGemini 2.5 Flash Function Calling]
    Copilot -->|Deterministic Tools\nSnapshot / Safe SQL / What-If| DB
    Copilot -->|Staged Proposal| Confirm{Human Confirmation\nCard in UI}
    Confirm -->|Approved| DB