"""Build the deployable source archive from an explicit list of public files."""
import hashlib
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "release" / "swingdesk-deploy.tar.gz"
SOURCES = [
    ".dockerignore", ".env.example", ".gitignore", "compose.yaml", "Caddyfile", "Dockerfile",
    "DEPLOYMENT.md", "README.md", "deploy.sh", "package.json", "package-lock.json", "tsconfig.json",
    "index.html", "requirements.in", "requirements.txt", "nifty50.csv", "server.py", "market.py",
    "production.py", "manage.py", "test_swingdesk.py", "deployment_tests.py", "public/mark.svg",
    "src/charts.tsx", "src/lib.ts", "src/main.tsx", "src/research.tsx", "src/trading.tsx",
    "src/session.tsx", "src/style.css",
]


def build():
    OUTPUT.parent.mkdir(exist_ok=True)
    logos = [p.relative_to(ROOT).as_posix() for p in sorted((ROOT/"public/logos").iterdir())
             if p.suffix in (".webp", ".png")]
    with tarfile.open(OUTPUT, "w:gz") as bundle:
        for filename in SOURCES + logos:
            path = ROOT / filename
            if not path.is_file() or path.is_symlink():
                raise ValueError(filename)
            info = tarfile.TarInfo("swingdesk/" + filename)
            info.mode = 0o755 if filename == "deploy.sh" else 0o644
            info.size = path.stat().st_size
            with path.open("rb") as source:
                bundle.addfile(info, source)
    digest = hashlib.sha256(OUTPUT.read_bytes()).hexdigest()
    OUTPUT.with_name(OUTPUT.name + ".sha256").write_text(f"{digest}  {OUTPUT.name}\n")
    print(OUTPUT, OUTPUT.stat().st_size, "bytes")


if __name__ == "__main__":
    build()
