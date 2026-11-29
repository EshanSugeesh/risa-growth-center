import os
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from datetime import datetime
from data_engine import init_database, compute_snapshot, simulate_reallocation, get_conn
from ai_copilot import build_copilot_response

st.set_page_config(
    page_title="CampusFest Growth Command Center",
    page_icon="🚀",
    layout="wide",
    initial_sidebar_state="expanded",
)
init_database(force_reset=False)

# --- Clean Executive SaaS Styling ---
st.markdown("""
<style>
.block-container {padding-top: 2.8rem; padding-bottom: 1.5rem;}
div[data-testid="stMetric"] {
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.08);
    padding: 12px 14px;
    border-radius: 10px;
}
.copilot-header {
    font-size: 1.15rem;
    font-weight: 700;
    margin-bottom: 0.15rem;
}
</style>
""", unsafe_allow_html=True)

# --- Session Defaults ---
if "show_copilot" not in st.session_state:
    st.session_state.show_copilot = True
if "messages" not in st.session_state:
    st.session_state.messages = []

# --- Left Sidebar: Workspace Controls (Clean, Business-Facing) ---
with st.sidebar:
    st.title("🚀 Growth Center")
    st.caption("CampusFest Bengaluru | Attendee Growth Command Center")

    as_of = st.date_input(
        "📅 Snapshot Date (IST EOD)",
        value=datetime(2025, 4, 20),
        min_value=datetime(2025, 1, 15),
        max_value=datetime(2025, 4, 20),
        help="Inspect historical campaign performance as of any date without future leakage."
    )
    as_of_str = as_of.strftime("%Y-%m-%d")

    st.divider()
    st.session_state.show_copilot = st.toggle(
        "✨ Show AI Copilot Panel",
        value=st.session_state.show_copilot,
        help="Keep the Growth Analyst docked on the right across all tabs."
    )

    # Crash-proof API key resolution (Secrets -> Env -> Sidebar fallback)
    try:
        api_key = st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        api_key = ""
    if not api_key:
        api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        st.divider()
        api_key = st.text_input("🔑 Gemini API Key", type="password", help="Free key from Google AI Studio")

    st.divider()
    st.markdown("**Workspace Controls**")
    if st.button("🔄 Reset Campaign Data to Baseline", use_container_width=True):
        init_database(force_reset=True)
        st.session_state.messages = []
        st.session_state.pop("pending_task", None)
        st.success("Restored original CampusFest baseline data.")
        st.rerun()

# --- Compute Live Snapshot ---
summary, camp_df, daily_df = compute_snapshot(as_of_str)
goals = summary["goals"]

# --- Main Split-Screen Layout: Left = Command Workspace | Right = Persistent AI Copilot ---
if st.session_state.show_copilot:
    main_col, copilot_col = st.columns([2.15, 1.0], gap="large")
else:
    main_col = st.container()
    copilot_col = None

