"""Runs a terminal scene's commands so they can be filmed. Always in a throwaway container:
no network, not root, memory/CPU/time limits, files copied in, removed afterwards."""
import io
import os
import subprocess
import tarfile
import tempfile
from pathlib import Path

SKIP = {".git", "__pycache__", ".venv", "venv", "node_modules", ".ipynb_checkpoints", "output", "reports"}


def _files(folder: Path) -> dict[str, bytes]:
    out = {}
    for p in folder.rglob("*"):
        if p.is_file() and not (set(p.relative_to(folder).parts) & SKIP) and p.stat().st_size < 2_000_000:
            out[str(p.relative_to(folder))] = p.read_bytes()
    return out


def _tar(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        dirs = {"demo"} | {str(Path("demo", *Path(f).parts[:i])) for f in files for i in range(1, len(Path(f).parts))}
        for d in sorted(dirs):
            info = tarfile.TarInfo(d); info.type = tarfile.DIRTYPE; info.mode = 0o755
            tar.addfile(info)
        for name, data in files.items():
            info = tarfile.TarInfo(f"demo/{name}"); info.size = len(data); info.mode = 0o644
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def run_demo(cfg: dict, folder: Path, commands: list[str]) -> str:
    s = cfg.get("sandbox", {})
    mode = os.getenv("STUDIO_SANDBOX", s.get("mode", "docker"))
    script = " && ".join(commands) + " 2>&1"
    files = _files(folder)
    if mode == "local":                      # NO isolation: only for this repo's tests
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in files.items():
                p = Path(tmp, name); p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)
            r = subprocess.run(["sh", "-c", script], cwd=tmp, capture_output=True, text=True,
                               timeout=int(s.get("timeout_s", 60)))
            return r.stdout + r.stderr
    import docker
    client = docker.from_env()
    c = client.containers.create(os.getenv("STUDIO_DEMO_IMAGE", s.get("image", "video-studio-demo:latest")),
                                 entrypoint=["sh", "-c", script], working_dir="/demo", user="65534:65534",
                                 network_disabled=True, mem_limit=s.get("memory", "1g"), nano_cpus=int(1e9),
                                 pids_limit=128, environment={"HOME": "/tmp", "PYTHONDONTWRITEBYTECODE": "1"},
                                 tmpfs={"/tmp": "rw,size=64m,mode=1777"})
    try:
        c.put_archive("/", _tar(files))
        c.start()
        try:
            c.wait(timeout=int(s.get("timeout_s", 60)))
        except Exception:
            c.kill()
        return c.logs().decode(errors="replace")
    finally:
        c.remove(force=True)
