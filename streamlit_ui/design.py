"""The original mosaic shield, colours and typeface, rendered locally."""
from base64 import b64encode
import streamlit as st
from client import ROOT, state, go, safe


def svg_src(svg):
    return "data:image/svg+xml;base64," + b64encode(svg.encode()).decode()


def shield():
    colors = ["#31e7cf","#6291ff","#a78bff","#5b5bef","#52bfff"]
    tiles = ""
    for i in range(30):
        x, y = i%5*40, i//5*40
        tiles += f'<path d="M{x} {y}h39v39Z" fill="{colors[(i*3+1)%5]}"/>'
        tiles += f'<path d="M{x} {y}v39h39Z" fill="{colors[(i+i//5)%5]}" opacity=".85"/>'
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 210">
    <defs><clipPath id="shield"><path d="M100 6 184 37V99Q181 160 100 205Q19 160 16 99V37Z"/></clipPath></defs>
    <g clip-path="url(#shield)">{tiles}</g>
    <path d="M60 102 89 131 144 73" stroke="white" stroke-width="15" stroke-linecap="round" stroke-linejoin="round" fill="none"/></svg>"""
    return svg_src(svg)


def layout():
    theme = "light" if state.light else "dark"
    css = (ROOT/"style.css").read_text(encoding="utf8")
    font = b64encode((ROOT/"Inter.woff2").read_bytes()).decode()
    css = css.replace(":root:has(.theme-light)",":root" if state.light else ".unused-theme")
    st.html("<style>"+css.replace("FONTDATA", font).replace("THEMEMODE", theme)+"</style>")
    with st.sidebar:
        st.html(f'<div class="brand"><img src="{shield()}">Mosaic<span>Guard</span></div><div class="eyebrow">Workspace</div>')
        for page, icon in [("Dashboard","dashboard"),("Upload & Analyse","cloud_upload"),
                           ("Review","find_in_page"),("Mosaic Graph","hub"),("Ledger","menu_book"),
                           ("Reports","description"),("Folders","folder")]:
            st.button(page, icon=f":material/{icon}:", width="stretch", key="nav"+page,
                      type="primary" if state.page==page else "secondary",
                      on_click=go, args=(page, 0 if page=="Folders" else None))
        st.html('<div class="local">● &nbsp; Local only</div>')
        st.caption("Documents stay on this device.")
    with st.container(horizontal=True,vertical_alignment="center",key="topline"):
        with st.container(width="stretch"):
            st.html(f'<div class="top"><strong>{safe(state.page)}</strong><span>● &nbsp; Local workspace</span></div>')
        st.button(" ",icon=":material/dark_mode:" if state.light else ":material/light_mode:",
                  help="Toggle theme",key="theme",on_click=switch_theme)


def switch_theme():
    state.light = not state.light


def hero():
    with st.container(key="hero"):
        st.html(f"""<img class="art" src="{shield()}"><div class="intro"><div class="eyebrow">Privacy workspace</div>
        <div class="headline">Share documents. <span>Not identities.</span></div>
        <div class="description">Detect sensitive details and see how shared documents connect.</div></div>""")
        with st.container(horizontal=True):
            st.button("Upload document", type="primary", icon=":material/upload:",on_click=go,args=("Upload & Analyse",))
            st.button("Folders",icon=":material/folder:",on_click=go,args=("Folders",0))
