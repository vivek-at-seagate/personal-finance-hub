from datetime import datetime
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    page_title="Finance & Retirement Hub",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Mobile-friendly compact CSS
st.markdown(
    """
    <style>
      .block-container { padding-top: 1.1rem; padding-bottom: 2rem; max-width: 1100px; }
      div[data-testid="stMetric"] {
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 12px;
        padding: 12px 14px;
      }
      div[data-testid="stMetricValue"] { font-size: 1.32rem; }
      .stTabs [data-baseweb="tab-list"] { gap: 6px; overflow-x: auto; }
      .stTabs [data-baseweb="tab"] { padding: 8px 14px; font-weight: 600; font-size: 0.9rem; }
    </style>
    """,
    unsafe_allow_html=True,
)

DEFAULT_SHEET_ID = "1cF3aIQs-IovOvFIvm1bD8Xvrl3qKE9yMV2tISSr1t88"
SS_MULTIPLIERS = {62: 0.70, 67: 1.00, 70: 1.24}

# Updated 12/28/2026 baseline fallback (includes wife's newly linked accounts)
SAMPLE_ACCOUNTS = pd.DataFrame(
    [
        ["Wells Fargo Way2Save Savings (...5175)", "Liquid Cash", "Taxable", "Joint", 297.68, "Tiller Auto (Synced 12/28/26)"],
        ["Wells Fargo Everyday Checking (...8009)", "Liquid Cash", "Taxable", "Joint", 34278.74, "Tiller Auto (Synced 12/28/26)"],
        ["Discover Cashback Debit (...2980)", "Liquid Cash", "Taxable", "Spouse/Joint", 13185.38, "Tiller Auto (Synced 12/28/26)"],
        ["Fidelity 401(k) (...9454)", "Retirement", "Pre-Tax", "Primary", 381103.96, "Tiller Auto (Synced 12/28/26)"],
        ["E*TRADE Individual Brokerage (-3940)", "Taxable", "Taxable", "Primary", 49948.56, "Tiller Auto (Synced 12/28/26)"],
        ["E*TRADE Stock Plan STX (-3940)", "Taxable", "Taxable", "Primary", 293266.69, "Tiller Auto (Synced 12/28/26)"],
        ["HSA Bank Cash (...3B92)", "Retirement", "Roth/Tax-Free", "Primary", 1000.00, "Tiller Auto (Synced 12/28/26)"],
        ["HSA Bank Managed RIA (...0545)", "Retirement", "Roth/Tax-Free", "Primary", 15963.79, "Tiller Auto (Synced 12/28/26)"],
        ["SoFi Robo Roth IRA (...7482 / 5TM-87482-10)", "Retirement", "Roth/Tax-Free", "Primary", 31330.68, "Tiller Auto (Synced 12/28/26)"],
        ["SoFi Self-Directed Traditional IRA (6GC41382)", "Retirement", "Pre-Tax", "Primary", 0.00, "Manual (Pending Recharacterization)"],
        ["Wife's Roth IRA (Betterment ...1841)", "Retirement", "Roth/Tax-Free", "Spouse", 14976.45, "Tiller Auto (Synced 12/28/26)"],
        ["Wife's Traditional IRA (Betterment ...8089)", "Retirement", "Pre-Tax", "Spouse", 0.00, "Tiller Auto (Synced 12/28/26)"],
        ["MN College Savings Plan 529", "Education 529", "Roth/Tax-Free", "Family", 75811.56, "Manual (Needs Reconnect)"],
        ["Ohio CollegeAdvantage 529", "Education 529", "Roth/Tax-Free", "Family", 65867.26, "Manual (Needs Reconnect)"],
        ["Eden Prairie, MN Home", "Real Estate", "Illiquid", "Joint", 711200.00, "Manual / Zillow"],
        ["Overseas Home (India, est. USD)", "Real Estate", "Illiquid", "Joint", 300000.00, "Manual + Live FX"],
        ["Bell Bank Mortgage (...4289)", "Liability", "Debt", "Joint", -419080.65, "Tiller Auto / Yodlee (Synced 12/28/26)"],
        ["Chase Ultimate Rewards (...5368)", "Liability", "Debt", "Primary", -970.47, "Tiller Auto (Synced 12/28/26)"],
        ["Amex Delta SkyMiles Gold (...3004)", "Liability", "Debt", "Primary", -2586.15, "Tiller Auto (Synced 12/28/26)"],
        ["Discover it chrome Card (...5550)", "Liability", "Debt", "Spouse", -99.91, "Tiller Auto (Synced 12/28/26)"],
        ["Costco Anywhere Visa by Citi (...4111)", "Liability", "Debt", "Spouse/Joint", -492.20, "Tiller Auto (Synced 12/28/26)"],
    ],
    columns=["Account Name", "Asset Bucket", "Tax Treatment", "Owner", "Balance ($)", "Tiller Money Sync Method"],
)

