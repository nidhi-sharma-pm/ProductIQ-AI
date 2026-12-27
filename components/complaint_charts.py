"""CFPB investigation figures; reuses Overview styling, with local map geometry."""
from html import escape
import json
from pathlib import Path
from textwrap import wrap
import plotly.graph_objects as go
from components.charts import figure_base
from utils.theme import TEAL, AMBER, BORDER

COLORS = [TEAL, "#334155", "#2563EB", "#A16207", "#7C3AED"]
DASHES = ["solid", "dash", "dot", "dashdot", "longdash"]
SCALE = [[0, "#F1F8F6"], [.3, "#B7DDD4"], [.65, "#58A999"], [1, "#0F766E"]]


def label_lines(value, width=34):
    return "<br>".join(escape(line) for line in wrap(str(value), width, break_long_words=False))


def ranked_bar(distribution, column, height=None):
    figure = go.Figure(go.Bar(
        x=distribution.complaints, y=list(range(len(distribution))), orientation="h", width=.6,
        marker=dict(color=TEAL, cornerradius=3),
        text=[f"{row.complaints:,} · {row.share:.1f}%" for row in distribution.itertuples()],
        textposition="outside", cliponaxis=False,
        customdata=[[escape(str(row[column])), row["share"]] for _, row in distribution.iterrows()],
        hovertemplate="<b>%{customdata[0]}</b><br>%{x:,} complaints<br>%{customdata[1]:.2f}%<extra></extra>",
    ))
    figure_base(figure)
    figure.update_layout(height=height or max(340, len(distribution) * 46 + 80), margin=dict(l=5, r=110, t=12, b=30))
    figure.update_yaxes(tickvals=list(range(len(distribution))), ticktext=[label_lines(value) for value in distribution[column]],
                       autorange="reversed", automargin=True, showgrid=False, ticklabelstandoff=8)
    maximum = float(distribution.complaints.max()) if not distribution.empty else 1
    figure.update_xaxes(range=[0, max(1, maximum) * 1.14], showgrid=True, gridcolor=BORDER, tickformat="~s")
    return figure


def trend_figure(trends, percentage=False):
    figure = go.Figure()
    for index, issue in enumerate(trends.issue.unique()):
        group = trends.loc[trends.issue.eq(issue)]
        caution = group.coverage.ne("Within observed span")
        figure.add_trace(go.Scatter(
            x=group.month, y=group["share" if percentage else "complaints"], mode="lines+markers",
            name=label_lines(issue, 42), line=dict(color=COLORS[index % len(COLORS)], width=2.2, dash=DASHES[index % len(DASHES)]),
            marker=dict(size=[8 if value else 5 for value in caution], symbol=["diamond" if value else "circle" for value in caution],
                        color=[AMBER if value else COLORS[index % len(COLORS)] for value in caution]),
            customdata=[[escape(str(issue)), row.complaints, row.share, row.coverage] for row in group.itertuples()],
            hovertemplate="<b>%{x|%B %Y}</b><br>%{customdata[0]}<br>%{customdata[1]:,} complaints<br>%{customdata[2]:.2f}% of selected monthly complaints<br>%{customdata[3]}<extra></extra>",
        ))
    figure_base(figure)
    figure.update_layout(height=430, showlegend=True, margin=dict(l=48, r=20, t=15, b=125),
                         legend=dict(orientation="h", x=0, y=-.22, font=dict(size=10)))
    figure.update_xaxes(tickformat="%b %y", nticks=7)
    figure.update_yaxes(rangemode="tozero", ticksuffix="%" if percentage else "", title="Monthly share" if percentage else "Complaints", automargin=True)
    return figure


def grouped_issue_figure(counts, percentages, labels, percent=True):
    figure = go.Figure()
    for index, company in enumerate(counts.columns):
        figure.add_trace(go.Bar(
            y=list(range(len(labels))), x=(percentages if percent else counts).loc[labels, company], orientation="h",
            name=label_lines(company, 30), marker_color=COLORS[index % len(COLORS)],
            customdata=[[escape(str(issue)), escape(str(company)), int(counts.loc[issue, company]), float(percentages.loc[issue, company])] for issue in labels],
            hovertemplate="<b>%{customdata[0]}</b><br>%{customdata[1]}<br>%{customdata[2]:,} complaints<br>%{customdata[3]:.2f}% of this company's complaints<extra></extra>",
        ))
    figure_base(figure)
    figure.update_layout(height=max(400, len(labels) * 54 + 110), barmode="group", showlegend=True,
                         margin=dict(l=8, r=20, t=10, b=90), legend=dict(orientation="h", y=-.15, font=dict(size=10)))
    figure.update_yaxes(tickvals=list(range(len(labels))), ticktext=[label_lines(issue) for issue in labels], autorange="reversed", automargin=True, showgrid=False)
    figure.update_xaxes(ticksuffix="%" if percent else "", showgrid=True, gridcolor=BORDER, rangemode="tozero")
    return figure


def concentration_heatmap(percentages):
    figure = go.Figure(go.Heatmap(
        z=percentages.values, x=[label_lines(value, 26) for value in percentages.columns],
        y=[label_lines(value, 48) for value in percentages.index], colorscale=SCALE, zmin=0,
        text=[[f"{value:.1f}%" for value in row] for row in percentages.values], texttemplate="%{text}",
        colorbar=dict(title="% of company", ticksuffix="%"),
        hovertemplate="%{y}<br>%{x}<br>%{z:.2f}% of company's selected complaints<extra></extra>",
    ))
    figure_base(figure)
    figure.update_layout(height=max(400, len(percentages) * 38 + 100), margin=dict(l=10, r=70, t=10, b=65))
    figure.update_yaxes(autorange="reversed", automargin=True, showgrid=False)
    return figure


def local_basemap():
    path = Path(__file__).resolve().parents[1] / "assets/us_states.geojson"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def state_map(mapped, geometry):
    names = {feature["id"]: feature["properties"]["name"] for feature in geometry["features"]}
    figure = go.Figure(go.Choroplethmap(
        geojson=geometry, featureidkey="id", locations=mapped.state, z=mapped.complaints,
        colorscale=SCALE, marker_line_width=.7, marker_line_color="#FFFFFF",
        colorbar=dict(title="Complaints", thickness=12),
        customdata=[[names.get(row.state, row.state), row.share] for row in mapped.itertuples()],
        hovertemplate="<b>%{customdata[0]} (%{location})</b><br>%{z:,} complaints<br>%{customdata[1]:.2f}% of all selected complaints<extra></extra>",
    ))
    # White background uses no external map tiles, access token, or API.
    figure.update_layout(map=dict(style="white-bg", center=dict(lat=38, lon=-97), zoom=2.3),
                         height=400, margin=dict(l=0, r=0, t=0, b=0), font=dict(family="Arial", size=11))
    return figure
