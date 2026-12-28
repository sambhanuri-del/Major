"""Review a single draft with server-side recommendations and verification."""
from base64 import b64encode
from pathlib import Path
import pymupdf
import streamlit as st

from charts import gauge
from client import fetch, go, safe, state, ApiError


# The small browser component only draws positioned controls. Decisions live in Python.
def register_sheet():
    return st.components.v2.component("mosaic_sheet", html='<div id="page"></div>',
    css="""#page{background:white;position:relative;width:100%;overflow:auto}
    .surface{position:relative;color:black;background:white}
    button{position:absolute;padding:0;cursor:pointer;border-radius:2px}
    button:hover,button:focus{outline:2px solid #675aff;z-index:3}
    span{position:absolute;white-space:pre;font:13px monospace}""",
    js="""export default function({data,parentElement,setTriggerValue}){
    const page=parentElement.querySelector('#page');
    const view=document.createElement('div');view.className='surface';
    page.replaceChildren(view);
    view.style.aspectRatio=data.width+'/'+data.height;
    if(data.image){
        const img=document.createElement('img');img.src=data.image;
        img.style.cssText='display:block;width:100%;height:100%';view.append(img);
    }else{
        view.style.minWidth=data.width+'px';
        for(const word of data.words){
            const s=document.createElement('span');s.textContent=word.text;
            s.style.left=word.box[0]/data.width*100+'%';s.style.top=word.box[1]/data.height*100+'%';
            view.append(s);
        }
    }
    for(const field of data.fields)for(const [x,y,r,b] of field.boxes){
        const btn=document.createElement('button');btn.title=field.title;btn.ariaLabel=field.title;
        Object.assign(btn.style,{top:y/data.height*100+'%',left:x/data.width*100+'%',
        width:(r-x)/data.width*100+'%',height:(b-y)/data.height*100+'%',
        background:field.color+(data.focus===field.index?'88':'38'),
        border:'1.5px solid '+field.color});
        btn.onclick=()=>setTriggerValue('pick',field.index);view.append(btn);
    }}""")


def field_color(f, action):
    return "#368afe" if action=="generalise" else "#ec9b08" if f["rarity"] and f["kind"]!="DOB" else "#ee405b"


def viewer(draft, actions, body):
    key = draft["id"]
    path = "drafts/"+key
    pages = draft["analysis"]["pages"]
    fields = draft["analysis"]["findings"]
    mode = st.radio("Document view",["Before","After"],horizontal=True,key="mode"+key,
                    label_visibility="collapsed")
    index = st.selectbox("Page",range(len(pages)),format_func=lambda i:f"{i+1} / {len(pages)}",
                         key="page"+key) if len(pages)>1 else 0
    if mode == "After":
        signature = (key,tuple(actions),body["threshold"],body["include_other_folders"])
        if state.get("preview_id") != signature:
            with st.spinner("Verifying selected values…"):
                state.preview = fetch(path+"/preview",body,binary=True)
                state.preview_id = signature
        ext = Path(draft["filename"]).suffix.lower()
        if ext==".txt":
            st.code(state.preview.decode(),language=None,wrap_lines=True)
        elif ext==".pdf":
            with pymupdf.open(stream=state.preview,filetype="pdf") as doc:
                st.image(doc[index].get_pixmap(matrix=pymupdf.Matrix(1.75,1.75)).tobytes("png"),width="stretch")
        else:
            st.image(state.preview,width="stretch")
        st.success("Selected original values checked. Inspect the result for missed details.")
        return
    page = pages[index]
    image = None
    if page["source"]!="text":
        if state.get("image_id")!=(key,index):
            state.image = b64encode(fetch(f"{path}/page/{index}",binary=True)).decode()
            state.image_id = (key,index)
        image = "data:image/png;base64,"+state.image

    def pick():
        state["focus"+key] = state["sheet"+key].pick

    boxes = [dict(boxes=f["boxes"],index=i,title=f["kind"]+" · "+f["value"],
                  color=field_color(f,actions[i])) for i,f in enumerate(fields) if f["page"]==index]
    sheet = register_sheet()
    sheet(key="sheet"+key,on_pick_change=pick,data=dict(width=page["width"],height=page["height"],
            image=image,words=[] if image else page["words"],fields=boxes,focus=state.get("focus"+key)))
    st.html('<div class="smallnote"><span style="color:#ee6075">● Direct</span>　<span style="color:#ec9b08">● Quasi-identifier</span>　<span style="color:#368afe">● Generalised</span></div>')
    st.caption("Select a highlighted word to bring its finding to the top.")


def change_action(key, i, page):
    state["choices"+key][i] = state[f"{key}_{i}"]
    state["focus"+key] = i
    state["page"+key] = page
    state["mode"+key] = "Before"