SAMPLE_ASSUMPTIONS = {
    "current_age": 46,
    "gross_income": 216981.0,
    "net_monthly_income": 12073.29,
    "core_monthly_expenses": 11059.61,
    "annual_core_save": 51624.0,
    "annual_529_save": 0.0,
    "home_maint_rate": 0.01,
    "fun_cap_pct": 0.10,
    "nominal_return": 7.0,
    "inflation": 2.5,
    "annual_ret_spend": 105000.0,
    "ss_fra_monthly": 6083.0,
    "marginal_tax_pct": 30.0,
    "mortgage_rate_pct": 3.00,
    "cd_gross_yield_pct": 4.25,
}


def parse_money(val) -> float:
    if val is None or val == "":
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).replace("$", "").replace(",", "").replace("%", "").replace(" ", "").strip()
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    try:
        return float(s)
    except ValueError:
        return 0.0


def parse_pct(val, fallback: float) -> float:
    if val is None or str(val).strip() == "":
        return fallback
    v = parse_money(val)
    # If sheet returns decimal like 0.07 for 7.0%, convert to percentage points
    if 0 < abs(v) < 1.0 and "%" not in str(val):
        return v * 100.0
    return v


def fmt_k(val: float) -> str:
    sign = "-" if val < 0 else ""
    a = abs(val)
    if a >= 1e6:
        return f"{sign}${a / 1e6:.2f}M"
    return f"{sign}${a:,.0f}"


def fmt_exact(val: float) -> str:
    sign = "-" if val < 0 else ""
    return f"{sign}${abs(val):,.2f}"


def normalize_bucket(raw: str, bal: float) -> str:
    s = str(raw).lower()
    if "cash" in s or "checking" in s or "saving" in s:
        return "Liquid Cash"
    if "529" in s or "edu" in s or "college" in s:
        return "Education 529"
    if "real" in s or "home" in s or "property" in s or "illiquid" in s:
        return "Real Estate"
    if "liab" in s or "debt" in s or "loan" in s or "mortgage" in s or "card" in s or bal < 0:
        return "Liability"
    if "retire" in s or "401" in s or "ira" in s or "hsa" in s:
        return "Retirement"
    return "Taxable"


