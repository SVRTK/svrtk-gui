
import os, re, uuid, shutil, zipfile, platform, subprocess, threading, queue, time
from pathlib import Path
from flask import Flask, request, jsonify, send_file, render_template, abort

ROOT = Path(os.environ.get("SVRTK_JOBS", "jobs")).resolve()
ROOT.mkdir(exist_ok=True)
ARM = platform.machine().lower() in ("arm64", "aarch64")
TAG = os.environ.get("SVRTK_TAG", "fetalsvrtk/svrtk:general_auto_" + ("arm" if ARM else "amd"))
SCRIPTS = "/home/auto-proc-svrtk/scripts/"

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024**3
jobs, q = {}, queue.Queue()

def safe_extract(zpath, dest):
    dest = Path(dest).resolve()
    with zipfile.ZipFile(zpath) as z:
        for m in z.infolist():
            t = (dest / m.filename).resolve()
            if dest not in t.parents and t != dest:
                raise ValueError("Unsafe path in zip")
        z.extractall(dest)

def flatten_niftis(folder):
    """Move every *.nii / *.nii.gz / *.dcm folder content so the docker sees one flat input folder."""
    folder = Path(folder)
    n = 0
    for p in list(folder.rglob("*")):
        if p.is_file() and p.name.lower().endswith((".nii", ".nii.gz")) and not p.name.startswith("."):
            if p.parent != folder:
                p.rename(folder / p.name)
            n += 1
    return n

def build_cmd(job):
    d = job["dir"]
    if job["kind"] == "recon":
        script = (f"bash {SCRIPTS}auto-brain-reconstruction-2026.sh /home/data/in /home/data/out "
                  f"1 {job['thickness']} {job['resolution']} 1")
    else:
        script = f"bash {SCRIPTS}auto-brain-bounti-segmentation-fetal.sh /home/data/in /home/data/out"
    return ["docker", "run", "--rm", "--mount", f"type=bind,source={d},target=/home/data",
            TAG, "sh", "-c", f"{script} ; chmod -R 777 /home/data/out"]

def worker():
    while True:
        jid = q.get()
        job = jobs[jid]
        job["status"] = "running"; job["t0"] = time.time()
        try:
            p = subprocess.Popen(build_cmd(job), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, errors="replace")
            job["proc"] = p
            for line in p.stdout:
                job["log"].append(line.rstrip())
            p.wait()
            out = Path(job["dir"]) / "out"
            files = [f for f in out.rglob("*") if f.is_file()] if out.exists() else []
            if job.get("cancelled"):
                job["status"] = "cancelled"
            elif p.returncode == 0 and files:
                zp = Path(job["dir"]) / "results.zip"
                with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
                    for f in files:
                        z.write(f, f.relative_to(out))
                job["results"] = [str(f.relative_to(out)) for f in files]
                job["status"] = "done"
            else:
                job["status"] = "failed"
                job["log"].append(f"[gui] exit code {p.returncode}; no outputs" if not files else f"[gui] exit code {p.returncode}")
        except FileNotFoundError:
            job["status"] = "failed"; job["log"].append("[gui] Docker not found. Install/start Docker Desktop.")
        except Exception as e:
            job["status"] = "failed"; job["log"].append(f"[gui] {e}")
        q.task_done()

threading.Thread(target=worker, daemon=True).start()

@app.route("/")
def index():
    return render_template("index.html", tag=TAG)

@app.post("/api/run/<kind>")
def run(kind):
    if kind not in ("recon", "seg"):
        abort(404)
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify(error="No file selected"), 400
    name = f.filename.lower()
    if kind == "recon" and not name.endswith(".zip"):
        return jsonify(error="Please upload a .zip with T2w stacks (.nii.gz)"), 400
    if kind == "seg" and not name.endswith((".nii.gz", ".zip")):
        return jsonify(error="Please upload a .nii.gz (or a .zip of .nii.gz)"), 400
    jid = uuid.uuid4().hex[:10]
    d = ROOT / jid; (d / "in").mkdir(parents=True); (d / "out").mkdir()
    try:
        if name.endswith(".zip"):
            tmp = d / "upload.zip"; f.save(tmp); safe_extract(tmp, d / "in"); tmp.unlink()
        else:
            f.save(d / "in" / re.sub(r"[^\w.\-]", "_", f.filename))
        n = flatten_niftis(d / "in")
    except Exception as e:
        shutil.rmtree(d, ignore_errors=True)
        return jsonify(error=str(e)), 400
    if n == 0:
        shutil.rmtree(d, ignore_errors=True)
        return jsonify(error="No .nii/.nii.gz files found in upload"), 400
    if kind == "recon" and n < 3:
        warn = f"Only {n} stack(s) found; reconstruction needs >3 (ideally 5-6) good stacks."
    else:
        warn = ""
    jobs[jid] = dict(id=jid, kind=kind, dir=str(d), status="queued", log=[], n=n, warn=warn,
                     resolution=request.form.get("resolution", "0.8"),
                     thickness=request.form.get("thickness", "3.0"), results=[])
    for k in ("resolution", "thickness"):
        if not re.fullmatch(r"\d+(\.\d+)?", jobs[jid][k]):
            jobs.pop(jid); shutil.rmtree(d, ignore_errors=True)
            return jsonify(error=f"Invalid {k}"), 400
    q.put(jid)
    return jsonify(id=jid, n=n, warn=warn)

@app.get("/api/status/<jid>")
def status(jid):
    j = jobs.get(jid) or abort(404)
    busy = sum(1 for x in jobs.values() if x["status"] in ("queued", "running"))
    waiting = busy - 1 if j["status"] in ("queued", "running") else busy
    el = int(time.time() - j["t0"]) if j.get("t0") and j["status"] == "running" else 0
    return jsonify(status=j["status"], log=j["log"][-400:], results=j["results"], waiting=max(waiting, 0),
                   elapsed=el, n=j["n"], warn=j["warn"])

@app.post("/api/cancel/<jid>")
def cancel(jid):
    j = jobs.get(jid) or abort(404)
    j["cancelled"] = True
    p = j.get("proc")
    if p and p.poll() is None:
        p.terminate()
    elif j["status"] == "queued":
        j["status"] = "cancelled"
    return jsonify(ok=True)

@app.get("/api/download/<jid>")
@app.get("/api/download/<jid>/<path:rel>")
def download(jid, rel=None):
    j = jobs.get(jid) or abort(404)
    if j["status"] != "done":
        abort(404)
    d = Path(j["dir"])
    if rel is None:
        return send_file(d / "results.zip", as_attachment=True, download_name=f"svrtk_{j['kind']}_{jid}.zip")
    t = (d / "out" / rel).resolve()
    if (d / "out").resolve() not in t.parents or not t.is_file():
        abort(404)
    return send_file(t, as_attachment=True)

@app.get("/api/docker")
def docker_check():
    try:
        r = subprocess.run(["docker", "image", "inspect", TAG], capture_output=True, timeout=10)
        return jsonify(docker=True, image=r.returncode == 0, tag=TAG)
    except Exception:
        return jsonify(docker=False, image=False, tag=TAG)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("SVRTK_PORT", 5001)), threaded=True)
