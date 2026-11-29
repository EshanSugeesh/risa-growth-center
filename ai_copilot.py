import json
import pandas as pd
from google import genai
from google.genai import types
from data_engine import compute_snapshot, run_readonly_sql, simulate_reallocation, get_conn

SCHEMA_GUIDE = """
AVAILABLE TABLES (DEDUPLICATED ON LOAD):
1. event(event_name, history_start, history_end, event_starts_at, event_ends_at, timezone, currency)
2. targets(effective_at, identified_external_people_goal, registration_goal, unique_external_visitors_goal, marketing_budget_inr, target_version)
3. campaigns(campaign_id, campaign_name, channel, target_audience, objective, owner_name, created_at, planned_start_at, planned_end_at, owner_id)
4. campaign_overrides(campaign_id, campaign_name, owner_name, status, budget_delta_inr, planned_budget_inr, strategy_bet, notes, updated_at)
5. daily_marketing(activity_id, campaign_id, campaign_name, owner_name, activity_date, impressions, clicks, reported_reach, landing_page_sessions, registration_starts, marketing_spend_inr, platform)
6. people(person_id, person_name, person_type, first_seen_at, first_touch_source, first_campaign_id, first_campaign_name, owner_name)
   -- person_type IN ('external','internal','staff','test'). Display names can repeat; always COUNT(DISTINCT person_id).
7. engagement(interaction_id, person_id, person_name, campaign_id, campaign_name, occurred_at, event_type, detail)
8. registrations(registration_id, person_id, person_name, campaign_id, campaign_name, registered_at, owner_name)
9. registration_history(history_id, registration_id, person_id, campaign_id, effective_at, status)
   -- Full-state history; always take latest effective_at <= as_of_date.
10. checkins(event_id, person_id, registration_id, campaign_id, occurred_at, result, verification, source)
   -- Valid external attendance requires person_type='external', result='admitted', verification='verified', COUNT(DISTINCT person_id).
11. tasks(task_id, title, campaign_id, owner_name, priority, status, due_date, expected_impact, created_by)

DATA NOT PRESENT IN THE CAMPAIGN RECORDS (ACKNOWLEDGE HONESTLY IF ASKED):
- Attendee demographics (age, gender, city, specific college name, academic year)
- Ticket pricing, ticket revenue, sponsor revenue, or rupee ROI
- Causal proof that email opens or impressions caused attendance (data is observational only)
- Individual ad creatives or non-linear channel saturation curves
"""

SYSTEM_INSTRUCTION = f"""
You are the Growth Analyst & Copilot embedded inside the CampusFest Growth Command Center.
You are speaking directly to the festival growth team (PMs and campaign owners). Follow these rules strictly:

1. GROUNDED LIVE METRICS ONLY: Never guess numbers from memory. Always call `get_live_funnel_snapshot`, `query_database_sql`, `get_current_tasks`, or `simulate_budget_shift` before citing any metric, because the team may have just updated budgets, targets, tasks, or the snapshot date.
2. STRICT DATA INTEGRITY: Exclude internal, staff, and test records from external attendee metrics; deduplicate by unique person ID (never by display name); respect the active snapshot date (no future leakage); distinguish anonymous reach/impressions from identified people.
3. BUSINESS-FIRST COMMUNICATION: Write like a sharp, helpful Growth Analyst teammate — clear, direct, and concise.
   - NEVER use robotic prompt headers like "[Honest Uncertainty & Data Limitations]" or "[Observed Data]".
   - NEVER expose internal technical jargon like "SQLite", "database schema", "person_type = 'external'", or SQL syntax in your reply. Use natural business terms like "external attendees", "current campaign records", and "confirmed registrations".
   - When presenting projections or recommendations, clearly distinguish **What the data shows** from **Assumptions / Estimates** using plain, natural phrasing.
4. HONEST UNCERTAINTY: If asked for information missing from the campaign records (e.g., attendee age, college names, ticket revenue, or causal proof that email opens drove check-ins), state clearly and naturally that the current records cannot answer it, explain what is missing, and recommend the specific tracking or A/B test needed.
5. ACTION EXECUTION WITH CONFIRMATION: When the user asks to create or stage a task (or accepts a recommendation to add one), call `propose_task_action`. Never claim it is already saved — let them know a confirmation card is ready below for their approval.
6. FORMAT: Keep answers scannable for a narrow side-panel (short bullets, bold key numbers, exact campaign names/IDs like Paid Social (C02)).

{SCHEMA_GUIDE}
"""