@st.cache_data(ttl=60, show_spinner=False)
def load_sheet_data():
    """Reads live data across Accounts & Asset Buckets, Assumptions & SS, Cash Flow, and Property & Debt."""
    loaded_at = datetime.now().strftime("%I:%M %p")
    if "gcp_service_account" not in st.secrets:
        return (
            SAMPLE_ACCOUNTS.copy(),
            SAMPLE_ASSUMPTIONS.copy(),
            False,
            f"12/28/26 snapshot (no GCP secret configured · loaded {loaded_at})",
        )

    try:
        import gspread
        from google.oauth2.service_account import Credentials

        scopes = ["https://www.googleapis.com/auth/spreadsheets.readonly"]
        creds = Credentials.from_service_account_info(dict(st.secrets["gcp_service_account"]), scopes=scopes)
        gc = gspread.authorize(creds)
        sheet_id = st.secrets.get("sheet_id", DEFAULT_SHEET_ID)
        sh = gc.open_by_key(sheet_id)

        # 1. Read Accounts & Asset Buckets dynamically
        ws = sh.worksheet("Accounts & Asset Buckets")
        rows = ws.get_all_values()
        header_idx = None
        for i, r in enumerate(rows):
            joined = " ".join(c.lower() for c in r)
            if "account name" in joined and "balance" in joined:
                header_idx = i
                break

        if header_idx is None:
            return (
                SAMPLE_ACCOUNTS.copy(),
                SAMPLE_ASSUMPTIONS.copy(),
                False,
                "Could not locate header row in 'Accounts & Asset Buckets'.",
            )

        headers = [c.strip() for c in rows[header_idx]]
        records = []
        for r in rows[header_idx + 1 :]:
            if not any(c.strip() for c in r):
                continue
            row_dict = {headers[j]: (r[j] if j < len(r) else "") for j in range(len(headers)) if headers[j]}
            name = str(row_dict.get("Account Name", "")).strip()
            name_low = name.lower()
            if not name or name_low.startswith("total") or name_low.startswith("summary") or name_low.startswith("subtotal"):
                continue
            # Stop if we hit a separate summary table header row
            if name_low in ("asset bucket", "owner", "category", "net worth"):
                break
            bal = parse_money(row_dict.get("Balance ($)", row_dict.get("Balance", 0)))
            bucket = normalize_bucket(row_dict.get("Asset Bucket", ""), bal)
            tax = str(row_dict.get("Tax Treatment", "Taxable")).strip() or "Taxable"
            owner = str(row_dict.get("Owner", "Joint")).strip() or "Joint"
            sync = str(row_dict.get("Tiller Money Sync Method", row_dict.get("Sync Method", "Manual"))).strip()
            records.append([name, bucket, tax, owner, bal, sync])

        df = pd.DataFrame(
            records,
            columns=["Account Name", "Asset Bucket", "Tax Treatment", "Owner", "Balance ($)", "Tiller Money Sync Method"],
        )
        if df.empty:
            return SAMPLE_ACCOUNTS.copy(), SAMPLE_ASSUMPTIONS.copy(), False, "No account rows found; showing 12/28/26 fallback."

        # 2. Pull key parameters from Assumptions & SS
        assumptions = SAMPLE_ASSUMPTIONS.copy()
        try:
            ws_a = sh.worksheet("Assumptions & SS")
            a_rows = ws_a.get_all_values()
            for r in a_rows:
                if len(r) < 3:
                    continue
                key = str(r[1]).lower().strip()
                val = r[2]
                if "current age" in key:
                    v = int(parse_money(val))
                    if 18 <= v <= 85:
                        assumptions["current_age"] = v
                elif "gross income" in key:
                    v = parse_money(val)
                    if v > 0:
                        assumptions["gross_income"] = v
                elif "nominal" in key and "return" in key:
                    v = parse_pct(val, assumptions["nominal_return"])
                    if 1.0 <= v <= 15.0:
                        assumptions["nominal_return"] = v
                elif "inflation" in key:
                    v = parse_pct(val, assumptions["inflation"])
                    if 0.0 <= v <= 10.0:
                        assumptions["inflation"] = v
                elif "spending" in key and "retire" in key:
                    v = parse_money(val)
                    if v > 0:
                        assumptions["annual_ret_spend"] = v
                elif "tax rate" in key:
                    v = parse_pct(val, assumptions["marginal_tax_pct"])
                    if 0.0 <= v <= 60.0:
                        assumptions["marginal_tax_pct"] = v
                elif ("social security" in key or "ss" in key) and ("monthly" in key or "fra" in key):
                    v = parse_money(val)
                    if v > 0:
                        assumptions["ss_fra_monthly"] = v
                elif "retirement" in key and ("contrib" in key or "hsa" in key or "roth" in key):
                    v = parse_money(val)
                    if v >= 0:
                        assumptions["annual_core_save"] = v
                elif "529" in key and "contrib" in key:
                    v = parse_money(val)
                    if v >= 0:
                        assumptions["annual_529_save"] = v
        except Exception:
            pass

        # 3. Best-effort pull of mortgage rate from Property & Debt
        try:
            ws_p = sh.worksheet("Property & Debt")
            p_rows = ws_p.get_all_values()
            for r in p_rows:
                if len(r) < 4:
                    continue
                if "mortgage" in str(r[1]).lower() and "term" not in str(r[1]).lower():
                    v = parse_pct(r[3], assumptions["mortgage_rate_pct"])
                    if 0.5 <= v <= 12.0:
                        assumptions["mortgage_rate_pct"] = v
                        break
        except Exception:
            pass

        # 4. Best-effort pull of monthly net cash flow from Cash Flow & Short-Term
        try:
            ws_c = sh.worksheet("Cash Flow & Short-Term")
            c_rows = ws_c.get_all_values()
            for r in c_rows:
                if len(r) < 3:
                    continue
                label = str(r[1]).lower()
                if "total recorded net income" in label or "net take-home pay" in label:
                    v = parse_money(r[2])
                    if v > 0:
                        assumptions["net_monthly_income"] = v
                        break
        except Exception:
            pass

        return df, assumptions, True, f"Live synced from Google Sheet · {len(df)} accounts · {loaded_at}"
    except Exception as exc:
        return SAMPLE_ACCOUNTS.copy(), SAMPLE_ASSUMPTIONS.copy(), False, f"Fallback to 12/28/26 snapshot ({exc})"


