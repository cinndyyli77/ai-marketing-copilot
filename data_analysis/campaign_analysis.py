"""Response-rate analysis and the structured insights handed to the GenAI step."""
import math

import pandas as pd

VARIABLES = ["age_group", "job", "education", "month", "contact",
             "contacts", "previous_outcome"]
MIN_N = 200   # smaller groups are reported but never ranked or recommended

# Segments overlap: one customer can be in several.
SEGMENTS = {
    "Said yes in a previous campaign": lambda d: d.previous_outcome == "success",
    "Said no in a previous campaign": lambda d: d.previous_outcome == "failure",
    "Not contacted before": lambda d: d.previous_outcome == "not contacted before",
    "Age 60+": lambda d: d.age >= 60,
    "Under 25": lambda d: d.age < 25,
    "Students": lambda d: d.job == "student",
    "Retired": lambda d: d.job == "retired",
    "Admin jobs": lambda d: d.job == "admin.",
    "Blue-collar jobs": lambda d: d.job == "blue-collar",
    "Services jobs": lambda d: d.job == "services",
    "University degree": lambda d: d.education.isin(["university.degree", "tertiary"]),
    "Reached by cellular": lambda d: d.contact == "cellular",
    "Reached by landline": lambda d: d.contact == "telephone",
}


def wilson(k, n, z=1.96):
    p, d = k / n, 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(mid - half, 4), round(mid + half, 4)


def group_stats(df, mask):
    """Rate, 95% interval, lift vs. all customers, and same-month lift.

    same_month_lift = the group's rate / the rate it would have had if each member
    responded like the average customer called in the same calendar month and year.
    It separates 'who they are' from 'when the bank happened to call them'.
    """
    g = df[mask]
    n, k = len(g), int(g["subscribed"].sum())
    if n == 0:
        return None
    rate, overall = k / n, df["subscribed"].mean()
    lo, hi = wilson(k, n)
    out = {"customers": n, "subscribers": k, "response_rate": round(rate, 4),
           "ci95": [lo, hi], "lift": round(rate / overall, 2) if overall else None,
           "share_of_customers": round(n / len(df), 4),
           "share_of_subscribers": round(k / max(df["subscribed"].sum(), 1), 4),
           "same_month_lift": None, "same_month_z": None}
    if df["year"].notna().all():
        exp = df.groupby(["year", "month"])["subscribed"].transform("mean")[mask]
        if exp.sum() > 0:
            out["same_month_lift"] = round(k / exp.sum(), 2)
            sd = math.sqrt((exp * (1 - exp)).sum())
            out["same_month_z"] = round((k - exp.sum()) / sd, 1) if sd else None
    return out


def response_by(df, column):
    rows = [{"value": v, **group_stats(df, df[column] == v)} for v in df[column].unique()]
    return pd.DataFrame(rows).sort_values("response_rate", ascending=False, ignore_index=True)


def strength(s):
    """Plain label the prompt can use to decide how hard to lean on a segment."""
    if s["customers"] < MIN_N:
        return "too small"
    lift, z = s["same_month_lift"], s["same_month_z"]
    if lift is None or z is None:
        return "timing not checked"
    if abs(z) < 1.96:
        return "no clear difference"
    if lift >= 1.25:
        return "strong positive"
    if lift > 1:
        return "modest positive"
    return "strong negative" if lift <= 0.8 else "modest negative"


def rank_segments(df):
    rows = []
    for name, rule in SEGMENTS.items():
        s = group_stats(df, rule(df))
        if s and s["customers"] >= MIN_N:
            rows.append({"segment": name, **s, "evidence": strength(s)})
    out = pd.DataFrame(rows)
    key = "same_month_lift" if out["same_month_lift"].notna().all() else "lift"
    return out.sort_values(key, ascending=False, ignore_index=True)


def call_yield(df, max_call=10):
    """Success rate of the k-th call among customers who received a k-th call.
    Assumes the recorded outcome belongs to the customer's last call."""
    total_yes, total_calls = df["subscribed"].sum(), df["campaign"].sum()
    rows = []
    for k in range(1, max_call + 1):
        reached = int((df["campaign"] >= k).sum())
        if not reached:
            break
        yes = int(df.loc[df["campaign"] == k, "subscribed"].sum())
        rows.append({
            "call_number": k, "customers_called": reached, "subscriptions": yes,
            "success_rate": round(yes / reached, 4),
            "share_of_subscriptions_after": round(
                df.loc[df["campaign"] > k, "subscribed"].sum() / max(total_yes, 1), 4),
            "share_of_calls_after": round(
                (df["campaign"] - k).clip(lower=0).sum() / total_calls, 4)})
    return pd.DataFrame(rows)


def contact_comparison(df):
    """Cellular vs. landline among customers called in the same month and year,
    weighted by the number of cellular customers. Needs both types in the month."""
    if df["year"].isna().any():
        return None
    g = df[df["contact"].isin(["cellular", "telephone"])]
    t = g.groupby(["year", "month", "contact"])["subscribed"].agg(["size", "mean"]).unstack().dropna()
    if t.empty:
        return None
    w = t[("size", "cellular")]
    cell = (t[("mean", "cellular")] * w).sum() / w.sum()
    land = (t[("mean", "telephone")] * w).sum() / w.sum()
    return {"cellular_rate": round(cell, 4), "landline_rate": round(land, 4),
            "ratio": round(cell / land, 2) if land else None}


