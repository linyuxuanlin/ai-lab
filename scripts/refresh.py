#!/usr/bin/env python3
"""Collect public, allowlisted GitHub repository counters only. No private traffic APIs."""
import argparse, json, os, re, tempfile, subprocess
from pathlib import Path
from datetime import datetime, timezone, timedelta
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError, URLError

from legacy_catalog import repo_projects
from public_data import instant, strict_json
from tool_catalog import SOURCES, validate_source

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
    if not isinstance(items, list):
        raise ValueError("Invalid experiment registry")
    ids=set()
    for p in items:
        if not isinstance(p,dict) or not re.fullmatch(r"[a-z0-9-]+",p.get("id","")) or p["id"] in ids: raise ValueError("project id")
        ids.add(p["id"])
        if p["id"] not in SOURCES:
            raise ValueError("Unapproved experiment")
        validate_source(p, SOURCES[p["id"]])
        if not REPO.fullmatch(p.get("repo","")) or p["repository"] != "https://github.com/"+p["repo"]: raise ValueError("repository mismatch")
        if not p["site"].startswith("https://") or p["status"]!="live": raise ValueError("unverified public project")
    if ids != SOURCES.keys():
        raise ValueError("Incomplete experiment registry")
    return items

def request(path, transport="http"):
    if transport=="gh":
        # CLI authenticates if already configured; still only public allowlisted endpoints.
        proc=subprocess.run(["gh","api",path],capture_output=True,text=True,timeout=30)
        if proc.returncode: raise Unavailable("GitHub API request failed")
        return strict_json(proc.stdout)
    headers={"Accept":"application/vnd.github+json","User-Agent":"wiki-power-ai-lab"}
    token=os.environ.get("GITHUB_TOKEN")
    if token:headers["Authorization"]="Bearer "+token
    # Explicit optional proxy for local environments; does not modify machine settings.
    proxy=os.environ.get("AI_LAB_HTTP_PROXY")
    opener=build_opener(ProxyHandler({"https":proxy})) if proxy else build_opener()
    try:
        with opener.open(Request("https://api.github.com/"+path,headers=headers),timeout=20) as res:
            return strict_json(res.read())
    except HTTPError as exc:
        raise Unavailable("GitHub API HTTP "+str(exc.code)) from None
    except (URLError,TimeoutError,OSError,ValueError):
        raise Unavailable("GitHub API unavailable") from None

def integer(value):
    if type(value) is not int or value<0: raise Unavailable("GitHub returned invalid counter")
    return value

# Schema v1 originally recorded batch start. Only this verified historical
# sequence (21a6fe9) spans a push. Live reads never get a skew allowance.
HISTORICAL_BATCH_PUSH = ("linyuxuanlin/job-radar", "2026-12-29T14:44:12Z",
                         "2026-12-30T00:54:50Z", "2026-12-30T00:55:01Z")


def check_repo_dates(created, pushed, observed, *, historical_repo=None):
    created_at, pushed_at, observed_at = instant(created), instant(pushed), instant(observed)
    batch_start = (historical_repo, created, observed, pushed) == HISTORICAL_BATCH_PUSH
    if created_at > pushed_at or (pushed_at > observed_at and not batch_start):
        raise ValueError("Inconsistent GitHub dates")
    return observed_at


# Only collector-defined diagnostics can enter public JSON.
FAILURE_REASONS = (
    "GitHub API request failed", "GitHub API unavailable", "GitHub response unavailable",
    "GitHub returned invalid counter", "Repository is not verified public",
    "Invalid release list", "Invalid release object", "Release pagination incomplete",
    "Invalid GitHub date",
)
ADOPTION = {"status": "not-collected", "visits": None, "users": None, "revenue": None}


def public_fields(row, *fields):
    if not isinstance(row, dict) or set(row) != set(fields):
        raise ValueError("Unexpected GitHub snapshot fields")
    return {key: row[key] for key in fields}


# A new listing does not imply a GitHub read or change the prior batch time.
AWAITING_REFRESH = {"status": "unavailable", "observedAt": None, "reason": "Awaiting first refresh"}


def public_attempt(row, batch_end):
    if not isinstance(row, dict) or instant(row.get("observedAt")) > batch_end:
        raise ValueError("Mismatched GitHub attempt")
    if row.get("status") == "ok":
        return public_fields(row, "status", "observedAt")
    attempt = public_fields(row, "status", "observedAt", "reason")
    reason = attempt["reason"]
    if (attempt["status"] != "unavailable" or not isinstance(reason, str)
            or (reason not in FAILURE_REASONS and not re.fullmatch(r"GitHub API HTTP [1-5][0-9]{2}", reason))):
        raise ValueError("Unexpected GitHub failure")
    return attempt


def public_observations(rows, attempt, repo):
    if not isinstance(rows, list):
        raise ValueError("Invalid GitHub history")
    history = []
    for row in rows:
        point = public_fields(row, "date", "observedAt", *COUNTERS, "repoCreatedAt", "pushedAt")
        observed = check_repo_dates(point["repoCreatedAt"], point["pushedAt"],
                                    point["observedAt"], historical_repo=repo)
        if any(type(point[k]) is not int or point[k] < 0 for k in COUNTERS):
            raise ValueError("Invalid GitHub counter")
        if (point["date"] != observed.astimezone(SH).date().isoformat()
                or (history and point["date"] <= history[-1]["date"])):
            raise ValueError("Invalid Shanghai observation day or order")
        history.append(point)
    last = history[-1]["observedAt"] if history else None
    if attempt["status"] == "ok":
        if last != attempt["observedAt"]:
            raise ValueError("Missing latest GitHub observation")
    elif last and max(last, history[-1]["pushedAt"]) >= attempt["observedAt"]:
        raise ValueError("Expected earlier GitHub history")
    return history


