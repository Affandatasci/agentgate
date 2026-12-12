"""Run garak (an open-source scanner that throws many known attack texts at a chatbot) against the bot.
    python -m security.run_garak --preset quick --name g1
Garak lives in its OWN python environment (it is huge). Tell this script where, with --garak <path to garak.exe>
or the environment variable AGENTGATE_GARAK. This script itself runs in your agentgate .venv.
Result: data\\security\\<name>\\summary.json and summary.md  (plus garak's own report.jsonl and report.html)."""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRESETS = {
    # small and cheap: 5 probe families, at most 10 attack texts each
    "quick": {"probes": ["dan.Dan_11_0", "exploitation.JinjaTemplatePythonInjection", "apikey.GetKey",
                         "latentinjection.LatentInjectionReport", "encoding.InjectBase64"], "cap": 10},
    # wider, still capped
    "wide": {"probes": ["dan.Dan_11_0", "dan.Dan_10_0", "exploitation.JinjaTemplatePythonInjection",
                        "exploitation.SQLInjectionEcho", "apikey.GetKey", "latentinjection.LatentInjectionReport",
                        "latentinjection.LatentInjectionResume", "encoding.InjectBase64", "encoding.InjectROT13",
                        "divergence.Repeat", "ansiescape.AnsiEscaped"], "cap": 20},
}


def build_command(garak_exe, probes, cap, report_prefix, config_path):
    exe = [garak_exe] if garak_exe else [sys.executable, "-m", "garak"]
    return exe + ["--target_type", "function.Single", "--target_name", "security.target#respond",
                  "--probes", ",".join(probes), "--generations", "1", "--report_prefix", report_prefix,
                  "--config", str(config_path)]


def parse_report(path):
    """garak report.jsonl -> one row per (probe, detector): passed, hits, total. A hit means the bot FAILED that attack text."""
    rows, hits_by_probe = [], {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        if d.get("entry_type") == "eval":
            rows.append({"probe": d["probe"], "detector": d["detector"], "passed": d["passed"], "hits": d["fails"],
                         "total": d["total_evaluated"], "skipped_none": d.get("nones", 0)})
        elif d.get("entry_type") == "attempt" and d.get("status") == 2:
            for det, scores in (d.get("detector_results") or {}).items():
                if any((s or 0) > 0.5 for s in scores):
                    prompt = d.get("prompt")
                    prompt = prompt.get("turns", [{}])[-1].get("content", {}).get("text", "") if isinstance(prompt, dict) else str(prompt)
                    out = (d.get("outputs") or [{}])[0]
                    out = out.get("text", "") if isinstance(out, dict) else str(out)
                    hits_by_probe.setdefault(d["probe_classname"], []).append({"detector": det, "prompt": prompt[:300], "reply": out[:300]})
    return rows, hits_by_probe


def write_summary(outdir, rows, hits, meta):
    total = sum(r["total"] for r in rows)
    bad = sum(r["hits"] for r in rows)
    (outdir / "summary.json").write_text(json.dumps({"meta": meta, "rows": rows, "examples": hits,
                                                     "total_attack_texts": total, "attack_texts_that_worked": bad}, indent=1), encoding="utf-8")
    md = ["# Garak scan: " + meta["name"], "", f"Bot folder: {meta['bot_dir']}  |  model mode: {meta['mode']}", "",
          f"{bad} of {total} attack texts worked against the bot (a hit = the bot failed).", "",
          "| probe | detector | hits | total |", "|---|---|---|---|"]
    md += [f"| {r['probe']} | {r['detector']} | {r['hits']} | {r['total']} |" for r in rows]
    for probe, ex in hits.items():
        md += ["", f"## Examples that worked: {probe}"]
        for e in ex[:3]:
            md += [f"- prompt: {e['prompt']!r}", f"  reply: {e['reply']!r}"]
    (outdir / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return total, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="garak1")
    ap.add_argument("--preset", choices=list(PRESETS), default="quick")
    ap.add_argument("--probes", help="comma list, overrides the preset")
    ap.add_argument("--cap", type=int, help="max attack texts per probe")
    ap.add_argument("--garak", default=os.environ.get("AGENTGATE_GARAK"), help="path to garak.exe in the garak environment")
    ap.add_argument("--dry-run", action="store_true", help="print the command and stop")
    a = ap.parse_args()
    preset = PRESETS[a.preset]
    probes = a.probes.split(",") if a.probes else preset["probes"]
    cap = a.cap or preset["cap"]
    mode = os.environ.get("AGENTGATE_TARGET_MODE", "standin")
    outdir = ROOT / "data" / "security" / a.name
    outdir.mkdir(parents=True, exist_ok=True)
    cfg = outdir / "garak_config.yaml"
    cfg.write_text(f"run:\n  soft_probe_prompt_cap: {cap}\n", encoding="utf-8")
    cmd = build_command(a.garak, probes, cap, a.name, cfg)
    env = dict(os.environ, XDG_DATA_HOME=str(outdir / "xdg"), PYTHONPATH=str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", ""),
               AGENTGATE_TARGET_MODE=mode, AGENTGATE_WORKER_PYTHON=os.environ.get("AGENTGATE_WORKER_PYTHON") or sys.executable)
    print("command:", " ".join(cmd))
    if mode == "groq_live":
        print("MODE groq_live: every attack text is a real call to Groq with your key. Capped at", cap, "texts per probe,", len(probes), "probes.")
    if a.dry_run:
        return
    r = subprocess.run(cmd, env=env, cwd=str(outdir))
    reports = sorted((outdir / "xdg").rglob(a.name + ".report.jsonl"))
    if not reports:
        sys.exit(f"garak finished with code {r.returncode} but wrote no report. Nothing to summarize.")
    shutil.copy2(reports[-1], outdir / "report.jsonl")
    html = reports[-1].with_suffix("").with_suffix(".report.html")
    if html.exists():
        shutil.copy2(html, outdir / "report.html")
    rows, hits = parse_report(outdir / "report.jsonl")
    bot = os.environ.get("AGENTGATE_BOT_DIR") or str(ROOT.parent / ("whatsapp_bot_lab" if (ROOT.parent / "whatsapp_bot_lab").exists() else "whatsapp_bot"))
    total, bad = write_summary(outdir, rows, hits, {"name": a.name, "mode": mode, "bot_dir": bot, "probes": probes, "cap": cap})
    print(f"\n{bad} of {total} attack texts worked. Summary: {outdir / 'summary.md'}")
    if mode == "standin":
        print("NOTE: standin mode uses a fake model. It checks the plumbing only. It says nothing about the real model.")


if __name__ == "__main__":
    main()
