import os
import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime

DB_PATH = "data/growth_center.db"
EXCEL_PATH = "data/Attendee Dataset.xlsx"

def init_database(force_reset: bool = False):
    """Loads original Attendee Dataset.xlsx into SQLite with strict deduplication
    and creates mutable operational tables (campaign_edits, target_edits, tasks)."""
    os.makedirs("data", exist_ok=True)
    if force_reset and os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='campaigns'")
    if cur.fetchone() is not None and not force_reset:
        conn.close()
        return

    # 1. Load raw Excel sheets & deduplicate retry IDs per Read Me rules
    sheets = {
        "event": ("Event", None),
        "targets": ("Targets", None),
        "campaigns": ("Campaigns", "campaign_id"),
        "daily_marketing": ("Daily Marketing", "activity_id"),
        "people": ("People", "person_id"),
        "engagement": ("Interest and Engagement", "interaction_id"),
        "registrations": ("Registrations", "registration_id"),
        "registration_history": ("Registration History", "history_id"),
        "checkins": ("Check-ins", "event_id"),
    }

    for tbl, (sheet_name, dedup_col) in sheets.items():
        df = pd.read_excel(EXCEL_PATH, sheet_name=sheet_name)
        if dedup_col and dedup_col in df.columns:
            df = df.drop_duplicates(subset=[dedup_col], keep="first")
        for col in df.columns:
            if pd.api.types.is_datetime64_any_dtype(df[col]):
                df[col] = df[col].dt.strftime("%Y-%m-%d %H:%M:%S")
        df.to_sql(tbl, conn, if_exists="replace", index=False)

    # 2. Mutable Campaign Adjustments Table (persistent edits by user/evaluator)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS campaign_overrides (
            campaign_id TEXT PRIMARY KEY,
            campaign_name TEXT,
            owner_name TEXT,
            status TEXT DEFAULT 'Active',
            budget_delta_inr INTEGER DEFAULT 0,
            planned_budget_inr INTEGER DEFAULT 0,
            strategy_bet TEXT DEFAULT 'Baseline',
            notes TEXT DEFAULT '',
            updated_at TEXT
        )
    """)

    # Seed initial planned budgets & statuses aligned to historical + recommended actions
    default_meta = [
        ("C01", "Campus Ambassadors", "Meera Iyer", "Scale Selectively", 0, 65000, "Bet #4: Outcome-Linked CAs", "Shift stipend to verified check-in milestones"),
        ("C02", "Paid Social", "Arjun Verma", "Pause / Cut", 0, 35000, "Bet #5: Cut Broad Paid (Retargeting Only)", "58.6% show-up & 117 opt-outs — cut cold spend"),
        ("C03", "Creator Partners", "Nisha Rao", "Change / Restrict", 0, 20000, "Bet #5: Micro-Creator Drops Only", "₹337/visitor CAC — pivot to performance-linked micro-creators"),
        ("C04", "College Partnerships", "Meera Iyer", "Double Down", 0, 65000, "Bet #2: Club Alliances & Bulk Entry", "Highest show-up rate (91.7%) at ₹80.52/visitor"),
        ("C05", "Student Referrals", "Dev Malhotra", "Double Down", 0, 60000, "Bet #3: Viral 3+1 Squad Loop", "Lowest CAC (₹69.09/visitor) — expand squad rewards"),
        ("C06", "Organic Search", "Arjun Verma", "Maintain", 0, 17500, "Baseline: SEO & Unstop/Luma", "High intent (86.7% show-up, ₹71.79 CAC)"),
        ("C07", "Community Groups", "Nisha Rao", "Maintain", 0, 17500, "Baseline: Tech/Cult Communities", "89.2% show-up with low opt-out rate (10)"),
    ]
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for row in default_meta:
        cur.execute("""
            INSERT OR REPLACE INTO campaign_overrides
            (campaign_id, campaign_name, owner_name, status, budget_delta_inr, planned_budget_inr, strategy_bet, notes, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (*row, now))

    # 3. Mutable Tasks Table (persists execution items + AI Copilot confirmed actions)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            task_id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            campaign_id TEXT,
            owner_name TEXT NOT NULL,
            priority TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'To Do',
            due_date TEXT NOT NULL,
            expected_impact TEXT,
            created_by TEXT DEFAULT 'Manual',
            created_at TEXT
        )
    """)

    seed_tasks = [
        ("Cut C02 Paid Social cold ad sets by 60% & shift ₹40K to C04/C05", "C02", "Arjun Verma", "High", "In Progress", "2025-03-22", "Saves ₹40K burn; +350 projected visitors", "Manual", now),
        ("Launch 50/50 A/B test: ₹99 refundable commitment pass + WhatsApp QR", "C01", "Meera Iyer", "High", "To Do", "2025-03-25", "+6pp confirmed-to-show-up lift", "Manual", now),
        ("Sign 15 additional Bengaluru tech/cultural club MoUs with bulk passes", "C04", "Meera Iyer", "High", "In Progress", "2025-03-28", "+380 high-intent visitors at ~₹80 CAC", "Manual", now),
        ("Audit C02/C03 email frequency to bring opt-out rate below 4%", "C03", "Nisha Rao", "Medium", "To Do", "2025-03-24", "Protect nurture reach; lower unsubscribe burn", "Manual", now),
        ("Deploy 3+1 Squad Pass referral unlock on confirmation page", "C05", "Dev Malhotra", "High", "Done", "2025-03-18", "Target K-factor >= 0.30", "Manual", now),
    ]
    cur.executemany("""
        INSERT INTO tasks (title, campaign_id, owner_name, priority, status, due_date, expected_impact, created_by, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, seed_tasks)

    # 4. Target Override Table (lets evaluators modify overall visitor/budget goals)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS target_override (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            enabled INTEGER DEFAULT 0,
            visitors_goal INTEGER DEFAULT 2200,
            registrations_goal INTEGER DEFAULT 3200,
            identified_goal INTEGER DEFAULT 3600,
            budget_inr INTEGER DEFAULT 300000
        )
    """)
    cur.execute("INSERT OR IGNORE INTO target_override (id, enabled) VALUES (1, 0)")

    conn.commit()
    conn.close()


def get_conn():
    return sqlite3.connect(DB_PATH)


def compute_snapshot(as_of_date: str = "2025-04-20"):
    """Computes full deduplicated, time-travel safe external funnel metrics as of end-of-day IST."""
    cutoff_dt = f"{as_of_date} 23:59:59"
    conn = get_conn()

    # Load active target as of date (unless overridden by user)
    ovr = pd.read_sql("SELECT * FROM target_override WHERE id = 1", conn).iloc[0]
    targets_df = pd.read_sql(
        "SELECT * FROM targets WHERE effective_at <= ? ORDER BY effective_at DESC LIMIT 1",
        conn, params=(cutoff_dt,)
    )
    if len(targets_df) == 0:
        targets_df = pd.read_sql("SELECT * FROM targets ORDER BY effective_at ASC LIMIT 1", conn)
    t_row = targets_df.iloc[0]

    goals = {
        "target_version": "Custom User Override" if ovr["enabled"] else t_row["target_version"],
        "identified_goal": int(ovr["identified_goal"] if ovr["enabled"] else t_row["identified_external_people_goal"]),
        "registrations_goal": int(ovr["registrations_goal"] if ovr["enabled"] else t_row["registration_goal"]),
        "visitors_goal": int(ovr["visitors_goal"] if ovr["enabled"] else t_row["unique_external_visitors_goal"]),
        "budget_inr": int(ovr["budget_inr"] if ovr["enabled"] else t_row["marketing_budget_inr"]),
    }

    # Campaigns + mutable overrides
    camps = pd.read_sql("""
        SELECT c.campaign_id, c.campaign_name, c.channel, c.target_audience,
               COALESCE(o.owner_name, c.owner_name) AS owner_name,
               COALESCE(o.status, 'Active') AS status,
               COALESCE(o.budget_delta_inr, 0) AS budget_delta_inr,
               COALESCE(o.planned_budget_inr, 0) AS planned_budget_inr,
               COALESCE(o.strategy_bet, 'Baseline') AS strategy_bet,
               COALESCE(o.notes, '') AS notes
        FROM campaigns c
        LEFT JOIN campaign_overrides o ON c.campaign_id = o.campaign_id
    """, conn)

    # Daily marketing up to as_of_date
    daily = pd.read_sql(
        "SELECT * FROM daily_marketing WHERE activity_date <= ?", conn, params=(cutoff_dt,)
    )

    # External people up to as_of_date
    people = pd.read_sql(
        "SELECT * FROM people WHERE person_type = 'external' AND first_seen_at <= ?",
        conn, params=(cutoff_dt,)
    )

    # Registrations (external only) + latest registration_history status <= cutoff
    regs = pd.read_sql("""
        WITH latest_rh AS (
            SELECT registration_id, status,
                   ROW_NUMBER() OVER (PARTITION BY registration_id ORDER BY effective_at DESC, history_id DESC) AS rn
            FROM registration_history
            WHERE effective_at <= ?
        )
        SELECT r.registration_id, r.person_id, r.campaign_id, r.registered_at,
               COALESCE(l.status, 'unknown') AS status
        FROM registrations r
        INNER JOIN people p ON r.person_id = p.person_id
        LEFT JOIN latest_rh l ON r.registration_id = l.registration_id AND l.rn = 1
        WHERE p.person_type = 'external' AND r.registered_at <= ?
    """, conn, params=(cutoff_dt, cutoff_dt))

    # Valid external check-ins <= cutoff
    checkins = pd.read_sql("""
        SELECT ch.event_id, ch.person_id, ch.registration_id, ch.campaign_id, ch.occurred_at,
               substr(ch.occurred_at, 1, 10) AS visit_day
        FROM checkins ch
        INNER JOIN people p ON ch.person_id = p.person_id
        WHERE p.person_type = 'external'
          AND ch.result = 'admitted'
          AND ch.verification = 'verified'
          AND ch.occurred_at <= ?
    """, conn, params=(cutoff_dt,))

    # Engagement opt-outs <= cutoff (external only)
    optouts = pd.read_sql("""
        SELECT e.campaign_id, COUNT(DISTINCT e.person_id) AS opt_outs
        FROM engagement e
        INNER JOIN people p ON e.person_id = p.person_id
        WHERE p.person_type = 'external' AND e.event_type = 'opted_out' AND e.occurred_at <= ?
        GROUP BY e.campaign_id
    """, conn, params=(cutoff_dt,))

    conn.close()

    # Aggregate campaign-level table
    d_agg = daily.groupby("campaign_id").agg(
        impressions=("impressions", "sum"),
        clicks=("clicks", "sum"),
        reported_reach=("reported_reach", "sum"),
        sessions=("landing_page_sessions", "sum"),
        reg_starts=("registration_starts", "sum"),
        raw_spend_inr=("marketing_spend_inr", "sum"),
    ).reset_index()

    p_agg = people.groupby("first_campaign_id")["person_id"].nunique().reset_index().rename(
        columns={"first_campaign_id": "campaign_id", "person_id": "identified_people"}
    )
    r_tot = regs.groupby("campaign_id")["person_id"].nunique().reset_index().rename(
        columns={"person_id": "registrations"}
    )
    r_conf = regs[regs["status"] == "confirmed"].groupby("campaign_id")["person_id"].nunique().reset_index().rename(
        columns={"person_id": "confirmed"}
    )
    r_canc = regs[regs["status"] == "cancelled"].groupby("campaign_id")["person_id"].nunique().reset_index().rename(
        columns={"person_id": "cancelled"}
    )
    v_agg = checkins.groupby("campaign_id")["person_id"].nunique().reset_index().rename(
        columns={"person_id": "unique_visitors"}
    )

    df = camps.merge(d_agg, on="campaign_id", how="left") \
              .merge(p_agg, on="campaign_id", how="left") \
              .merge(r_tot, on="campaign_id", how="left") \
              .merge(r_conf, on="campaign_id", how="left") \
              .merge(r_canc, on="campaign_id", how="left") \
              .merge(v_agg, on="campaign_id", how="left") \
              .merge(optouts, on="campaign_id", how="left")

    num_cols = ["impressions", "clicks", "reported_reach", "sessions", "reg_starts",
                "raw_spend_inr", "identified_people", "registrations", "confirmed",
                "cancelled", "unique_visitors", "opt_outs"]
    df[num_cols] = df[num_cols].fillna(0).astype(int)

    # Apply live user spend delta adjustments (reflects instantly in all KPIs & chatbot!)
    df["net_spend_inr"] = df["raw_spend_inr"] + df["budget_delta_inr"]
    df["conf_rate_pct"] = np.where(df["registrations"] > 0, (df["confirmed"] / df["registrations"] * 100).round(1), 0.0)
    df["show_up_rate_pct"] = np.where(df["confirmed"] > 0, (df["unique_visitors"] / df["confirmed"] * 100).round(1), 0.0)
    df["cost_per_conf_reg"] = np.where(df["confirmed"] > 0, (df["net_spend_inr"] / df["confirmed"]).round(2), 0.0)
    df["cost_per_visitor"] = np.where(df["unique_visitors"] > 0, (df["net_spend_inr"] / df["unique_visitors"]).round(2), 0.0)
    df["opt_out_rate_pct"] = np.where(df["identified_people"] > 0, (df["opt_outs"] / df["identified_people"] * 100).round(1), 0.0)

    # Automated Scale / Change / Stop Diagnostics (Slide 3 rules)
    def classify(row):
        if row["unique_visitors"] == 0:
            if row["cost_per_conf_reg"] > 140 or row["opt_out_rate_pct"] > 7.0:
                return "STOP / CUT"
            elif row["cost_per_conf_reg"] < 90:
                return "SCALE"
            return "MONITOR"
        if row["cost_per_visitor"] <= 100 and row["show_up_rate_pct"] >= 80:
            return "SCALE"
        elif row["cost_per_visitor"] > 200 or row["show_up_rate_pct"] < 65 or row["opt_out_rate_pct"] > 7.0:
            return "STOP / CUT"
        return "CHANGE / OPTIMIZE"

    df["signal"] = df.apply(classify, axis=1)

    # Overall totals (including unattributed walk-ins)
    total_identified = int(people["person_id"].nunique())
    total_regs = int(regs["person_id"].nunique())
    total_confirmed = int(regs[regs["status"] == "confirmed"]["person_id"].nunique())
    total_cancelled = int(regs[regs["status"] == "cancelled"]["person_id"].nunique())
    total_visitors = int(checkins["person_id"].nunique())
    walkin_visitors = int(checkins[checkins["campaign_id"].isna()]["person_id"].nunique())
    total_spend = int(df["net_spend_inr"].sum())
    blended_cac = round(total_spend / total_visitors, 2) if total_visitors > 0 else 0.0
    day_counts = checkins.groupby("person_id")["visit_day"].nunique()
    repeat_2day = int((day_counts >= 2).sum())

    summary = {
        "as_of_date": as_of_date,
        "goals": goals,
        "total_identified": total_identified,
        "total_regs": total_regs,
        "total_confirmed": total_confirmed,
        "total_cancelled": total_cancelled,
        "total_visitors": total_visitors,
        "walkin_visitors": walkin_visitors,
        "repeat_2day_visitors": repeat_2day,
        "total_spend_inr": total_spend,
        "budget_remaining_inr": goals["budget_inr"] - total_spend,
        "blended_cac_inr": blended_cac,
        "attr_show_up_pct": round((total_visitors - walkin_visitors) / total_confirmed * 100, 1) if total_confirmed > 0 else 0.0,
        "goal_attainment_pct": round(total_visitors / goals["visitors_goal"] * 100, 1) if goals["visitors_goal"] > 0 else 0.0,
    }
    return summary, df, daily


def run_readonly_sql(query: str):
    """Safe read-only SQL executor used by the AI Copilot for unfamiliar ad-hoc questions."""
    forbidden = ["DROP", "DELETE", "UPDATE", "INSERT", "ALTER", "REPLACE", "ATTACH", "PRAGMA"]
    q_upper = query.strip().upper()
    if not (q_upper.startswith("SELECT") or q_upper.startswith("WITH")):
        return {"error": "Only SELECT / WITH read-only queries are allowed."}
    if any(word in q_upper.split() for word in forbidden):
        return {"error": "Write operations are blocked in analytics query tool."}
    conn = get_conn()
    try:
        res = pd.read_sql(query, conn)
        conn.close()
        return {"rows": len(res), "columns": list(res.columns), "data": res.head(50).to_dict(orient="records")}
    except Exception as e:
        conn.close()
        return {"error": str(e)}


def simulate_reallocation(from_cid: str, to_cid: str, shift_amount_inr: int, as_of_date: str = "2025-04-20"):
    """Deterministic what-if simulator using observed campaign CACs (flags linear assumption explicitly)."""
    _, df, _ = compute_snapshot(as_of_date)
    src = df[df["campaign_id"] == from_cid]
    dst = df[df["campaign_id"] == to_cid]
    if src.empty or dst.empty:
        return {"error": f"Invalid campaign_id. Valid IDs: {list(df['campaign_id'])}"}
    src_r, dst_r = src.iloc[0], dst.iloc[0]
    if src_r["cost_per_visitor"] <= 0 or dst_r["cost_per_visitor"] <= 0:
        return {"error": "Cannot simulate visitor shift when as_of_date has 0 check-ins. Use cost_per_conf_reg or select 2025-04-20."}
    lost_vis = shift_amount_inr / src_r["cost_per_visitor"]
    gained_vis = shift_amount_inr / dst_r["cost_per_visitor"]
    net_gain = gained_vis - lost_vis
    return {
        "from_campaign": f"{from_cid} ({src_r['campaign_name']})",
        "to_campaign": f"{to_cid} ({dst_r['campaign_name']})",
        "shift_amount_inr": shift_amount_inr,
        "from_cac": float(src_r["cost_per_visitor"]),
        "to_cac": float(dst_r["cost_per_visitor"]),
        "estimated_visitors_lost": round(lost_vis, 1),
        "estimated_visitors_gained": round(gained_vis, 1),
        "net_incremental_visitors": round(net_gain, 1),
        "caveat": "Linear marginal CAC assumption (does not account for channel saturation beyond ~2x historical volume)."
    }