def public_metrics(data, projects):
    result = public_fields(data, "schemaVersion", "lastAttemptAt", "timeZone", "projects")
    if (type(result["schemaVersion"]) is not int or result["schemaVersion"] != 1
            or result["timeZone"] != "Asia/Shanghai"):
        raise ValueError("Invalid GitHub metadata")
    batch_end = instant(result["lastAttemptAt"]).astimezone(SH)
    # Keep source ordering independent of the display sort.
    records = result["projects"]
    if not isinstance(records, dict) or records.keys() != {p["id"] for p in projects}:
        raise ValueError("Unexpected GitHub project set")
    records = records.copy()
    for project in projects:
        key = project["id"]
        row = public_fields(records[key], "source", "latestAttempt", "observations", "adoption")
        if row["source"] != "https://api.github.com/repos/" + project["repo"] or row["adoption"] != ADOPTION:
            raise ValueError("Unexpected GitHub source or adoption")
        if row["latestAttempt"] == AWAITING_REFRESH:
            if row["observations"] != [] or project.get("status") != "live":
                raise ValueError("Expected a new live project without observations")
        else:
            row["latestAttempt"] = public_attempt(row["latestAttempt"], batch_end)
        row["observations"] = public_observations(row["observations"], row["latestAttempt"], project["repo"])
        row["adoption"] = ADOPTION.copy()
        records[key] = row
    result["projects"] = records
    return result


def load_metrics(path, projects):
    return public_metrics(strict_json(path.read_text()), projects)


def load_prior_metrics(path, projects):
    """Allow newly approved repositories to have no prior record."""
    try:
        raw = path.read_text()
    except FileNotFoundError:
        return {}
    data = strict_json(raw)
    if not isinstance(data, dict) or not isinstance(data.get("projects"), dict):
        raise ValueError("Invalid prior GitHub snapshot")
    # Exact validation against the intersection rejects any removed or unknown ID.
    existing = [p for p in projects if p["id"] in data["projects"]]
    return public_metrics(data, existing)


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
    # Production timestamps describe the completed read, including pagination.
    if at is None:
        at = timestamp()
    created=info.get("created_at"); pushed=info.get("pushed_at")
    try:
        check_repo_dates(created, pushed, at)
    except ValueError:
        raise Unavailable("Invalid GitHub date") from None
    return {"date":day(at),"observedAt":at,"stars":integer(info.get("stargazers_count")),"forks":integer(info.get("forks_count")),
            "openIssuesAndPullRequests":integer(info.get("open_issues_count")),"watchers":integer(info.get("subscribers_count")),
            "releases":results,"repoCreatedAt":created,"pushedAt":pushed}

def update(projects, old, fetch, at=None):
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
            attempt={"status":"ok","observedAt":point["observedAt"]}
        except (Unavailable,ValueError,TypeError,KeyError,TimeoutError,subprocess.TimeoutExpired) as exc:
            reason=str(exc) if isinstance(exc,Unavailable) else "GitHub response unavailable"
            attempt={"status":"unavailable","observedAt":timestamp() if at is None else at,"reason":reason}
            errors.append(p["id"])
        prior_at = prior["latestAttempt"]["observedAt"] if prior else None
        if prior_at and attempt["observedAt"] < prior_at:
            raise ValueError("GitHub attempt predates prior attempt")
        history[p["id"]]={"source":"https://api.github.com/repos/"+p["repo"],"latestAttempt":attempt,
                         "observations":observations,"adoption":ADOPTION.copy()}
    latest = max((row["latestAttempt"]["observedAt"] for row in history.values()), default=at)
    return {"schemaVersion":1,"lastAttemptAt":latest,"timeZone":"Asia/Shanghai","projects":history},errors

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
    projects=validate_projects(strict_json(PROJECTS.read_text()))
    old=load_prior_metrics(METRICS,projects)
    # Validate prior history before making requests or replacing either baseline.
    legacy_projects=repo_projects(ROOT)
    legacy_path=ROOT/"data/legacy-metrics.json"
    legacy_old=load_prior_metrics(legacy_path,legacy_projects)
    result,errors=update(projects,old,lambda path:request(path,args.transport))
    atomic_write(METRICS,public_metrics(result,projects))
    for key,value in result["projects"].items():print(key,value["latestAttempt"]["status"])
    # Historical public repos use a distinct baseline and never inflate current experiments.
    legacy,legacy_errors=update(legacy_projects,legacy_old,lambda path:request(path,args.transport))
    atomic_write(legacy_path,public_metrics(legacy,legacy_projects))
    for key,value in legacy["projects"].items():print("legacy",key,value["latestAttempt"]["status"])
    errors+=legacy_errors
    # Persist stale state and exit nonzero on incomplete collection; operator can build/deploy fresh or explicitly stale state.
    return 1 if errors else 0
if __name__=="__main__":raise SystemExit(main())