def simulate_projection(start_bal, cur_age, retire_age, claim_age, real_r_pct, annual_save, annual_spend, ss_fra_mo):
    ages = list(range(cur_age, 95))
    vals = []
    bal = float(start_bal)
    r = real_r_pct / 100.0
    ss_annual = ss_fra_mo * 12.0 * SS_MULTIPLIERS.get(claim_age, 1.0)
    for age in ages:
        vals.append(bal)
        if age < retire_age:
            bal = bal * (1.0 + r) + annual_save
        else:
            ss = ss_annual if age >= claim_age else 0.0
            bal = max(0.0, bal * (1.0 + r) - max(0.0, annual_spend - ss))
    return ages, vals, ss_annual


def run_monte_carlo(start_bal, cur_age, retire_age, claim_age, real_r_pct, annual_save, annual_spend, ss_fra_mo, runs=300):
    rng = np.random.default_rng(42)
    years = 94 - cur_age + 1
    mu = real_r_pct / 100.0
    sigma = 0.13
    ss_annual = ss_fra_mo * 12.0 * SS_MULTIPLIERS.get(claim_age, 1.0)
    mat = np.zeros((runs, years))
    bal = np.full(runs, float(start_bal))
    shocks = rng.normal(mu, sigma, size=(runs, years))
    for i in range(years):
        age = cur_age + i
        mat[:, i] = bal
        if age < retire_age:
            bal = np.maximum(0.0, bal * (1.0 + shocks[:, i]) + annual_save)
        else:
            ss = ss_annual if age >= claim_age else 0.0
            bal = np.maximum(0.0, bal * (1.0 + shocks[:, i]) - max(0.0, annual_spend - ss))
    return (
        np.percentile(mat, 10, axis=0),
        np.percentile(mat, 50, axis=0),
        np.percentile(mat, 90, axis=0),
    )


# ---------------- Header & Refresh ----------------
accounts_df, base_a, is_live, status_msg = load_sheet_data()

col_h1, col_h2 = st.columns([3, 1])
with col_h1:
    st.title("📈 Finance & Retirement Hub")
    badge = "🟢 Live Google Sheet" if is_live else "🟡 Snapshot Mode"
    st.caption(f"{badge} · {status_msg}")
