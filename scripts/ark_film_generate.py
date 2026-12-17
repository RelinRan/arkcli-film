#!/usr/bin/env python3
"""Forward native Ark image/video JSON bodies; default mode is offline preview."""
import argparse, base64, hashlib, importlib.util, json, os, re, shutil, subprocess, sys, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path

CREATE={"image":"arkruntime.generate_images","video":"arkruntime.create_content_generation_task"}
QUERY="arkruntime.get_content_generation_task"
STATE_START="<!-- ARKCLI_EXECUTION_STATE:START -->"
STATE_END="<!-- ARKCLI_EXECUTION_STATE:END -->"

def load_execution(markdown, legacy_path):
    text=markdown.read_text(encoding="utf-8")
    start_count=text.count(STATE_START); end_count=text.count(STATE_END)
    if start_count != end_count or start_count > 1:
        raise ValueError(f"Duplicate or unbalanced execution-state markers in {markdown}")
    pattern=re.compile(re.escape(STATE_START)+r"\s*```json\s*(.*?)\s*```\s*"+re.escape(STATE_END),re.S)
    match=pattern.search(text)
    if start_count and not match:
        raise ValueError(f"Malformed execution-state block in {markdown}")
    current=json.loads(match.group(1)) if match else None
    if current is not None and (not isinstance(current,dict) or not isinstance(current.get("status"),str)):
        raise ValueError(f"Invalid current execution state in {markdown}")
    legacy=json.loads(legacy_path.read_text(encoding="utf-8")) if legacy_path.exists() else None
    if legacy is not None and current is not None and legacy != current:
        raise ValueError(f"Conflicting legacy and Markdown execution records; resolve manually: {legacy_path}")
    return text,pattern,current or legacy

def save_execution(markdown, legacy_path, text, pattern, state):
    latest=markdown.read_text(encoding="utf-8")
    if latest.count(STATE_START) != latest.count(STATE_END) or latest.count(STATE_START) > 1:
        raise ValueError(f"Duplicate or unbalanced execution-state markers in {markdown}")
    match=pattern.search(latest)
    if latest.count(STATE_START) and not match:
        raise ValueError(f"Malformed execution-state block in {markdown}")
    block=STATE_START+"\n```json\n"+json.dumps(state,ensure_ascii=False,indent=2)+"\n```\n"+STATE_END
    updated=pattern.sub(lambda _:block,latest,count=1) if match else latest.rstrip()+"\n\n## Ark \u6267\u884c\u72b6\u6001\n\n"+block+"\n"
    temp=markdown.with_name(markdown.name+".tmp")
    with temp.open("w",encoding="utf-8",newline="") as f: f.write(updated)
    os.replace(str(temp),str(markdown))
    if legacy_path.exists(): legacy_path.unlink()
    return updated,pattern

def walk(value):
    if isinstance(value,dict):
        yield value
        for v in value.values(): yield from walk(v)
    elif isinstance(value,list):
        for v in value: yield from walk(v)

def first_value(obj,key):
    for item in walk(obj):
        if key in item and item[key] is not None: return item[key]
    return None

def invoke(action, body, env):
    raw=json.dumps(body,ensure_ascii=False,separators=(",",":"))
    try:
        p=subprocess.run([shutil.which("arkcli.cmd") or shutil.which("arkcli") or "arkcli","api",action,"--params",raw,"--format","json"],
                         capture_output=True,text=True,encoding="utf-8",
                         errors="replace",env=env,check=False)
    except OSError as e: raise RuntimeError(f"arkcli start failed: {e}")
    try: data=json.loads(p.stdout)
    except Exception: data=None
    if p.returncode: raise RuntimeError(f"{action} exit={p.returncode}; stdout={p.stdout}; stderr={p.stderr}")
    if data is None: raise RuntimeError(f"{action} returned non-JSON output: {p.stdout}")
    return data, p.stdout, p.stderr

def download(url, dest):
    if not isinstance(url,str) or not url.startswith("https://"):
        raise RuntimeError("refusing non-HTTPS or missing output URL")
    dest.parent.mkdir(parents=True,exist_ok=True)
    req=urllib.request.Request(url,method="GET")
    with urllib.request.urlopen(req,timeout=120) as response:
        payload=response.read()
        ctype=response.headers.get("Content-Type","")
    dest.write_bytes(payload)
    return ctype, len(payload)

