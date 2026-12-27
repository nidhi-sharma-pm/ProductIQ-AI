"""Training-example plots; deliberately never label counts as complaints."""
from html import escape
from textwrap import wrap
import plotly.graph_objects as go
from components.charts import figure_base
from utils.theme import TEAL, BORDER


def examples_bar(distribution, column):
    figure = go.Figure(go.Bar(x=distribution.examples, y=list(range(len(distribution))), orientation="h",
        marker=dict(color=TEAL, cornerradius=3), text=[f"{row.examples:,} · {row.share:.1f}%" for row in distribution.itertuples()],
        textposition="outside", cliponaxis=False,
        customdata=[[escape(str(row[column])), row["share"]] for _, row in distribution.iterrows()],
        hovertemplate="<b>%{customdata[0]}</b><br>%{x:,} training examples<br>%{customdata[1]:.2f}% of filtered examples<extra></extra>"))
    figure_base(figure)
    figure.update_layout(height=max(330, len(distribution) * 38 + 70), margin=dict(l=8, r=105, t=10, b=25))
    figure.update_yaxes(tickvals=list(range(len(distribution))), ticktext=["<br>".join(escape(line) for line in wrap(str(value), 33)) for value in distribution[column]], autorange="reversed", automargin=True, showgrid=False)
    maximum = float(distribution.examples.max()) if len(distribution) else 1
    figure.update_xaxes(range=[0, max(1, maximum) * 1.13], showgrid=True, gridcolor=BORDER, tickformat="~s")
    return figure


def pattern_bar(table):
    table = table.head(12)
    figure = go.Figure(go.Bar(x=table.Occurrences, y=table.Term, orientation="h", marker_color=TEAL,
                             hovertemplate="%{y}<br>%{x:,} occurrences in supplied queries<extra></extra>"))
    figure_base(figure)
    figure.update_layout(height=350, margin=dict(l=5, r=12, t=10, b=25))
    figure.update_yaxes(autorange="reversed", automargin=True, showgrid=False)
    return figure
