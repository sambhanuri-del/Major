"""Local Plotly charts and the interactive vis-network canvas bundled by PyVis."""
from collections import Counter
from pathlib import Path
import json

import plotly.graph_objects as plot
import pyvis
from pyvis.network import Network
import streamlit as st
from client import state, safe, tone, fetch
from design import svg_src

COLORS = ["#8176ff","#22d5bb","#59abff","#f7b955","#f57294","#a1acc2"]


def gauge(score, title, threshold=32):
    ink,muted,border = ("#152442","#536785","#dce3f0") if state.light else ("#f1f5ff","#a2b1cd","#25334c")
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" font-family="sans-serif" viewBox="0 0 180 112">
    <path d="M12 91A78 78 0 0 1 168 91" stroke="{border}" stroke-width="14" fill="none"/>
    <path d="M12 91A78 78 0 0 1 168 91" pathLength="100" stroke-dasharray="{score} 100"
    stroke="{tone(score,threshold)}" stroke-linecap="round" stroke-width="14" fill="none"/>
    <text x="90" y="77" text-anchor="middle" fill="{ink}" font-size="38" font-weight="700">{score}</text>
    <text x="90" y="104" text-anchor="middle" fill="{muted}" font-size="13">{safe(title)}</text></svg>"""
    st.html(f'<div class="gauge"><img width="100%" alt="{safe(title)} {score}" src="{svg_src(svg)}"></div>')


def show(fig, height=245):
    axes = fig.data[0].type != "pie"
    fig.update_layout(height=height, margin=dict(l=36 if axes else 4,r=15,b=32 if axes else 8,t=12),
        paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter",color="#536785" if state.light else "#a2b1cd",size=12),
        legend=dict(orientation="h",y=1.16),hovermode="closest")
    st.plotly_chart(fig,theme=None,config={"displayModeBar":False,"scrollZoom":False})


def timeline(rows, folder=False, limit=32):
    fig = plot.Figure()
    for i, name in enumerate(["At upload","Saved"] if folder else ["Before review","After review"]):
        fig.add_scatter(name=name, x=[r[0] for r in rows], y=[r[i+1] for r in rows],
            mode="lines+markers",line=dict(width=3,color=COLORS[i]),
            fill=None if folder else "tozeroy",fillcolor=COLORS[i].replace("#8176ff","rgba(129,118,255,.12)").replace("#22d5bb","rgba(34,213,187,.10)"))
    fig.update_yaxes(range=[0,103],dtick=25,gridcolor="rgba(119,137,177,0.18)",zeroline=False)
    fig.update_xaxes(type="category",showgrid=False)
    if folder:
        fig.add_hline(y=limit,line_dash="dot",line_color="#eba534")
    if not rows:
        fig.add_annotation(x=.5,y=.5,xref="paper",yref="paper",text="No disclosures yet",showarrow=False)
    show(fig)


def donut(fields):
    counts = Counter(e["kind"].replace("_"," ").title() for e in fields)
    fig = plot.Figure(plot.Pie(labels=list(counts) or ["Entities"],values=list(counts.values()) or [1],
        hole=.74,textinfo="none",showlegend=bool(fields),marker=dict(colors=COLORS if fields else ["#64769b44"]),
        hoverinfo="label+value" if fields else "skip"))
    fig.add_annotation(x=.5,y=.5,showarrow=False,text=f"<b>{len(fields)}</b><br>Entities",font_size=17)
    show(fig)


def graph(folder=0, mini=False):
    data = fetch(f"folders/{folder}/graph" if folder else "graph")
    st.subheader("Disclosure connections")
    if not data["nodes"]:
        st.caption("No documents to connect yet.")
        return
    st.html('<div class="smallnote"><span style="color:#9885ff">● Person</span>　<span style="color:#579ffc">● Document</span>　<span style="color:#24ceae">● Attribute</span></div>')
    steps = sorted({n["step"] for n in data["nodes"]})
    step = st.select_slider("Timeline", options=steps, value=steps[-1],
            format_func=lambda x:f"Document #{x}",key=f"steps_{folder}_{mini}") if len(steps)>1 else steps[0]
    net = Network()
    palette = dict(person="#9885ff",document="#579ffc",attribute="#24ceae")
    for n in data["nodes"]:
        if n["step"]<=step:
            net.add_node(n["id"], label=n["label"][:42],title=safe(n["label"]),
                         color=palette[n["kind"]],size=13 if n["kind"]=="person" else 9)
    for edge in data["links"]:
        if edge["source"] in net.node_ids and edge["target"] in net.node_ids:
            net.add_edge(edge["source"],edge["target"],title=safe(edge.get("relation","")))
    # Use only bundled JS, never remote CDN links or unescaped script content.
    library = Path(pyvis.__file__).parent/"templates/lib/vis-9.1.2"
    js = (library/"vis-network.min.js").read_text(encoding="utf8")
    css = (library/"vis-network.css").read_text(encoding="utf8")
    payload = json.dumps(dict(nodes=net.nodes,edges=net.edges)).replace("<",r"\u003c")
    height = 230 if mini else 455
    st.iframe(f"""<!doctype html><style>{css}body{{margin:0}}#net{{background:#0b1428;border-radius:12px;height:{height}px}}</style>
    <div id="net"></div><script>{js}</script><script>
    new vis.Network(document.getElementById('net'),{payload},
    {{nodes:{{font:{{color:'#d9e2ff'}}}},edges:{{color:'#6575a0'}},interaction:{{hover:true}},physics:{{stabilization:false}}}});
    </script>""",height=height)
    st.caption("Drag to move nodes. Scroll to zoom." + (" Includes pending uploads." if folder else " Saved disclosures only."))