def save_image_outputs(data, stem, folder, requested_format):
    saved=[]
    outputs=first_value(data,"data")
    if not isinstance(outputs,list):
        return saved
    for obj in outputs:
        if not isinstance(obj,dict): continue
        raw=obj.get("b64_json")
        url=obj.get("url")
        if not isinstance(raw,str) and not (isinstance(url,str) and url.startswith("https://")):
            continue
        ext=str(obj.get("output_format") or requested_format or "png").lower()
        ext="jpg" if ext=="jpeg" else ext
        dest=folder/(stem+("." if not saved else f"-{len(saved)+1:02d}.")+ext)
        if isinstance(raw,str): dest.write_bytes(base64.b64decode(raw,validate=True))
        else: download(url,dest)
        saved.append(str(dest))
    return saved

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("request_json",type=Path)
    ap.add_argument("--kind",choices=("image","video"),required=True)
    ap.add_argument("--project-root",type=Path)
    ap.add_argument("--record-md",type=Path,help="corresponding prompt/request/response Markdown (required when not adjacent to the JSON)")
    ap.add_argument("--confirm",action="store_true",
                    help="authorize this specific remote generation and its polling/download")
    a=ap.parse_args()
    f=a.request_json.resolve()
    try:
        raw=f.read_bytes(); body=json.loads(raw.decode("utf-8-sig"))
    except Exception as e: ap.error(f"cannot read valid UTF-8 JSON: {e}")
    if not isinstance(body,dict) or not body: ap.error("request must be a non-empty JSON object")
    if not isinstance(body.get("model"),str) or not body["model"].strip(): ap.error("request must contain exact callable model ID")
    action=CREATE[a.kind];digest=hashlib.sha256(raw).hexdigest()
    print(f"kind={a.kind} action={action} model={body['model']}")
    print(f"request={f} sha256={digest}")
    if not a.confirm:
        print("OFFLINE PREVIEW ONLY; no Ark CLI/API call or output download made.")
        return 0
    if a.kind=="video" and body.get("return_last_frame") is True and importlib.util.find_spec("PIL") is None:
        ap.error("Pillow is required to save the returned JPEG tail frame as a real PNG; install it before submitting.")
    if shutil.which("arkcli") is None: ap.error("arkcli was not found on PATH")
    env=os.environ.copy()
    env.update(ARKCLI_NO_UPDATE_NOTIFIER="1",ARKCLI_CALLER_TYPE="ai_agent",
               ARKCLI_CALLER_NAME="codex",ARKCLI_SKILL_NAME="arkcli-film")
    markdown=(a.record_md.resolve() if a.record_md else f.with_suffix(".md"))
    if not markdown.is_file():
        ap.error(f"Matching Markdown record is required for execution state: {markdown}")
    legacy_path=f.with_name(f.stem+".execution.json")
    try:
        markdown_text,state_pattern,ledger=load_execution(markdown,legacy_path)
    except Exception as e:
        ap.error(f"Cannot safely read execution record in {markdown}: {e}")
    previous=ledger
    if previous:
        prior_status=previous.get("status")
        prior_digest=previous.get("request_sha256")
        if prior_status in ("submitting","submitted","unknown_or_running"):
            ap.error(f"Prior task may still be active ({prior_status}); inspect and resolve it before submitting again: {markdown}")
    if previous and prior_digest == digest:
        ap.error("Request JSON is unchanged from the current record. Update its prompt/request and replace the Markdown contents before regenerating.")
    state={"request_sha256":digest,"status":"submitting"}
    try: markdown_text,state_pattern=save_execution(markdown,legacy_path,markdown_text,state_pattern,state)
    except Exception as e: ap.error(f"Cannot safely update execution state: {e}")
    response={"timestamp_utc":datetime.now(timezone.utc).isoformat(),
              "kind":a.kind,"action":action,"model":body["model"],
              "request_file":f.name,"request_sha256":digest}
    try:
        data,out,err=invoke(action,body,env)
        response.update(submit_response=data,stdout=out,stderr=err)
        project=(a.project_root.resolve() if a.project_root else
                 (f.parent.parent if f.parent.name.lower() in ("视频","video") else f.parent))
        saved=[]
        if a.kind=="image":
            saved=save_image_outputs(data,f.stem,f.parent,body.get("output_format","png"))
            if not saved:
                response["asset_note"]="No recognized image data[].url/b64_json found; inspect raw response."
                raise RuntimeError(response["asset_note"])
        else:
            task_id=first_value(data,"id")
            if not task_id:
                state.update(status="unknown_or_running", error="submission response has no task id")
                markdown_text,state_pattern=save_execution(markdown,legacy_path,markdown_text,state_pattern,state)
                raise RuntimeError("submission response has no task id; inspect the Ark task list before resubmitting")
            response["task_id"]=task_id
            state.update(task_id=task_id,status="submitted")
            markdown_text,state_pattern=save_execution(markdown,legacy_path,markdown_text,state_pattern,state)
            deadline=time.monotonic()+1800
            current=None
            while time.monotonic()<deadline:
                current,_,_=invoke(QUERY,{"id":task_id},env)
                status=first_value(current,"status")
                if status in ("succeeded","failed","cancelled"): break
                time.sleep(15)
            if current is None or first_value(current,"status") not in ("succeeded","failed","cancelled"):
                response["task_status"]="unknown_or_running"
                state.update(status="unknown_or_running")
                markdown_text,state_pattern=save_execution(markdown,legacy_path,markdown_text,state_pattern,state)
                response["task_query"]=current
                raise RuntimeError(f"task {task_id} still unresolved; query this ID later, do not resubmit")
            response["task_query"]=current
            status=first_value(current,"status")
            response["task_status"]=status
            if status!="succeeded":
                state.update(status=status)
                markdown_text,state_pattern=save_execution(markdown,legacy_path,markdown_text,state_pattern,state)
                raise RuntimeError(f"video task ended with status {status}; no retry submitted")
            video=first_value(current,"video_url")
            tail=first_value(current,"last_frame_url")
            if not video: raise RuntimeError("Task succeeded but no video_url was returned.")
            if body.get("return_last_frame") is True and not tail:
                raise RuntimeError("Task succeeded but return_last_frame was requested and no last_frame_url was returned.")
            video_dir=(project/"video" if a.project_root else f.parent)
            dest=video_dir/(f.stem+".mp4")
            download(video,dest);saved.append(str(dest))
            if tail and body.get("return_last_frame") is True:
                reference_root=project/"参考图"
                if not reference_root.exists() and (project/"reference-images").exists():
                    reference_root=project/"reference-images"
                relay=reference_root/"relay"
                jpg=relay/(f.stem+"-L-source.jpg")
                download(tail,jpg)
                try:
                    from PIL import Image
                    png=relay/(f.stem+"-L.png")
                    with Image.open(jpg) as im: im.convert("RGB").save(png,format="PNG")
                    jpg.unlink()
                    saved.append(str(png))
                except ImportError:
                    response["asset_note"]="尾帧已从接口返回JPEG；Pillow不可用，保留*-L-source.jpg，未冒充PNG。"
                    saved.append(str(jpg))
            if not saved: response["asset_note"]="Task succeeded, but no downloadable video_url/last_frame_url was recognized."
        response["saved_files"]=saved
        response["exit_code"]=0
        state.update(status="completed")
        markdown_text,state_pattern=save_execution(markdown,legacy_path,markdown_text,state_pattern,state)
    except Exception as e:
        response["error"]=str(e);response["exit_code"]=1
        if state.get("status") in ("submitted","unknown_or_running"):
            state.update(error=str(e))
        elif a.kind=="video" and state.get("status")=="submitting":
            state.update(status="unknown_or_running",error=str(e))
        else:
            state.update(status="failed",error=str(e))
        try: markdown_text,state_pattern=save_execution(markdown,legacy_path,markdown_text,state_pattern,state)
        except Exception as save_error: print(f"execution_state_write_error={save_error}",file=sys.stderr)
    print("response_for_markdown="+json.dumps(response,ensure_ascii=False,separators=(",",":")))
    for item in response.get("saved_files",[]): print(f"saved={item}")
    if response.get("error"): print(response["error"],file=sys.stderr)
    return int(response.get("exit_code",1))

if __name__=="__main__":
    raise SystemExit(main())
