"""MosaicGuard Streamlit entry point."""
from pathlib import Path
import streamlit as st

st.set_page_config(page_title="MosaicGuard · Privacy workspace",layout="wide",
                   initial_sidebar_state="auto")
from client import ApiError, download, fetch, folder_select, go, safe, stamp, state, tone
from design import hero, layout, svg_src
from charts import donut, graph, gauge, timeline
from review import review


def cards(folders):
    for start in range(0,len(folders),3):
        for col,f in zip(st.columns(3),folders[start:start+3]):
            with col.container(key=f"panel_folder{f['id']}"):
                st.html(f"""<div class="top"><strong>{safe(f['name'])}</strong>
                <span style="color:{tone(f['risk'],f['threshold'])}">{f['risk']} / 100</span></div>""")
                st.caption(f"{f['recipient_type']} · {len(f['documents'])} documents · Limit {f['threshold']}")
                st.progress(f["risk"])
                st.button("Open folder",key=f"open{f['id']}",icon=":material/folder_open:",on_click=go,args=("Folders",f["id"]))


def dashboard(folders):
    hero()
    cards(folders)
    ledger = fetch("ledger")
    fields = [e for s in ledger.values() for e in s["entities"]]
    high = {e["person_id"] for s in ledger.values() if (s["risk_after"] or 0)>=70
            for e in s["entities"] if e["person_id"]}
    stats = [
        ("Documents shared",len(ledger),"#9487ff","M5 2h9l5 5v15H5z M14 2v6h5 M9 12h6 M9 16h6"),
        ("Entities detected",len(fields),"#59abff","M8 3H3v5 M16 3h5v5 M3 16v5h5 M16 21h5v-5 M8 14q4 5 8 0 M9 9v1 M15 9v1"),
        ("High-risk people",len(high),"#f7b955","M12 2l9 4v6q-1 6-9 10Q4 18 3 12V6z M12 8v5 M12 16v1"),
        ("Redactions applied",sum(e["action"]=="redact" for e in fields),"#22d5bb","M2 2l20 20 M3 8l-2 4q6 10 16 6 M8 5q10-2 15 7l-3 4 M9 9q-2 6 6 6")]
    for col,(title,total,color,path) in zip(st.columns(4),stats):
        icon = svg_src(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{path}" stroke="{color}" stroke-width="1.8" stroke-linecap="round" fill="none"/></svg>')
        col.html(f"""<div class="stat"><img src="{icon}" style="background:{color}22;width:42px;padding:10px;border-radius:12px">
        <div><span>{title}</span><b>{total}</b></div></div>""")
    left,right = st.columns([1.45,1])
    with left.container(key="panel_risk"):
        st.subheader("Risk over time")
        timeline([("#"+k,v["risk_before"],v["risk_after"]) for k,v in list(ledger.items())[-12:]])
    with right.container(key="panel_donut"):
        st.subheader("Entity types")
        donut(fields)
    with st.container(key="panel_activity"):
        st.subheader("Recent activity")
        events = [e for e in fetch("audit") if e["folder_id"] and e["action"] not in ("ledger_read","audit_read")]
        if not events:
            st.caption("No activity yet.")
        for e in reversed(events[-5:]):
            label = e["action"].replace("_"," ").title()
            number = "#"+str(e["disclosure_id"]) if e["disclosure_id"] else ""
            st.html(f'<div class="event"><span>{safe(label)} {number}</span><time>{stamp(e["timestamp"])}</time></div>')


def create_folder():
    if not state.new_name.strip() or not state.new_purpose.strip() or not state.new_type:
        state.notice = "Enter the name, purpose and recipient type."
        return
    try:
        result = fetch("folders",dict(name=state.new_name,purpose=state.new_purpose,
                                     recipient_type=state.new_type,threshold=state.new_limit))
        go("Folders",result["id"])
        state.notice="Folder created"
    except ApiError as error:
        state.notice=str(error)


def folder_page(folders):
    folder = next((f for f in folders if f["id"]==state.folder),None)
    if not folder:
        st.subheader("Purpose folders")
        with st.expander("New folder",expanded=not folders,icon=":material/create_new_folder:"):
            with st.form("create"):
                st.text_input("Folder name",max_chars=100,key="new_name")
                st.text_input("Sharing purpose",max_chars=500,key="new_purpose")
                st.selectbox("Recipient type",["Insurer","Employer","Bank","Public Portal","Court","Other"],index=None,key="new_type")
                st.slider("Risk threshold",0,100,32,key="new_limit")
                st.form_submit_button("Create folder",type="primary",on_click=create_folder)
        cards(folders)
        return
    fid = folder["id"]
    with st.container(horizontal=True):
        st.button("All folders",icon=":material/arrow_back:",on_click=go,args=("Folders",0))
        download(f"folders/{fid}/report",f"folder-{fid}.pdf","Folder report",f"folder{fid}")
        st.button("Add document",type="primary",icon=":material/add:",on_click=go,args=("Upload & Analyse",fid))
    with st.container(key="panel_info"):
        info,meter = st.columns([3,1],vertical_alignment="center")
        info.html("<h2>"+safe(folder["name"])+"</h2>")
        info.text(folder["purpose"])
        info.caption(f"{folder['recipient_type']} · Created {stamp(folder['created_at'])} · Limit {folder['threshold']}")
        with meter:
            gauge(folder["risk"],"Saved risk",folder["threshold"])
    left,right = st.columns([1.35,1])
    with left.container(key="panel_timeline"):
        st.subheader("Folder risk timeline")
        st.caption("Upload estimates include earlier files. Saved risk tracks the highest cumulative exposure for one person.")
        timeline([(f"Doc {i}",d["upload"],d["saved"]) for i,d in enumerate(folder["documents"],1)],
                 True,folder["threshold"])
    with right.container(key="panel_graph"):
        graph(fid,True)
    with st.container(key="panel_documents"):
        st.subheader("Documents")
        if not folder["documents"]:
            st.caption("Add a document to begin.")
        for d in folder["documents"]:
            title,score,action = st.columns([2,1.5,1],vertical_alignment="center")
            title.text(d["filename"])
            title.caption(stamp(d["created_at"]))
            score.caption(f"At upload {d['upload']} · Saved {d['saved'] if d['saved'] is not None else 'Pending'}")
            if d["draft"]:
                action.button("Review",key=d["draft"],on_click=go,args=("Review",fid,d["draft"]))
            else:
                with action:
                    output(d["disclosure_id"],d["filename"])


def upload(folders):
    with st.container(key="panel_upload"):
        st.subheader("Analyse a document")
        st.caption("Review one person at a time. Uploading does not create a disclosure.")
        fid = folder_select(folders,True)
        if not fid:
            st.button("Manage folders",on_click=go,args=("Folders",0))
        subjects = {"":"Match by name automatically"}
        if fid:
            for row in fetch("ledger",params={"folder_id":fid}).values():
                for e in row["entities"]:
                    pid = e["person_id"]
                    if pid:
                        subjects.setdefault(pid,row["filename"]+" · "+pid[:6])
                        if e["kind"]=="PERSON":
                            subjects[pid]=e["value"]+" · "+pid[:6]
        person = st.selectbox("Subject for this upload",list(subjects),format_func=subjects.get,
                              key=f"subject{fid}",disabled=not fid)
        file = st.file_uploader("PDF, PNG, JPG or TXT · Up to 10 MB by default",
                                type=["pdf","png","jpg","jpeg","txt"],key=f"file{fid}",disabled=not fid)
        if st.button("Analyse document",icon=":material/document_scanner:",type="primary",disabled=not file or not fid):
            progress = st.progress(5,"Uploading document")
            progress.progress(30,"Extracting · Detecting · Linking · Scoring · Recommending")
            draft = fetch(f"folders/{fid}/documents",files={"file":(file.name,file.getvalue(),file.type)},
                          params={"person_id":person} if person else None)
            progress.progress(100,"Analysis complete")
            go("Review",fid,draft["id"])
            state.notice="Analysis complete"
            st.rerun()


def output(number,filename):
    ext = Path(filename).suffix.lower()
    if ext in (".jpg",".jpeg"):
        ext=".png"
    download(f"ledger/{number}/output",f"mosaic-output-{number}{ext}","Output",f"out{number}")


def records(folders,reports):
    fid = folder_select(folders)
    rows = fetch("ledger",params={"folder_id":fid} if fid else None)
    with st.container(key="panel_records"):
        st.subheader("Disclosure reports" if reports else "Disclosure history")
        if reports:
            st.caption("PDF reports include field decisions, output SHA-256 and a DPDP / GDPR review checklist.")
        query = st.text_input("Search records",placeholder="Search file, recipient, date…").strip().casefold()
        found = False
        for number,s in reversed(list(rows.items())):
            if query not in " ".join([number,s["filename"],s["recipient"],s["purpose"],stamp(s["shared_at"])]).casefold():
                continue
            found = True
            name,recipient,risk,download_col=st.columns([2,1.3,1,1],vertical_alignment="center")
            with name.expander(f"#{number} · {s['filename']}"):
                st.text(s["purpose"])
                for e in s["entities"]:
                    st.caption(f"{e['kind']} · {e['action']}")
                st.code(s["output_sha256"],wrap_lines=True)
            recipient.text(s["recipient"])
            recipient.caption(stamp(s["shared_at"]))
            risk.write(f"{s['risk_before']} → **{s['risk_after']}**")
            risk.caption("Checked" if s["verified"] else "Unverified")
            with download_col:
                if reports:
                    download(f"ledger/{number}/report",f"mosaic-report-{number}.pdf","PDF report",f"report{number}")
                else:
                    output(number,s["filename"])
        if not found:
            st.caption("No matching disclosures.")


state.setdefault("page","Dashboard")
state.setdefault("light",False)
state.setdefault("folder",0)
if "goto_page" in state:
    key,number=state.pop("goto_page")
    state["page"+key]=number
    state["mode"+key]="Before"
layout()
if "notice" in state:
    st.toast(state.pop("notice"))
try:
    folders = fetch("folders")
    if state.page=="Dashboard":
        dashboard(folders)
    elif state.page=="Folders":
        folder_page(folders)
    elif state.page=="Upload & Analyse":
        upload(folders)
    elif state.page=="Review":
        review()
    elif state.page=="Mosaic Graph":
        graph(folder_select(folders))
    else:
        records(folders,state.page=="Reports")
except ApiError as error:
    st.error(str(error))
    st.button("Retry")
st.caption("Risk scores are estimates from a synthetic population. They cannot guarantee anonymity.")
