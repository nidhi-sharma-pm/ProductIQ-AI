"""Evidence-sized impact/effort matrix, with explicit PM scoring axes."""
from html import escape
import math
import plotly.graph_objects as go
from components.charts import figure_base

COLORS = {'Discovered':'#64748B','Under Review':'#2563EB','Validate Further':'#B45309','Approved for PRD':'#0D9488','Deferred':'#7C3AED'}


def prioritization_matrix(items):
    figure = go.Figure()
    for status, color in COLORS.items():
        selected = [item for item in items if item['status']==status and item['priority_score'] is not None]
        if not selected:
            continue
        figure.add_trace(go.Scatter(x=[item['effort'] for item in selected],y=[item['impact'] for item in selected],mode='markers',name=status,
            marker=dict(size=[min(56,12+5*math.sqrt(item['evidence_count'])) for item in selected],color=color,opacity=.82,line=dict(color='white',width=1.5)),
            customdata=[[escape(item['title']),item['opportunity_id'],item['confidence'],item['evidence_count'],item['priority_score']] for item in selected],
            hovertemplate='<b>%{customdata[0]}</b><br>%{customdata[1]}<br>Effort: %{x}<br>Impact: %{y}<br>Confidence: %{customdata[2]}<br>Supporting source rows: %{customdata[3]:,}<br>Priority score: %{customdata[4]:.2f}<extra>%{fullData.name}</extra>'))
    figure_base(figure)
    figure.update_layout(height=470,showlegend=True,legend=dict(orientation='h',y=-.18),margin=dict(l=25,r=25,t=25,b=75))
    figure.update_xaxes(title='Effort · PM estimate',range=[.5,5.5],tickvals=[1,2,3,4,5])
    figure.update_yaxes(title='Impact · PM estimate',range=[.5,5.5],tickvals=[1,2,3,4,5])
    figure.add_vline(x=3,line_dash='dash',line_color='#CBD5E1')
    figure.add_hline(y=3,line_dash='dash',line_color='#CBD5E1')
    for x,y,text in [(1.5,5.25,'Quick Wins'),(4.5,5.25,'Major Projects'),(1.5,.75,'Fill-ins'),(4.5,.75,'Reconsider')]:
        figure.add_annotation(x=x,y=y,text=text,showarrow=False,font=dict(color='#64748B',size=11),bgcolor='rgba(255,255,255,.8)')
    return figure
