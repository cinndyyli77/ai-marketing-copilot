"""Report and slide charts. Each function saves one PNG."""
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

from campaign_analysis import call_yield, rank_segments
from data_processing import MONTHS

BLUE, GRAY, INK, MUTED, GRID = "#257de0", "#a3a3a3", "#191919", "#666666", "#e5e5e5"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11,
                     "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED,
                     "ytick.color": INK, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.spines.left": False, "axes.edgecolor": GRID})


def _finish(fig, ax, title, path):
    ax.tick_params(length=0)
    fig.tight_layout(rect=(0, 0, 1, .92))
    fig.text(.015, .95, title, fontsize=12.5, fontweight="bold", va="center")
    if path:
        fig.savefig(path, dpi=200, facecolor="white")
    return fig


def segment_rates(df, path=None):
    s = rank_segments(df).sort_values("response_rate")
    fig, ax = plt.subplots(figsize=(8, 5.2))
    top = s.segment == "Said yes in a previous campaign"
    avg = df.subscribed.mean()
    ax.barh(s.segment, s.response_rate, height=.6, color=[BLUE if t else "#b6d5f8" for t in top])
    for i, r in enumerate(s.itertuples()):
        ax.plot(r.ci95, [i, i], color=INK, lw=1)
        ax.text(max(r.ci95[1], avg) + .008, i, f"{r.response_rate:.1%}  (n={r.customers:,})", va="center", fontsize=10)
    ax.axvline(avg, color=MUTED, lw=1, ls="--")
    ax.text(avg + .006, len(s) - .35, f"All customers {avg:.1%}", color=MUTED, fontsize=9)
    ax.set_xlim(0, .9); ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    return _finish(fig, ax, "Past subscribers respond far more than any other segment", path)


def timing_check(df, path=None):
    names = ["Said yes in a previous campaign", "Age 60+", "Students", "Retired", "Under 25"]
    s = rank_segments(df).set_index("segment").loc[names[::-1]]
    fig, ax = plt.subplots(figsize=(8, 3.9))
    for i, r in enumerate(s.itertuples()):
        ax.plot([r.same_month_lift, r.lift], [i, i], color=GRID, lw=3, zorder=1)
    ax.scatter(s.lift, range(len(s)), s=80, color=GRAY, zorder=2, label="vs. all customers")
    ax.scatter(s.same_month_lift, range(len(s)), s=80, color=BLUE, zorder=2,
               label="vs. customers called in the same months")
    for i, r in enumerate(s.itertuples()):
        ax.text(r.lift + .13, i, f"{r.lift:.1f}x", va="center", color=MUTED)
        ax.text(r.same_month_lift, i + .3, f"{r.same_month_lift:.2f}x", ha="left", va="center", fontweight="bold")
    ax.axvline(1, color=MUTED, lw=1, ls="--")
    ax.set_yticks(range(len(s)), s.index); ax.set_xlim(.6, 6.5); ax.set_ylim(-.5, len(s) - .3)
    ax.set_xlabel("Response rate relative to the average (1 = average)")
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(.4, -.2), ncol=2)
    return _finish(fig, ax, "The age and student advantage mostly disappears within the same months", path)


def call_success(df, path=None):
    c = call_yield(df, 8)
    fig, ax = plt.subplots(figsize=(8, 3.9))
    ax.bar(c.call_number, c.success_rate, width=.6, color=[BLUE if k <= 3 else "#b6d5f8" for k in c.call_number])
    for r in c.itertuples():
        ax.text(r.call_number, r.success_rate + .001, f"{r.success_rate:.1%}", ha="center")
    after = c[c.call_number == 3].iloc[0]
    ax.text(8.4, .05, f"Calls after the third:\n{after.share_of_calls_after:.0%} of all calls,\n"
            f"{after.share_of_subscriptions_after:.0%} of subscriptions", ha="right", va="top")
    ax.set_yticks([]); ax.set_xticks(c.call_number); ax.set_xlabel("Call number within the campaign")
    return _finish(fig, ax, "Each extra call is less likely to succeed", path)


def timeline(df, path=None):
    g = df.groupby(["year", "month"]).subscribed.agg(["size", "mean"]).reset_index()
    g["m"] = g.month.map(MONTHS.index)
    g = g[g["size"] >= 100].sort_values(["year", "m"])   # skips Oct and Dec 2008 (67 and 10 customers)
    fig, ax = plt.subplots(figsize=(8, 3.9))
    for year, color in zip((2008, 2009, 2010), ("#84b9f3", BLUE, "#0e3d7e")):
        s = g[g.year == year]
        ax.plot(s.m, s["mean"], color=color, lw=2, marker="o", ms=6, label=str(year))
        ax.text(s.m.iloc[-1] + .2, s["mean"].iloc[-1], str(year), va="center")
    ax.set_xticks(range(2, 12), [m.title() for m in MONTHS[2:]]); ax.set_xlim(1.7, 12.1)
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0)); ax.set_ylim(0, .7)
    ax.grid(axis="y", color=GRID, lw=.8); ax.set_axisbelow(True)
    ax.legend(frameon=False, ncol=3, loc="upper left", bbox_to_anchor=(0, -.1))
    return _finish(fig, ax, "The same month responds very differently from year to year", path)


ALL = {"1_segment_response_rates": segment_rates, "2_timing_check": timing_check,
       "3_call_success": call_success, "4_response_by_month_and_year": timeline}
