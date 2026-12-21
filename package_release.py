"""Build a local ZIP, then verify the archive in an isolated temporary directory."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

from rotation import ROOT, TEAMS, build, load


def main():
    files = [ROOT / f for f in (".gitignore", ".gitattributes", "README.md", "forge.py",
             "rotation.py", "measure.py", "listener.py", "test_forge.py", "verify_window.py",
             "package_release.py", "docs/firmware.md", "docs/mechanics.md",
             "reports/验收.md", "reports/listener.png", "reports/desktop.png", "reports/calibration.png",
             "studio.py", "desktop.py", "desktop_check.py", "test_studio.py", "forge.ico",
             "schemes.py", "test_schemes.py", "dialogs.py", "ui_kit.py", "LICENSE",
             "reports/action.png", "reports/lineup.png", "reports/mapping.png",
             "version_info.txt", "requirements-build.txt", "build_windows.ps1")]
    for team in TEAMS:
        plan = load(team)
        digest = build(plan, ROOT / "output", check=True)
        files.append(ROOT / "profiles" / f"{team}.csv")
        files.extend(ROOT / "output" / f"{team}.{ext}" for ext in ["txt", "csv", "md"])
        for mode in ("sleep", "virtual"):
            summaries = list((ROOT / "reports").glob(f"*_{team}_{mode}/summary.json"))
            if len(summaries) != 1:
                raise ValueError("Check evidence directory")
            report = json.loads(summaries[0].read_text(encoding="utf-8"))
            if (report["script_sha256"] != digest or not report["exact_edge_order"] or
                    report["open_keys"] or report["observed"] * 2 != len(plan.edges)):
                raise ValueError("Re-run measurement before packaging")
            files.extend(summaries[0].parent / name for name in ("events.csv", "comparison.csv", "summary.json"))
    names = sorted(f.relative_to(ROOT).as_posix() for f in files)
    manifest = ROOT / "SHA256SUMS"
    manifest.write_text("".join(f"{sha256((ROOT/name).read_bytes()).hexdigest()}  {name}\n"
                                for name in names), encoding="utf-8", newline="\n")
    names.append(manifest.name)
    for page in (f for f in files if f.suffix == ".md"):
        for url in re.findall(r"\]\(([^)]+)\)", page.read_text(encoding="utf-8")):
            if not url.startswith("https://"):
                link = (page.parent / url.partition("#")[0]).resolve().relative_to(ROOT).as_posix()
                if link not in names:
                    raise ValueError(f"Unpackaged link {link}")
    archive = ROOT.parent / (ROOT.name + "-v1.1.0-source.zip")
    with ZipFile(archive, "w", compression=ZIP_DEFLATED, compresslevel=9) as z:
        for name in names:
            z.write(ROOT / name, f"{ROOT.name}/{name}")
    with tempfile.TemporaryDirectory() as tmp, ZipFile(archive) as z:
        if z.testzip() is not None:
            raise ValueError("ZIP CRC mismatch")
        z.extractall(tmp)
        work = Path(tmp) / ROOT.name
        for line in (work / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
            digest, name = line.split("  ", 1)
            if sha256((work / name).read_bytes()).hexdigest() != digest:
                raise ValueError(name)
        for args in (["forge.py", "check"], ["-m", "unittest", "-q"], ["forge.py", "simulate"],
                     ["forge.py", "build", "--keyboard-only"], ["forge.py", "check", "--keyboard-only"]):
            subprocess.run([sys.executable, "-X", "utf8", *args], cwd=work, check=True)
    print(f"{len(names)} files | {archive.stat().st_size} bytes | {archive}")
    print("ZIP SHA-256", sha256(archive.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
