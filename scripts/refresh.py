#!/usr/bin/env python3
"""Collect public, allowlisted GitHub repository counters only. No private traffic APIs."""
import argparse, json, os, re, tempfile, subprocess
from pathlib import Path
from datetime import datetime, timezone, timedelta
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
PROJECTS = ROOT / "data/projects.json"
METRICS = ROOT / "data/metrics.json"
SH = timezone(timedelta(hours=8))
COUNTERS = ("stars","forks","openIssuesAndPullRequests","watchers","releases")
REPO = re.compile(r"^[A-Za-z0-9-]+/[A-Za-z0-9_.-]+$")
class Unavailable(Exception): pass

def timestamp(): return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")
def day(at): return datetime.fromisoformat(at.replace("Z","+00:00")).astimezone(SH).date().isoformat()
def validate_projects(items):
    ids=set()
    for p in items:
        if not isinstance(p,dict) or not re.fullmatch(r"[a-z0-9-]+",p.get("id","")) or p["id"] in ids: raise ValueError("project id")
        ids.add(p["id"])
        if not REPO.fullmatch(p.get("repo","")) or p["repository"] != "https://github.com/"+p["repo"]: raise ValueError("repository mismatch")
        if not p["site"].startswith("https://") or p["status"]!="live": raise ValueError("unverified public project")
    return items

def request(path, transport="http"):
    if transport=="gh":
        # CLI authenticates if already configured; still only public allowlisted endpoints.
        proc=subprocess.run(["gh","api",path],capture_output=True,text=True,timeout=30)
        if proc.returncode: raise Unavailable("GitHub API request failed")
        return json.loads(proc.stdout)
    headers={"Accept":"application/vnd.github+json","User-Agent":"wiki-power-ai-lab"}
    token=os.environ.get("GITHUB_TOKEN")
    if token:headers["Authorization"]="Bearer "+token
    # Explicit optional proxy for local environments; does not modify machine settings.
    proxy=os.environ.get("AI_LAB_HTTP_PROXY")
    opener=build_opener(ProxyHandler({"https":proxy})) if proxy else build_opener()
    try:
        with opener.open(Request("https://api.github.com/"+path,headers=headers),timeout=20) as res:
            return json.load(res)
    except HTTPError as exc:
        raise Unavailable("GitHub API HTTP "+str(exc.code)) from None
    except (URLError,TimeoutError,OSError,ValueError):
        raise Unavailable("GitHub API unavailable") from None

def integer(value):
    if type(value) is not int or value<0: raise Unavailable("GitHub returned invalid counter")
    return value

def collect(project,at,fetch):
    slug=project["repo"]
    info=fetch("repos/"+slug)
    if not isinstance(info,dict) or info.get("private") is not False or info.get("full_name","").lower()!=slug.lower() or info.get("html_url","").lower()!=project["repository"].lower():
        raise Unavailable("Repository is not verified public")
    results=0
    # Only published releases; incomplete pagination => unavailable, not a partial/zero.
    for n in range(1,101):
        rows=fetch("repos/"+slug+"/releases?per_page=100&page="+str(n))
        if not isinstance(rows,list):raise Unavailable("Invalid release list")
        for row in rows:
            if not isinstance(row,dict) or type(row.get("draft")) is not bool:raise Unavailable("Invalid release object")
            if not row["draft"]: results+=1
        if len(rows)<100:break
    else: raise Unavailable("Release pagination incomplete")
    created=info.get("created_at"); pushed=info.get("pushed_at")
    for d in (created,pushed):
        if not isinstance(d,str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ",d):raise Unavailable("Invalid GitHub date")
    return {"date":day(at),"observedAt":at,"stars":integer(info.get("stargazers_count")),"forks":integer(info.get("forks_count")),
            "openIssuesAndPullRequests":integer(info.get("open_issues_count")),"watchers":integer(info.get("subscribers_count")),
            "releases":results,"repoCreatedAt":created,"pushedAt":pushed}

def update(projects, old, fetch, at):
    # Only active allowlisted projects are surfaced. Never retain removed private-project details.
    history={}
    errors=[]
    for p in projects:
        prior=old.get("projects",{}).get(p["id"],{})
        observations=list(prior.get("observations",[]))
        try:
            point=collect(p,at,fetch)
            # Upsert latest successful snapshot per CST date; preserve the one daily series without fake samples.
            observations=[x for x in observations if x["date"]!=point["date"]]+[point]
            observations.sort(key=lambda row:row["date"])
            attempt={"status":"ok","observedAt":at}
        except (Unavailable,ValueError,TypeError,KeyError,TimeoutError,subprocess.TimeoutExpired) as exc:
            reason=str(exc) if isinstance(exc,Unavailable) else "GitHub response unavailable"
            attempt={"status":"unavailable","observedAt":at,"reason":reason}
            errors.append(p["id"])
        history[p["id"]]={"source":"https://api.github.com/repos/"+p["repo"],"latestAttempt":attempt,
                         "observations":observations,"adoption":{"status":"not-collected","visits":None,"users":None,"revenue":None}}
    return {"schemaVersion":1,"lastAttemptAt":at,"timeZone":"Asia/Shanghai","projects":history},errors

def atomic_write(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    f=tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,delete=False)
    try:
        with f:
            json.dump(obj,f,ensure_ascii=False,indent=2);f.write("\n")
        os.replace(f.name,path)
    finally:
        if Path(f.name).exists():Path(f.name).unlink()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--transport",choices=("http","gh"),default="http")
    args=ap.parse_args()
    projects=validate_projects(json.loads(PROJECTS.read_text()))
    old=json.loads(METRICS.read_text()) if METRICS.exists() else {}
    result,errors=update(projects,old,lambda path:request(path,args.transport),timestamp())
    atomic_write(METRICS,result)
    for key,value in result["projects"].items():print(key,value["latestAttempt"]["status"])
    # Historical public repos use a distinct baseline and never inflate current experiments.
    from legacy_catalog import repo_projects
    legacy_path=ROOT/"data/legacy-metrics.json"
    legacy_old=json.loads(legacy_path.read_text()) if legacy_path.exists() else {}
    legacy,legacy_errors=update(repo_projects(ROOT),legacy_old,lambda path:request(path,args.transport),timestamp())
    atomic_write(legacy_path,legacy)
    for key,value in legacy["projects"].items():print("legacy",key,value["latestAttempt"]["status"])
    errors+=legacy_errors
    # Persist stale state and exit nonzero on incomplete collection; operator can build/deploy fresh or explicitly stale state.
    return 1 if errors else 0
if __name__=="__main__":raise SystemExit(main())
