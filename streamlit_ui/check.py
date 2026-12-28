"""Integration smoke test. Launches a temporary API with no access to the live ledger."""
import os
import socket
import subprocess
import tempfile
import time
from pathlib import Path

import requests
from streamlit.testing.v1 import AppTest
from launch import BACKEND, UI, PYTHON


def run(url):
    os.environ["MOSAIC_API"]=url
    api=url+"/api/"
    test=AppTest.from_file(str(UI/"app.py"),default_timeout=90)
    def check():
        test.run()
        assert not test.exception, [e.message for e in test.exception]
        assert not test.error, [e.value for e in test.error]
        print(test.session_state["page"],"OK",flush=True)
    def press(name):
        next(b for b in test.button if b.label==name).click()
        check()
    check()
    press("Folders")
    test.text_input[0].set_value("Health Insurance")
    test.text_input[1].set_value("Claim")
    test.selectbox[0].select("Insurer")
    press("Create folder")
    for path in sorted((UI.parent/"Sample-uploads").glob("*")):
        press("Folders")
        press("Open folder")
        press("Add document")
        test.file_uploader[0].upload(path.name,path.read_bytes(),"image/png" if path.suffix==".png" else "application/pdf")
        check()
        press("Analyse document")
        if path.suffix==".png":
            test.selectbox(key=test.session_state["draft"]+"_1").select("redact")
            check()
            assert not any(b.label=="Apply recommendation" for b in test.button)
            test.selectbox(key=test.session_state["draft"]+"_1").select("keep")
            check()
        test.toggle[0].set_value(True)
        check()
        if any(b.label=="Apply recommendation" for b in test.button):
            press("Apply recommendation")
        test.radio[0].set_value("After")
        check()
        test.text_input[0].set_value("Reviewer")
        check()
        press("Verify & save locally")
        assert test.session_state["page"]=="Reports"
    press("Ledger")
    press("Mosaic Graph")
    press("Dashboard")
    press("Folders")
    press("Open folder")
    rows=requests.get(api+"folders/1/risk-timeline").json()
    assert [r["upload"] for r in rows]==[25,55,92]
    assert [r["saved"] for r in rows]==[25,32,32]
    print("All checks passed")


if __name__=="__main__":
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=str(sock.getsockname()[1])
    with tempfile.TemporaryDirectory() as tmp:
        url="http://127.0.0.1:"+port
        code = """
import threading,sys,uvicorn,time,os
from pathlib import Path
server=uvicorn.Server(uvicorn.Config("app.main:app",port=int(sys.argv[1]),log_level="warning"))
def stop():
    while not (Path(os.environ["MOSAIC_DATA_DIR"])/"stop").exists():
        time.sleep(.3)
    server.should_exit=True
threading.Thread(target=stop,daemon=True).start()
server.run()
"""
        server=subprocess.Popen([str(PYTHON),"-c",code,port],
            cwd=BACKEND,env={**os.environ,"MOSAIC_DATA_DIR":tmp,"MOSAIC_SEED":"42","MOSAIC_POPULATION_SIZE":"20000"})
        try:
            for _ in range(90):
                if server.poll() is not None:
                    raise RuntimeError("Test API failed")
                try:
                    if requests.get(url+"/health",timeout=2).ok:
                        break
                except requests.RequestException:
                    time.sleep(1)
            else:
                raise RuntimeError("Test API timeout")
            run(url)
        finally:
            (Path(tmp)/"stop").touch()
            server.wait(timeout=90)