with col_h2:
    if st.button("🔄 Refresh Live Data", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

if not is_live:
    with st.expander("Why am I seeing Snapshot Mode instead of Live Google Sheet?"):
        st.markdown(
            "In **Streamlit Community Cloud → Manage app → Settings → Secrets**, add your "
            "`[gcp_service_account]` TOML credentials (never commit `.json` keys to GitHub), "
            "share `Personal Finance & Retirement Hub` with that service account email as **Viewer**, "
            "and tap **🔄 Refresh Live Data**."
        )

# ---------------- Compute Totals ----------------
cash = accounts_df.loc[accounts_df["Asset Bucket"] == "Liquid Cash", "Balance ($)"].sum()
retire = accounts_df.loc[accounts_df["Asset Bucket"] == "Retirement", "Balance ($)"].sum()
taxable = accounts_df.loc[accounts_df["Asset Bucket"] == "Taxable", "Balance ($)"].sum()
edu529 = accounts_df.loc[accounts_df["Asset Bucket"] == "Education 529", "Balance ($)"].sum()
prop = accounts_df.loc[accounts_df["Asset Bucket"] == "Real Estate", "Balance ($)"].sum()
debt = abs(accounts_df.loc[accounts_df["Asset Bucket"] == "Liability", "Balance ($)"].sum())

invested_portfolio = retire + taxable
liquid_portfolio = cash + retire + taxable
total_assets = liquid_portfolio + edu529 + prop
net_worth = total_assets - debt

ep_rows = accounts_df[accounts_df["Account Name"].str.contains("Eden Prairie", case=False, na=False)]
ep_val = float(ep_rows["Balance ($)"].iloc[0]) if not ep_rows.empty else 711200.0
home_maint = ep_val * base_a["home_maint_rate"]
annual_take_home = base_a["net_monthly_income"] * 12.0
annual_core_exp = base_a["core_monthly_expenses"] * 12.0
annual_surplus = max(0.0, annual_take_home - annual_core_exp - base_a["annual_529_save"] - home_maint)
fun_cap = annual_surplus * base_a["fun_cap_pct"]

# ---------------- Tabs ----------------
tab_ov, tab_proj, tab_dec, tab_acct = st.tabs(["Overview", "40–50 Yr", "Decisions", "Accounts"])

with tab_ov:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Net Worth", fmt_k(net_worth), f"{fmt_k(total_assets)} assets")
    c2.metric("Invested Portfolio", fmt_k(invested_portfolio), f"Total w/ 529: {fmt_k(invested_portfolio + edu529)}")
    c3.metric("Liquid Cash", fmt_k(cash), "WF + Discover checking/savings")
    c4.metric("Total Debt", fmt_k(-debt), "Mortgage + all credit cards")

    col_g1, col_g2 = st.columns(2)
    with col_g1:
        st.subheader("Net Worth by Bucket")
        buckets = ["Cash", "Retirement", "Taxable", "529s", "Property", "Debt"]
        vals = [cash, retire, taxable, edu529, prop, -debt]
        fig_b = go.Figure(
            go.Bar(
                y=buckets,
                x=vals,
                orientation="h",
                marker_color=["#0ea5e9", "#2563eb", "#4f46e5", "#10b981", "#f59e0b", "#e11d48"],
                text=[fmt_k(v) for v in vals],
                textposition="outside",
            )
        )
        fig_b.update_layout(height=300, margin=dict(l=10, r=30, t=10, b=10), xaxis_tickprefix="$", yaxis=dict(autorange="reversed"))
        st.plotly_chart(fig_b, use_container_width=True)

    with col_g2:
        st.subheader("Tax-Bucket Mix (Liquid + Invested)")
        liq_df = accounts_df[accounts_df["Asset Bucket"].isin(["Liquid Cash", "Retirement", "Taxable"])]
        tax_grp = liq_df.groupby("Tax Treatment")["Balance ($)"].sum().reset_index()
        fig_t = go.Figure(
            go.Pie(
                labels=tax_grp["Tax Treatment"],
                values=tax_grp["Balance ($)"],
                hole=0.58,
                marker_colors=["#2563eb", "#10b981", "#6366f1"],
            )
        )
        fig_t.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=10), legend=dict(orientation="h", y=-0.1))
        st.plotly_chart(fig_t, use_container_width=True)

    st.subheader("Household Snapshot by Owner")
    owner_grp = accounts_df.groupby("Owner")["Balance ($)"].sum().sort_values(ascending=False).reset_index()
    fig_own = go.Figure(
        go.Bar(
            y=owner_grp["Owner"],
            x=owner_grp["Balance ($)"],
            orientation="h",
            marker_color="#3b82f6",
            text=[fmt_k(v) for v in owner_grp["Balance ($)"]],
            textposition="outside",
        )
    )
    fig_own.update_layout(height=230, margin=dict(l=10, r=40, t=10, b=10), xaxis_tickprefix="$", yaxis=dict(autorange="reversed"))
    st.plotly_chart(fig_own, use_container_width=True)