def review():
    key = state.get("draft")
    if not key:
        st.subheader("No document in review")
        st.button("Upload document",type="primary",on_click=go,args=("Upload & Analyse",))
        st.button("Browse pending documents",on_click=go,args=("Folders",0))
        return
    path = "drafts/"+key
    draft = fetch(path)
    case = draft["folder"]
    fields = draft["analysis"]["findings"]
    actions = state.setdefault("choices"+key,draft["actions"].copy())
    link = draft["link"]
    st.html(f'<h2>{safe(draft["filename"])}</h2>')
    st.caption(case["name"]+" · "+(f"Linked · {link['confidence']:.0%} confidence" if link["matched"] else link["reason"]))
    left,right = st.columns([1.24,1],gap="medium")
    with right.container(key="panel_simulator"):
        st.subheader("What-if analysis")
        gauge_area = st.container()
        cap = case["threshold"]
        threshold = st.slider("Risk threshold",0,cap,cap,key="limit"+key) if cap else 0
        cross = st.toggle("Include other folders in risk check",key="cross"+key)
        body = dict(actions=actions,threshold=threshold,include_other_folders=cross)
        plan = None
        try:
            plan = fetch(path+"/review",body)
        except ApiError as error:
            st.error(str(error))
        if plan:
            before = plan["before"]
            score = before["cumulative"]["score"]
            with gauge_area:
                g, metrics = st.columns([1,1],vertical_alignment="center")
                with g:
                    gauge(score,"Cumulative risk",threshold)
                metrics.write(f"Document alone **{before['document']['score']}**")
                metrics.write(f"Prior disclosures **{before['previous']['score']}**")
                metrics.write(f"Proposed risk **{plan['after']['score']}**")
            if cross:
                if plan["warnings"]:
                    st.warning(" + ".join([case["name"]]+plan["warnings"])+" may identify the same person. Saved risk stays folder-specific.")
                else:
                    st.caption("No additional name matches found.")
            with st.expander("Why this score?"):
                st.write(before["cumulative"]["explanation"])
                st.write(plan["explanation"])
            if not plan["threshold_met"]:
                st.warning(plan["explanation"])
            elif plan["changed"]:
                st.write(" · ".join(plan["proposed"][i]["action"].title()+" "+fields[i]["kind"]
                                     for i in plan["changed"]))
            else:
                st.caption("Within the selected threshold.")
            st.caption(f"Proposed field utility · {plan['utility']}%")
            if plan["changed"] and st.button("Apply recommendation",icon=":material/check:",type="primary"):
                state["choices"+key] = [item["action"] for item in plan["proposed"]]
                for i in range(len(fields)):
                    state.pop(f"{key}_{i}",None)
                st.rerun()
    with left.container(key="panel_viewer"):
        try:
            viewer(draft,actions,body)
        except ApiError as error:
            st.error(str(error))
    with right.container(key="panel_fields"):
        st.subheader(f"Findings · {len(fields)}")
        if not fields:
            st.caption("No findings detected. Check the document manually.")
        focus = state.get("focus"+key)
        for i in sorted(range(len(fields)),key=lambda n:n!=focus):
            f = fields[i]
            options = ["keep","redact","pseudonymise"]
            if f["kind"] in ("AGE","DOB","PIN","ADDRESS"):
                options.append("generalise")
            name,control = st.columns([1.1,1],vertical_alignment="center")
            color = field_color(f,actions[i])
            name.html(f'<div style="font-size:11px;color:{color}">{safe(f["kind"])} · {f["confidence"]:.0%}</div>')
            if name.button(f["value"],key=f"locate{key}{i}",type="tertiary",help="Locate on page"):
                state["focus"+key]=i
                state["goto_page"]=(key,f["page"])
                st.rerun()
            widget = f"{key}_{i}"
            control.selectbox("Action for "+f["value"],options,index=options.index(actions[i]),
                              format_func=str.title,key=widget,label_visibility="collapsed",
                              on_change=change_action,args=(key,i,f["page"]))
    with right.container(key="panel_release"):
        st.subheader("Record disclosure")
        recipient = st.text_input("Recipient",max_chars=200,key="recipient"+key)
        st.text_input("Purpose",case["purpose"],disabled=True)
        if st.button("Verify & save locally",type="primary",icon=":material/verified_user:",
                     disabled=not recipient.strip() or not plan or score>threshold):
            with st.spinner("Verifying output…"):
                fetch(path+"/share",dict(**body,recipient=recipient.strip(),purpose=case["purpose"]))
            for item in list(state):
                if key in item or item in ("image","preview","draft","image_id","preview_id"):
                    del state[item]
            state.notice="Verified output and report saved locally"
            go("Reports",draft["folder_id"])
            st.rerun()
        st.caption("Creates a ledger entry and report. No file is sent externally.")
