"""Build the deployable source archive from an explicit list of public files."""
import hashlib
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "release" / "swingdesk-deploy.tar.gz"
SOURCES = [
    ".dockerignore", ".env.example", ".gitignore", "compose.yaml", "Dockerfile", "README.md",
    "deployment/Caddyfile", "docs/DEPLOYMENT.md", "scripts/deploy.sh", "data/nifty500.csv",
    "docs/screenshots/overview.png", "docs/screenshots/screener.png",
    "docs/screenshots/news.png", "docs/screenshots/calendar.png", "docs/screenshots/news-score.png",
    "docs/screenshots/mobile-overview.png", "docs/screenshots/mobile-screener.png",
    "docs/screenshots/mobile-news-score.png",
    "backend/__init__.py", "backend/requirements.in", "backend/requirements.txt",
    "backend/server.py", "backend/market.py", "backend/production.py", "backend/manage.py", "backend/demo.py",
    "backend/audit.py",
    "backend/refresh.py", "backend/replay.py", "tests/test_refresh.py",
    "backend/news.py", "tests/test_news.py", "docs/NEWS.md", "frontend/src/news.tsx",
    "backend/forward.py", "tests/test_forward.py", "frontend/src/automated.tsx", "docs/AUTOMATED.md",
    "backend/shortlist.py", "tests/test_shortlist.py", "frontend/src/shortlist.tsx", "docs/SHORTLIST.md",
    "backend/portfolio.py", "tests/test_portfolio.py", "frontend/src/comparison.tsx", "docs/BACKTEST.md",
    "backend/exits.py", "tests/test_exits.py", "frontend/src/exits.tsx", "docs/EXITS.md",
    "backend/conditions.py", "tests/test_conditions.py", "frontend/src/conditions.tsx",
    "backend/scoring.py", "tests/test_scoring.py", "frontend/src/scoring.tsx", "docs/SCORING.md",
    "tests/test_swingdesk.py", "tests/test_deployment.py",
    "frontend/package.json", "frontend/package-lock.json", "frontend/tsconfig.json",
    "frontend/index.html", "frontend/public/mark.svg", "frontend/src/charts.tsx",
    "frontend/src/lib.ts", "frontend/src/main.tsx", "frontend/src/research.tsx",
    "frontend/src/trading.tsx", "frontend/src/session.tsx", "frontend/src/style.css",
    "frontend/src/guide.tsx", "frontend/src/admin.tsx",
]


def build():
    OUTPUT.parent.mkdir(exist_ok=True)
    logos = [p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "frontend/public/logos").iterdir())
             if p.suffix in (".webp", ".png")]
    with tarfile.open(OUTPUT, "w:gz") as bundle:
        for filename in SOURCES + logos:
            path = ROOT / filename
            if not path.is_file() or path.is_symlink():
                raise ValueError(filename)
            info = tarfile.TarInfo("swingdesk/" + filename)
            info.mode = 0o755 if filename == "scripts/deploy.sh" else 0o644
            info.size = path.stat().st_size
            with path.open("rb") as source:
                bundle.addfile(info, source)
    digest = hashlib.sha256(OUTPUT.read_bytes()).hexdigest()
    OUTPUT.with_name(OUTPUT.name + ".sha256").write_text(f"{digest}  {OUTPUT.name}\n")
    print(OUTPUT, OUTPUT.stat().st_size, "bytes")


if __name__ == "__main__":
    build()