with tab_proj:
    st.subheader("40–50 Year Projection (Today's Dollars)")
    pc1, pc2 = st.columns(2)
    with pc1:
        retire_age = st.slider("Target Retirement Age", 52, 70, 62)
        annual_spend = st.slider("Annual Ret. Spending ($)", 50000, 160000, int(base_a["annual_ret_spend"]), 5000)
        annual_save = st.number_input("Annual Contrib (401k+HSA+Roth $)", 0, 150000, int(base_a["annual_core_save"]), 1000)
    with pc2:
        nom_ret = st.slider("Nominal Annual Return (%)", 4.0, 10.0, float(base_a["nominal_return"]), 0.5)
        inflation = st.slider("Inflation Rate (%)", 1.5, 5.0, float(base_a["inflation"]), 0.25)
        ss_fra = st.number_input("Household FRA Age-67 SS ($/mo)", 0, 15000, int(base_a["ss_fra_monthly"]), 100)

    sc1, sc2 = st.columns([2, 1])
    with sc1:
        ss_age = st.radio("Social Security Claiming Age", [62, 67, 70], index=1, horizontal=True)
    with sc2:
        show_mc = st.checkbox("Monte Carlo band", value=True)

    real_r = ((1.0 + nom_ret / 100.0) / (1.0 + inflation / 100.0) - 1.0) * 100.0
    ages, vals_sel, ss_annual = simulate_projection(
        invested_portfolio, base_a["current_age"], retire_age, ss_age, real_r, annual_save, annual_spend, ss_fra
    )
    _, vals_58, _ = simulate_projection(
        invested_portfolio, base_a["current_age"], 58, max(62, ss_age), real_r, annual_save, annual_spend, ss_fra
    )
    _, vals_67, _ = simulate_projection(
        invested_portfolio, base_a["current_age"], 67, 67, real_r, annual_save, annual_spend, ss_fra
    )

    ret_idx = max(0, retire_age - base_a["current_age"])
    k1, k2, k3 = st.columns(3)
    k1.metric(f"At Age {retire_age}", fmt_k(vals_sel[ret_idx]), f"Real return {real_r:.2f}%")
    k2.metric("Projected Age 94", fmt_k(vals_sel[-1]), "Today's dollars")
    k3.metric("Annual SS Benefit", fmt_k(ss_annual), f"Claiming @ {ss_age} ({int(SS_MULTIPLIERS[ss_age]*100)}%)")

    fig_p = go.Figure()
    if show_mc:
        p10, _, p90 = run_monte_carlo(
            invested_portfolio, base_a["current_age"], retire_age, ss_age, real_r, annual_save, annual_spend, ss_fra
        )
        fig_p.add_trace(go.Scatter(x=ages, y=p90, mode="lines", line=dict(width=0), showlegend=False))
        fig_p.add_trace(
            go.Scatter(
                x=ages,
                y=p10,
                mode="lines",
                fill="tonexty",
                fillcolor="rgba(37,99,235,0.12)",
                line=dict(width=1, color="rgba(225,29,72,0.45)"),
                name="Monte Carlo 10th–90th",
            )
        )
    fig_p.add_trace(go.Scatter(x=ages, y=vals_sel, mode="lines", line=dict(color="#2563eb", width=3), name=f"Retire {retire_age} (SS {ss_age})"))
    fig_p.add_trace(go.Scatter(x=ages, y=vals_58, mode="lines", line=dict(color="#f59e0b", width=1.8, dash="dash"), name="Retire 58"))
    fig_p.add_trace(go.Scatter(x=ages, y=vals_67, mode="lines", line=dict(color="#10b981", width=1.8, dash="dash"), name="Retire 67 (SS 67)"))
    fig_p.update_layout(height=360, margin=dict(l=10, r=10, t=20, b=10), hovermode="x unified", legend=dict(orientation="h", y=-0.18))
    st.plotly_chart(fig_p, use_container_width=True)

    ss_rows = []
    for a in [62, 67, 70]:
        mo = ss_fra * SS_MULTIPLIERS[a]
        yr = mo * 12
        ss_rows.append({"Claiming Age": f"Age {a}", "% of FRA": f"{int(SS_MULTIPLIERS[a]*100)}%", "Monthly": fmt_k(mo), "Annual": fmt_k(yr), "Cumulative by 85": fmt_k(max(0, 85 - a) * yr)})
    st.dataframe(pd.DataFrame(ss_rows), use_container_width=True, hide_index=True)

