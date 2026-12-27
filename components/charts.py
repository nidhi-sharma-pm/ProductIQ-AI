"""Plotly figures with consistent styling and explicit coverage information."""
from html import escape
from textwrap import wrap
import plotly.graph_objects as go
from utils.theme import NAVY, TEAL, SECONDARY, BORDER, AMBER


def figure_base(figure):
    figure.update_layout(
        font=dict(family="Arial, sans-serif", size=11, color=SECONDARY),
        paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF", height=310,
        margin=dict(l=12, r=18, t=16, b=28), showlegend=False,
        xaxis=dict(showgrid=False, zeroline=False),
        yaxis=dict(gridcolor=BORDER, zeroline=False),
        hoverlabel=dict(bgcolor=NAVY, font_color="#FFFFFF", font_size=12),
    )
    return figure


def monthly_figure(monthly, companies=None):
    if companies is not None:
        figure = go.Figure()
        colors = [TEAL, "#334155", "#2563EB", "#7C3AED"]
        for index, company in enumerate(sorted(companies["company"].unique())):
            group = companies.loc[companies["company"].eq(company)]
            color = colors[index % len(colors)]
            caution = group["coverage"].ne("Within observed span")
            figure.add_trace(go.Scatter(
                x=group["month"], y=group["complaints"], mode="lines+markers",
                name="<br>".join(escape(line) for line in wrap(str(company), 29)),
                line=dict(color=color, width=2.2),
                marker=dict(size=[8 if flag else 5 for flag in caution],
                            color=[AMBER if flag else color for flag in caution],
                            symbol=["diamond" if flag else "circle" for flag in caution]),
                customdata=[[escape(str(company)), coverage] for coverage in group["coverage"]],
                hovertemplate="<b>%{x|%B %Y}</b><br>%{customdata[0]}<br>%{y:,} complaints<br>%{customdata[1]}<extra></extra>",
            ))
        figure_base(figure)
        figure.update_layout(height=335, showlegend=len(figure.data) > 1,
                             margin=dict(l=48, r=15, t=12, b=75),
                             legend=dict(orientation="h", x=0, y=-.24, font=dict(size=10)))
        figure.update_xaxes(tickformat="%b %y", nticks=6)
        figure.update_yaxes(rangemode="tozero", tickformat=",", automargin=True)
        return figure
    figure = go.Figure()
    figure.add_trace(go.Scatter(
        x=monthly["month"], y=monthly["complaints"], mode="lines+markers",
        line=dict(color=TEAL, width=2.5), marker=dict(size=6, color=TEAL),
        customdata=monthly[["coverage"]].values,
        hovertemplate="<b>%{x|%B %Y}</b><br>%{y:,} complaints<br>%{customdata[0]}<extra></extra>", name="Complaints",
    ))
    flagged = monthly.loc[monthly["coverage"].ne("Within observed span")]
    if not flagged.empty:
        figure.add_trace(go.Scatter(
            x=flagged["month"], y=flagged["complaints"], mode="markers",
            marker=dict(color=AMBER, size=9, symbol="diamond", line=dict(color="#FFFFFF", width=1)),
            customdata=flagged[["coverage"]].values,
            hovertemplate="<b>%{x|%B %Y}</b><br>%{y:,} complaints<br>%{customdata[0]}<extra></extra>", name="Coverage caution",
        ))
    figure_base(figure)
    figure.update_layout(margin=dict(l=48, r=18, t=16, b=28))
    figure.update_xaxes(tickformat="%b %y", nticks=6, title=None)
    figure.update_yaxes(title=None, rangemode="tozero", tickformat=",", automargin=True)
    return figure


def issues_figure(issues):
    figure = go.Figure(go.Bar(
        x=issues["complaints"], y=list(range(len(issues))), orientation="h",
        marker=dict(color=TEAL, cornerradius=4), width=.55,
        text=[f"{row.complaints:,} · {row.share:.1f}%" for row in issues.itertuples()], textposition="outside", cliponaxis=False,
        customdata=[[escape(str(row.issue)), row.share] for row in issues.itertuples()],
        hovertemplate="<b>%{customdata[0]}</b><br>%{x:,} complaints<br>%{customdata[1]:.2f}% of selected complaints<extra></extra>",
    ))
    figure_base(figure)
    labels = ["<br>".join(escape(line) for line in wrap(str(value), width=29)) for value in issues["issue"]]
    figure.update_layout(height=335, margin=dict(l=5, r=100, t=8, b=28))
    figure.update_yaxes(tickvals=list(range(len(issues))), ticktext=labels, autorange="reversed", showgrid=False, automargin=True, ticklabelstandoff=7)
    figure.update_xaxes(showgrid=True, gridcolor=BORDER, rangemode="tozero", range=[0, float(issues["complaints"].max()) * 1.22], tickformat="~s", nticks=4)
    return figure


def distribution_figure(distribution, label_column):
    figure = go.Figure(go.Bar(
        x=distribution["complaints"], y=list(range(len(distribution))), orientation="h",
        marker=dict(color=TEAL, cornerradius=4), width=.5,
        text=[f"{row.complaints:,} · {row.share:.1f}%" for row in distribution.itertuples()],
        textposition="outside", cliponaxis=False,
        customdata=[[escape(str(row[label_column])), row["share"]] for _, row in distribution.iterrows()],
        hovertemplate="<b>%{customdata[0]}</b><br>%{x:,} complaints<br>%{customdata[1]:.2f}% of selected complaints<extra></extra>",
    ))
    figure_base(figure)
    figure.update_layout(height=290, margin=dict(l=6, r=110, t=10, b=28))
    labels = ["<br>".join(escape(line) for line in wrap(str(value), 26)) for value in distribution[label_column]]
    figure.update_yaxes(tickvals=list(range(len(distribution))), ticktext=labels, autorange="reversed", showgrid=False, automargin=True, ticklabelstandoff=8)
    if not distribution.empty:
        figure.update_xaxes(range=[0, float(distribution["complaints"].max()) * 1.12], showgrid=True, gridcolor=BORDER, tickformat="~s", nticks=4)
    return figure