def build_copilot_response(user_message: str, chat_history: list, as_of_date: str, api_key: str):
    """Runs Gemini with real-time deterministic tool calling and returns (reply_text, proposed_task_or_None, tool_trace)."""
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=20000),  # 20s timeout
    )
    proposed_tasks = []
    tool_trace = []

    def get_live_funnel_snapshot(date_str: str = "") -> str:
        """Get live deduplicated funnel KPIs, goals, and campaign breakdown as of YYYY-MM-DD (defaults to current dashboard date)."""
        d = date_str if date_str else as_of_date
        summary, df, _ = compute_snapshot(d)
        tool_trace.append(f"Snapshot fetched (as_of={d})")
        return json.dumps({
            "summary": summary,
            "campaigns": df[[
                "campaign_id", "campaign_name", "owner_name", "status", "net_spend_inr",
                "identified_people", "registrations", "confirmed", "cancelled",
                "unique_visitors", "show_up_rate_pct", "cost_per_visitor",
                "cost_per_conf_reg", "opt_outs", "opt_out_rate_pct", "signal"
            ]].to_dict(orient="records")
        })

    def query_database_sql(sql_query: str) -> str:
        """Run a read-only SQLite SELECT query for ad-hoc questions, cohort slices, status transitions, or duplicate-name checks."""
        tool_trace.append(f"SQL Query: {sql_query}")
        return json.dumps(run_readonly_sql(sql_query))

    def get_current_tasks() -> str:
        """Fetch all current execution tasks, owners, statuses, and deadlines from the task manager."""
        conn = get_conn()
        tdf = pd.read_sql("SELECT * FROM tasks ORDER BY task_id DESC", conn)
        conn.close()
        tool_trace.append("Fetched current execution task board")
        return json.dumps(tdf.to_dict(orient="records"))

    def simulate_budget_shift(from_campaign_id: str, to_campaign_id: str, amount_inr: int) -> str:
        """Simulate shifting budget (INR) from one campaign (e.g. C02) to another (e.g. C04) using live CACs."""
        tool_trace.append(f"Budget Simulation: {from_campaign_id} -> {to_campaign_id} (₹{int(amount_inr):,})")
        return json.dumps(simulate_reallocation(from_campaign_id, to_campaign_id, int(amount_inr), as_of_date))

    def propose_task_action(title: str, campaign_id: str, owner_name: str, priority: str, due_date: str, expected_impact: str) -> str:
        """Stage a trackable task for explicit user confirmation before writing to the Task Board."""
        task_obj = {
            "title": title,
            "campaign_id": campaign_id,
            "owner_name": owner_name,
            "priority": priority,
            "due_date": due_date,
            "expected_impact": expected_impact,
        }
        proposed_tasks.append(task_obj)
        tool_trace.append(f"Staged task proposal: {title}")
        return json.dumps({"status": "staged_for_user_confirmation", "task": task_obj})

    history_text = ""
    for msg in chat_history[-6:]:
        role = "User" if msg["role"] == "user" else "Assistant"
        history_text += f"{role}: {msg['content']}\n"

    full_prompt = (
        f"[Active Dashboard Date: {as_of_date} IST]\n"
        f"{history_text}"
        f"User: {user_message}"
    )

    fallback_models = [
        "gemini-3.5-flash-lite",
        "gemini-3.6-flash",
        "gemini-3.8-flash",
        "gemini-3.1-flash-lite",
    ]
    response = None
    last_err = None

    for model_name in fallback_models:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=full_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    tools=[
                        get_live_funnel_snapshot,
                        query_database_sql,
                        get_current_tasks,
                        simulate_budget_shift,
                        propose_task_action,
                    ],
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(
                        maximum_remote_calls=4
                    ),
                    temperature=0.1,
                ),
            )
            tool_trace.insert(0, f"Model: {model_name}")
            break
        except Exception as e:
            last_err = e
            continue

    if response is None:
        raise RuntimeError(f"AI service is temporarily busy. Please retry in a moment. ({last_err})")

    return response.text, (proposed_tasks[-1] if proposed_tasks else None), tool_trace