with tab_dec:
    st.subheader("Short-Term Choice: Spend vs. Repair vs. Invest")
    amt = st.slider("Cash Decision Amount ($)", 1000, 50000, 10000, 1000)
    real_rate = ((1.0 + base_a["nominal_return"] / 100.0) / (1.0 + base_a["inflation"] / 100.0)) - 1.0
    v20 = amt * ((1.0 + real_rate) ** 20)
    v40 = amt * ((1.0 + real_rate) ** 40)

    if amt <= fun_cap:
        st.success(f"**Guilt-Free:** {fmt_k(amt)} fits inside your estimated {fmt_k(fun_cap)} annual Fun/Trip cap.")
    else:
        st.warning(f"**Over Fun Cap:** {fmt_k(amt)} exceeds your estimated {fmt_k(fun_cap)} annual Fun/Trip cap.")

    fig_o = go.Figure(
        go.Bar(
            x=["Spend Now", "Invest 20 Yrs (Real)", "Invest 40 Yrs (Real)"],
            y=[amt, v20, v40],
            marker_color=["#94a3b8", "#2563eb", "#10b981"],
            text=[fmt_k(v) for v in [amt, v20, v40]],
            textposition="outside",
        )
    )
    fig_o.update_layout(height=270, margin=dict(l=10, r=10, t=20, b=10))
    st.plotly_chart(fig_o, use_container_width=True)

    st.divider()
    st.subheader("Big Call: Pay Off Mortgage vs. Taxable CD")
    d1, d2 = st.columns(2)
    with d1:
        proceeds = st.number_input("Net Proceeds ($)", 10000, 2000000, 175000, 5000)
        mort_rate = st.number_input("Mortgage Rate (%)", 0.0, 12.0, float(base_a["mortgage_rate_pct"]), 0.125)
    with d2:
        cd_gross = st.number_input("CD Gross Yield (%)", 0.0, 12.0, float(base_a["cd_gross_yield_pct"]), 0.1)
        tax_pct = st.number_input("Marginal Fed + MN Tax (%)", 0.0, 55.0, float(base_a["marginal_tax_pct"]), 1.0)

    cd_net = cd_gross * (1.0 - tax_pct / 100.0)
    mort_yr = proceeds * (mort_rate / 100.0)
    cd_yr = proceeds * (cd_net / 100.0)
    diff_yr = mort_yr - cd_yr
    m1, m2, m3 = st.columns(3)
    m1.metric("After-Tax CD Yield", f"{cd_net:.2f}%", f"{fmt_k(cd_yr)}/yr earned")
    m2.metric("Mortgage Savings", f"{mort_rate:.2f}%", f"{fmt_k(mort_yr)}/yr saved")
    if diff_yr >= 0:
        m3.metric("Winner", "Pay Mortgage", f"+{fmt_k(diff_yr)}/yr guaranteed")
    else:
        m3.metric("Winner", "Taxable CD", f"+{fmt_k(abs(diff_yr))}/yr + liquid")

    st.caption("*This is for informational purposes only. For financial advice, consult a professional.*")

with tab_acct:
    st.subheader("All Connected Household Accounts")
    owners = ["All"] + sorted(accounts_df["Owner"].unique().tolist())
    sel_owner = st.selectbox("Filter by Owner", owners, index=0)
    filt_df = accounts_df if sel_owner == "All" else accounts_df[accounts_df["Owner"] == sel_owner]

    disp = filt_df.copy()
    disp["Balance ($)"] = disp["Balance ($)"].map(fmt_exact)
    st.dataframe(disp, use_container_width=True, hide_index=True)
    st.caption(f"Showing {len(filt_df)} of {len(accounts_df)} accounts · Total selected net balance: **{fmt_exact(filt_df['Balance ($)'].sum())}**")