def by_year(df):
    if df["year"].isna().any():
        return pd.DataFrame(columns=["year", "customers", "subscribers", "response_rate"])
    g = df.groupby("year")["subscribed"].agg(customers="size", subscribers="sum",
                                             response_rate="mean").reset_index()
    return g.astype({"year": int}).round({"response_rate": 4})


def baseline_model(df):
    """Logistic regression on customer profile, contact type and previous outcome.
    Left out: duration (known only after the call), campaign (final call count),
    month and the economic indicators (they describe the period, not the customer)."""
    from sklearn.compose import make_column_transformer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import StratifiedKFold, cross_val_predict
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import OneHotEncoder

    cols = ["age_group", "job", "marital", "education", "default", "housing",
            "loan", "contact", "previous_outcome"]
    model = make_pipeline(
        make_column_transformer((OneHotEncoder(handle_unknown="ignore"), cols)),
        LogisticRegression(max_iter=2000))

    def score(y, p):
        ranked = pd.DataFrame({"y": list(y), "p": p}).sample(frac=1, random_state=42)
        top = ranked.sort_values("p", ascending=False, kind="stable").head(len(ranked) // 5)
        return {"auc": round(float(roc_auc_score(y, p)), 3),
                "base_rate": round(float(ranked.y.mean()), 4),
                "top20_rate": round(float(top.y.mean()), 4),
                "top20_share_of_subscribers": round(float(top.y.sum() / ranked.y.sum()), 4)}

    X, y = df[cols], df["subscribed"]
    cv = StratifiedKFold(5, shuffle=True, random_state=42)
    result = {"features": cols, "cross_validated": score(
        y, cross_val_predict(model, X, y, cv=cv, method="predict_proba")[:, 1])}
    if df["year"].notna().all():
        tr, te = df["year"] < 2010, df["year"] == 2010
        model.fit(X[tr], y[tr])
        result["train_2008_2009_test_2010"] = score(y[te], model.predict_proba(X[te])[:, 1])
    return result


# Which analysis dimension each segment belongs to (the "dimension" field).
DIMENSIONS = {"Said yes": "previous_outcome", "Said no": "previous_outcome",
              "Not contacted": "previous_outcome", "Age": "age", "Under": "age",
              "University": "education", "Reached": "contact_method"}


def _dimension(name):
    return next((d for start, d in DIMENSIONS.items() if name.startswith(start)), "job")


def _versus(ratio, z=None):
    if z is not None and abs(z) < 1.96:
        return "similar to"
    return "higher than" if ratio > 1 else "lower than" if ratio < 1 else "similar to"


def build_insights(df):
    """historical_insights in the format agreed with Members B and C.
    Every insight has the same six fields. Ids follow the order of SEGMENTS,
    so SEG_001 always means the same segment, whichever dataset is used."""
    total, yes = len(df), int(df["subscribed"].sum())
    insights = []

    def add(number, dimension, segment, size, rate, comparison):
        insights.append({"insight_id": f"SEG_{number:03d}", "dimension": dimension,
                         "segment": segment, "sample_size": int(size),
                         "response_rate": round(float(rate), 4), "comparison": comparison})

    contact = contact_comparison(df)
    for number, (name, rule) in enumerate(SEGMENTS.items(), start=1):
        s = group_stats(df, rule(df))
        if not s or s["customers"] < MIN_N or not s["lift"]:
            continue
        text = f"{_versus(s['lift']).capitalize()} overall average ({s['lift']:.2f}x)"
        if s["same_month_lift"] is not None:
            text += (f"; {_versus(s['same_month_lift'], s['same_month_z'])} the average for customers "
                     f"called in the same months ({s['same_month_lift']:.2f}x)")
        text += "."
        if name.startswith("Reached") and contact and contact["ratio"]:
            text += (f" Within the same months: cellular {contact['cellular_rate']:.1%}, "
                     f"landline {contact['landline_rate']:.1%}. Phone calls only.")
        add(number, _dimension(name), name, s["customers"], s["response_rate"], text)

    calls = call_yield(df).set_index("call_number")
    for offset, k in enumerate((1, 3, 5), start=1):
        if k in calls.index:
            r = calls.loc[k]
            add(len(SEGMENTS) + offset, "contact_frequency", f"Call {k} in the same campaign",
                r.customers_called, r.success_rate,
                f"Success rate of this one call, so not comparable with the overall average. Later calls "
                f"were {r.share_of_calls_after:.1%} of all calls and {r.share_of_subscriptions_after:.1%} "
                f"of subscriptions.")
    for offset, r in enumerate(by_year(df).itertuples(), start=1):
        add(len(SEGMENTS) + 3 + offset, "year", f"Called in {int(r.year)}", r.customers, r.response_rate,
            f"{_versus(r.response_rate / (yes / total)).capitalize()} overall average. Background only: month "
            f"rates mix season with year, so this data does not show a best launch month.")
    return {"dataset_summary": {"sample_size": total, "positive_responses": yes,
                                "overall_response_rate": round(yes / total, 4)},
            "insights": insights}


def _records(table):
    return table.astype(object).where(table.notna(), None).to_dict("records")


def analyze(df, quality):
    """Full analysis as one JSON-ready dictionary (used by /analyze-data)."""
    return {"historical_insights": build_insights(df),
            "data_quality": quality,
            "segment_ranking": _records(rank_segments(df)),
            "call_yield": _records(call_yield(df)),
            "response_by_year": _records(by_year(df)),
            "response_by_variable": {v: _records(response_by(df, v)) for v in VARIABLES}}