# ==============================================================================
# LEFT WORKSPACE: KPIs + 3 FOCUSED OPERATIONAL TABS
# ==============================================================================
with main_col:
    st.title("CampusFest Growth Command Center")
    st.caption(
        f"As of **{as_of_str} (IST)**  •  Active Plan: **{goals['target_version']}**  •  External Attendee Pipeline"
    )

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Unique Visitors", f"{summary['total_visitors']:,}", f"Goal: {goals['visitors_goal']:,} ({summary['goal_attainment_pct']}%)")
    k2.metric("Confirmed Regs", f"{summary['total_confirmed']:,}", f"Regs: {summary['total_regs']:,} / {goals['registrations_goal']:,}")
    k3.metric("Show-Up Rate", f"{summary['attr_show_up_pct']}%", f"+{summary['walkin_visitors']} walk-ins")    
    k4.metric("Net Spend", f"₹{summary['total_spend_inr']:,}", f"Rem: ₹{summary['budget_remaining_inr']:,}")
    k5.metric("Cost / Visitor", f"₹{summary['blended_cac_inr']:.2f}", "Target: ≤ ₹80")

    tabs = st.tabs([
        "📊 1. Funnel & Diagnostics",
        "🎯 2. Decision Support & What-If",
        "🛠️ 3. Campaigns, Targets & Tasks",
    ])

    # -------------------- TAB 1: MEASURE & DIAGNOSE --------------------
    with tabs[0]:
        c1, c2 = st.columns([1.0, 1.35])
        with c1:
            st.subheader("Attendee Funnel")
            funnel_stages = ["Identified External", "Registered", "Confirmed", "Verified Visitors"]
            funnel_vals = [
                summary["total_identified"],
                summary["total_regs"],
                summary["total_confirmed"],
                summary["total_visitors"],
            ]
            fig_f = go.Figure(go.Funnel(y=funnel_stages, x=funnel_vals, textinfo="value+percent initial"))
            fig_f.update_layout(height=340, margin=dict(l=10, r=10, t=15, b=10))
            st.plotly_chart(fig_f, use_container_width=True)

        with c2:
            st.subheader("Channel Efficiency & Bottlenecks")
            plot_df = camp_df.copy()
            signal_colors = {
                "SCALE": "#10b981",
                "MONITOR": "#f59e0b",
                "CHANGE / OPTIMIZE": "#f59e0b",
                "STOP / CUT": "#ef4444",
            }
            if plot_df["unique_visitors"].sum() > 0:
                fig_s = px.scatter(
                    plot_df,
                    x="cost_per_visitor",
                    y="show_up_rate_pct",
                    size="net_spend_inr",
                    color="signal",
                    hover_name="campaign_name",
                    text="campaign_id",
                    color_discrete_map=signal_colors,
                    labels={
                        "cost_per_visitor": "Cost per Unique Visitor (₹)",
                        "show_up_rate_pct": "Show-Up Rate (%)",
                    },
                )
                fig_s.update_traces(textposition="top center")
                fig_s.update_layout(height=340, margin=dict(l=10, r=10, t=15, b=10))
                st.plotly_chart(fig_s, use_container_width=True)
            else:
                st.info(f"Pre-event snapshot ({as_of_str}): showing Cost per Confirmed Registration until festival check-ins begin (12–13 Apr 2025).")
                fig_b = px.bar(
                    plot_df,
                    x="campaign_name",
                    y="cost_per_conf_reg",
                    color="signal",
                    text_auto=".0f",
                    color_discrete_map=signal_colors,
                    labels={"campaign_name": "Campaign", "cost_per_conf_reg": "Cost / Confirmed Reg (₹)"},
                )
                fig_b.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=10))
                st.plotly_chart(fig_b, use_container_width=True)

        st.subheader("Campaign Performance & Recommended Actions")
        disp_cols = [
            "campaign_id", "campaign_name", "owner_name", "status", "net_spend_inr",
            "identified_people", "registrations", "confirmed", "unique_visitors",
            "show_up_rate_pct", "cost_per_visitor", "opt_outs", "opt_out_rate_pct", "signal",
        ]
        st.dataframe(
            camp_df[disp_cols],
            use_container_width=True,
            hide_index=True,
            column_config={
                "campaign_id": "ID",
                "campaign_name": "Campaign",
                "owner_name": "Owner",
                "status": "Status",
                "net_spend_inr": st.column_config.NumberColumn("Net Spend", format="₹%d"),
                "identified_people": "Identified",
                "registrations": "Regs",
                "confirmed": "Confirmed",
                "unique_visitors": "Visitors",
                "show_up_rate_pct": st.column_config.NumberColumn("Show-Up %", format="%.1f%%"),
                "cost_per_visitor": st.column_config.NumberColumn("CAC", format="₹%.2f"),
                "opt_outs": "Opt-Outs",
                "opt_out_rate_pct": st.column_config.NumberColumn("Opt-Out %", format="%.1f%%"),
                "signal": "Action Signal",
            },
        )

        st.subheader("Daily Spend & Registration Velocity")
        if not daily_df.empty:
            d_ts = daily_df.groupby(daily_df["activity_date"].str.slice(0, 10)).agg(
                spend=("marketing_spend_inr", "sum"),
                reg_starts=("registration_starts", "sum"),
            ).reset_index().rename(columns={"activity_date": "date"})
            fig_ts = px.line(d_ts, x="date", y=["spend", "reg_starts"], labels={"value": "Daily Total", "date": "Date"})
            fig_ts.update_layout(height=250, margin=dict(l=10, r=10, t=15, b=10))
            st.plotly_chart(fig_ts, use_container_width=True)

    # -------------------- TAB 2: DECISION SUPPORT & WHAT-IF --------------------
    with tabs[1]:
        st.subheader("Budget Reallocation Simulator")
        st.caption("Model shifting budget from high-CAC channels into higher-performing peer & campus engines.")
        sc1, sc2, sc3 = st.columns(3)
        cid_map = {f"{r['campaign_id']} — {r['campaign_name']}": r["campaign_id"] for _, r in camp_df.iterrows()}
        from_lbl = sc1.selectbox("Shift Budget FROM", list(cid_map.keys()), index=1)
        to_lbl = sc2.selectbox("Shift Budget TO", list(cid_map.keys()), index=3)
        shift_amt = sc3.slider("Amount to Reallocate (₹)", min_value=5000, max_value=80000, value=40000, step=5000)

        sim = simulate_reallocation(cid_map[from_lbl], cid_map[to_lbl], shift_amt, as_of_str)
        if "error" in sim:
            st.warning(sim["error"])
        else:
            m1, m2, m3 = st.columns(3)
            m1.metric("Est. Visitors Lost", f"-{sim['estimated_visitors_lost']}", f"At ₹{sim['from_cac']:.2f}/visitor")
            m2.metric("Est. Visitors Gained", f"+{sim['estimated_visitors_gained']}", f"At ₹{sim['to_cac']:.2f}/visitor")
            m3.metric("Net Incremental Visitors", f"+{sim['net_incremental_visitors']}", "Same total budget")
            st.caption(f"Assumption: {sim['caveat']}")

        st.divider()
        st.subheader("Bengaluru Scale-Up Roadmap — 5 Ranked Growth Bets (RICE)")
        bets_df = pd.DataFrame([
            {"Rank": 1, "Strategy": "Show-Up Engine (₹99 Refundable + WA QR)", "Base Lift": "+420", "Budget": "₹20,000", "RICE": 178.5, "Decision": "DOUBLE DOWN"},
            {"Rank": 2, "Strategy": "Inter-College Club Alliances & Bulk Entry", "Base Lift": "+560", "Budget": "₹65,000", "RICE": 144.0, "Decision": "DOUBLE DOWN"},
            {"Rank": 3, "Strategy": "Viral 3+1 Squad Referral Loop", "Base Lift": "+490", "Budget": "₹60,000", "RICE": 138.8, "Decision": "DOUBLE DOWN"},
            {"Rank": 4, "Strategy": "Outcome-Linked Campus Ambassadors", "Base Lift": "+290", "Budget": "₹65,000", "RICE": 48.3, "Decision": "SCALE SELECTIVELY"},
            {"Rank": 5, "Strategy": "Broad Paid Social & Macro-Creator Blitz", "Base Lift": "+140", "Budget": "₹90,000", "RICE": 18.0, "Decision": "REJECT / CUT 64%"},
        ])
        st.dataframe(bets_df, use_container_width=True, hide_index=True)

    # -------------------- TAB 3: MANAGE EXECUTION (PERSISTENT WRITES) --------------------
    with tabs[2]:
        st.subheader("Campaign Controls & Target Overrides")
        st.caption("Any change saved here immediately updates all funnel metrics and your AI Copilot on the right.")
        edit_c1, edit_c2 = st.columns([1.2, 1])

        with edit_c1:
            sel_cid = st.selectbox(
                "Select Campaign",
                camp_df["campaign_id"].tolist(),
                format_func=lambda x: f"{x} — {camp_df.loc[camp_df['campaign_id']==x, 'campaign_name'].values[0]}",
            )
            curr_row = camp_df[camp_df["campaign_id"] == sel_cid].iloc[0]
            status_opts = ["Double Down", "Scale Selectively", "Maintain", "Change / Restrict", "Pause / Cut", "Active"]
            curr_idx = status_opts.index(curr_row["status"]) if curr_row["status"] in status_opts else 0

            with st.form(f"edit_campaign_form_{sel_cid}"):
                new_owner = st.text_input("Owner", value=curr_row["owner_name"], key=f"owner_{sel_cid}")
                new_status = st.selectbox("Execution Status", status_opts, index=curr_idx, key=f"status_{sel_cid}")
                budget_delta = st.number_input(
                    "Spend Adjustment (₹, + or -)",
                    value=int(curr_row["budget_delta_inr"]),
                    step=5000,
                    key=f"delta_{sel_cid}",
                    help="Modifies Net Spend and recalculates CAC live across the dashboard and AI Copilot.",
                )
                new_notes = st.text_input("Decision Notes", value=curr_row["notes"], key=f"notes_{sel_cid}")
                if st.form_submit_button("💾 Save Campaign Update", use_container_width=True):
                    conn = get_conn()
                    conn.execute("""
                        UPDATE campaign_overrides
                        SET owner_name = ?, status = ?, budget_delta_inr = ?, notes = ?, updated_at = ?
                        WHERE campaign_id = ?
                    """, (new_owner, new_status, int(budget_delta), new_notes, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), sel_cid))
                    conn.commit()
                    conn.close()
                    st.success(f"Saved updates for {sel_cid}. Analytics & Copilot refreshed.")
                    st.rerun()

        with edit_c2:
            with st.form("target_override_form"):
                st.markdown("**Festival Targets**")
                enable_ovr = st.checkbox("Use Custom Targets", value=(goals["target_version"] == "Custom User Override"))
                g_vis = st.number_input("Unique Visitors Goal", value=int(goals["visitors_goal"]), step=100)
                g_reg = st.number_input("Registrations Goal", value=int(goals["registrations_goal"]), step=100)
                g_bud = st.number_input("Approved Budget (₹)", value=int(goals["budget_inr"]), step=10000)
                if st.form_submit_button("🎯 Save Targets", use_container_width=True):
                    conn = get_conn()
                    conn.execute("""
                        UPDATE target_override SET enabled = ?, visitors_goal = ?, registrations_goal = ?, budget_inr = ? WHERE id = 1
                    """, (1 if enable_ovr else 0, int(g_vis), int(g_reg), int(g_bud)))
                    conn.commit()
                    conn.close()
                    st.success("Targets updated!")
                    st.rerun()

        st.divider()
        st.subheader("Execution Task Board")
        conn = get_conn()
        tasks_df = pd.read_sql("SELECT * FROM tasks ORDER BY task_id DESC", conn)
        conn.close()

        edited_tasks = st.data_editor(
            tasks_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "task_id": "ID",
                "title": "Action Item",
                "campaign_id": "Camp.",
                "owner_name": "Owner",
                "priority": st.column_config.SelectboxColumn("Priority", options=["High", "Medium", "Low"]),
                "status": st.column_config.SelectboxColumn("Status", options=["To Do", "In Progress", "Blocked", "Done"]),
                "due_date": "Due Date",
                "expected_impact": "Expected Impact",
                "created_by": "Source",
            },
            disabled=["task_id", "created_by", "created_at"],
        )
        if st.button("💾 Save Task Board Changes"):
            conn = get_conn()
            for _, r in edited_tasks.iterrows():
                conn.execute(
                    "UPDATE tasks SET title=?, owner_name=?, priority=?, status=?, due_date=?, expected_impact=? WHERE task_id=?",
                    (r["title"], r["owner_name"], r["priority"], r["status"], r["due_date"], r["expected_impact"], int(r["task_id"])),
                )
            conn.commit()
            conn.close()
            st.success("Task updates saved!")
            st.rerun()

        with st.expander("➕ Add Action Item Manually"):
            with st.form("add_task_form"):
                t_title = st.text_input("Task Title")
                t_cid = st.selectbox("Campaign", camp_df["campaign_id"].tolist())
                t_owner = st.selectbox("Owner", ["Meera Iyer", "Arjun Verma", "Nisha Rao", "Dev Malhotra"])
                t_prio = st.selectbox("Priority", ["High", "Medium", "Low"])
                t_due = st.date_input("Due Date", value=datetime(2025, 4, 1))
                t_imp = st.text_input("Expected Impact")
                if st.form_submit_button("Add Task") and t_title.strip():
                    conn = get_conn()
                    conn.execute("""
                        INSERT INTO tasks (title, campaign_id, owner_name, priority, status, due_date, expected_impact, created_by, created_at)
                        VALUES (?, ?, ?, ?, 'To Do', ?, ?, 'Manual', ?)
                    """, (t_title, t_cid, t_owner, t_prio, t_due.strftime("%Y-%m-%d"), t_imp, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
                    conn.commit()
                    conn.close()
                    st.success("Task added!")
                    st.rerun()


# ==============================================================================
# RIGHT DOCKED PANEL: PERSISTENT AI GROWTH ANALYST & COPILOT
# ==============================================================================
if copilot_col is not None:
    with copilot_col:
        h_left, h_right = st.columns([3, 1])
        with h_left:
            st.markdown('<div class="copilot-header">🤖 Growth Copilot</div>', unsafe_allow_html=True)
            st.caption(f"Live context • As of {as_of_str}")
        with h_right:
            if st.button("Clear", use_container_width=True, help="Reset conversation"):
                st.session_state.messages = []
                st.session_state.pop("pending_task", None)
                st.rerun()

        # Compact 2x2 Quick Prompts (Zero text truncation)
        quick_prompts = [
            ("📉 Diagnose goal miss", "Why did we miss the 2,200 visitor goal? Diagnose the biggest bottleneck."),
            ("💸 Shift ₹40K + task", "Simulate shifting ₹40,000 from Paid Social (C02) to College Partnerships (C04) and propose a task for Arjun Verma."),
            ("👥 Duplicate names check", "How many unique external people are named Karan Batra, and how many internal, staff, or test records exist?"),
            ("❓ Test data gaps", "What is the average age of attendees and did email opens cause higher attendance?"),
        ]
        clicked_starter = None
        r1c1, r1c2 = st.columns(2)
        if r1c1.button(quick_prompts[0][0], use_container_width=True, key="qp_0"):
            clicked_starter = quick_prompts[0][1]
        if r1c2.button(quick_prompts[1][0], use_container_width=True, key="qp_1"):
            clicked_starter = quick_prompts[1][1]
        r2c1, r2c2 = st.columns(2)
        if r2c1.button(quick_prompts[2][0], use_container_width=True, key="qp_2"):
            clicked_starter = quick_prompts[2][1]
        if r2c2.button(quick_prompts[3][0], use_container_width=True, key="qp_3"):
            clicked_starter = quick_prompts[3][1]

        # Fixed-Height Scrollable Conversation Window
        chat_box = st.container(height=470, border=True)
        with chat_box:
            if not st.session_state.messages:
                with st.chat_message("assistant"):
                    st.markdown(
                        "Hi! I'm connected to your live campaign metrics, budgets, and task board. "
                        "Ask me to diagnose bottlenecks, run budget what-ifs, or stage action items — "
                        "and I'll reflect any edits you make on the left immediately."
                    )
            for msg in st.session_state.messages:
                with st.chat_message(msg["role"]):
                    st.markdown(msg["content"])

        # Human-in-the-Loop Action Confirmation Card (Right above input)
        if st.session_state.get("pending_task"):
            pt = st.session_state["pending_task"]
            with st.container(border=True):
                st.markdown("**Confirm Action Item**")
                st.markdown(
                    f"• **Task:** {pt['title']}\n"
                    f"• **Campaign:** {pt['campaign_id']} | **Owner:** {pt['owner_name']}\n"
                    f"• **Priority:** {pt['priority']} | **Due:** {pt['due_date']}\n"
                    f"• **Impact:** {pt['expected_impact']}"
                )
                ac1, ac2 = st.columns(2)
                if ac1.button("✅ Approve & Add", type="primary", use_container_width=True):
                    conn = get_conn()
                    conn.execute("""
                        INSERT INTO tasks (title, campaign_id, owner_name, priority, status, due_date, expected_impact, created_by, created_at)
                        VALUES (?, ?, ?, ?, 'To Do', ?, ?, 'AI Copilot', ?)
                    """, (pt["title"], pt["campaign_id"], pt["owner_name"], pt["priority"], pt["due_date"], pt["expected_impact"], datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
                    conn.commit()
                    conn.close()
                    st.session_state.pop("pending_task")
                    st.toast("Action item added to Task Board!", icon="✅")
                    st.rerun()
                if ac2.button("Dismiss", use_container_width=True):
                    st.session_state.pop("pending_task")
                    st.rerun()

        # Pinned Chat Input Strictly Below the Message Box
        user_input = st.chat_input("Ask about funnels, budgets, or tasks...")
        prompt = clicked_starter or user_input

        if prompt:
            if not api_key:
                st.error("Add your Gemini API Key in the left sidebar or Secrets to activate Copilot.")
            else:
                st.session_state.messages.append({"role": "user", "content": prompt})
                with chat_box:
                    with st.chat_message("user"):
                        st.markdown(prompt)
                    with st.chat_message("assistant"):
                        with st.spinner("Analyzing live campaign data..."):
                            try:
                                reply, proposed_task, trace = build_copilot_response(
                                    prompt, st.session_state.messages[:-1], as_of_str, api_key
                                )
                                st.session_state.messages.append({
                                    "role": "assistant",
                                    "content": reply,
                                    "trace": trace,
                                })
                                if proposed_task:
                                    st.session_state["pending_task"] = proposed_task
                                st.rerun()
                            except Exception as e:
                                st.error(f"Could not complete analysis: {e}")