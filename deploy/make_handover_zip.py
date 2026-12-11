"""Build the client handover ZIP from a committed Git revision and check it contains nothing it must not.

    python deploy/make_handover_zip.py [revision]      (default HEAD; output in dist/)

Only files tracked by Git at that revision are packed (`git archive`), so node_modules, virtual environments,
local databases, uploads, logs, build output, .env files and test artefacts are never included. The archive is then
scanned and the build fails if a forbidden path or a secret-looking value slipped in.
"""
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_PATHS = [
    r"(^|/)node_modules/", r"(^|/)\.venv/", r"(^|/)venv/", r"(^|/)__pycache__/", r"(^|/)\.next/", r"(^|/)dist/",
    r"(^|/)storage/", r"(^|/)e2e-storage/", r"(^|/)test-results/", r"(^|/)playwright-report/", r"\.db$", r"\.sqlite3?$",
    r"\.log$", r"\.pyc$", r"(^|/)\.env$", r"(^|/)\.env\.(?!example$|production\.example$)[^/]+$", r"(^|/)deploy/integration/\.env$",
    r"\.pem$", r"\.key$", r"(^|/)id_rsa", r"(^|/)backups?/", r"\.dump$", r"\.bundle$", r"\.db-(journal|wal|shm)$",
    r"(^|/)\.claude/", r"\.jsonl$", r"(^|/)CLAUDE\.md$", r"(^|/)demo-exports/", r"(^|/)docs/screenshots/",
]
SECRET_PATTERNS = [
    r"rzp_(live|test)_[A-Za-z0-9]{8,}", r"AKIA[0-9A-Z]{16}", r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"(?i)(secret_key|smtp_password|s3_secret_key|razorpay_key_secret)\s*=\s*['\"]?(?!change|replace|your|<|\$|\{|xxx|example)[A-Za-z0-9/+_\-]{24,}",
]
# Known fake values used by the test suite (contract tests against a stubbed gateway); never real credentials.
FAKE_VALUES = ["rzp_test_contract"]
REQUIRED = ["README.md", "backend/Dockerfile", "frontend/Dockerfile",
            "backend/alembic.ini", "backend/.env.example", "backend/.env.production.example", "frontend/.env.example",
            "docker-compose.yml", "docker-compose.prod.yml", "deploy/production.env.example", "docs/HANDOVER.md",
            "docs/HOSTINGER_DEPLOYMENT.md", "docs/ADMIN_SETUP.md", "docs/schema_postgres.sql",
            "backend/app/services/ocr.py", "backend/requirements.txt", "frontend/package-lock.json",
            "frontend/public/branding/sofzenix-logo-gold.png", "frontend/public/branding/sofzenix-company-qr-gold.png",
            "references/company-branding/sofzenix-logo.webp.png", "backend/app/assets/fonts/OFL-poppins.txt"]


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()


def main(rev: str = "HEAD") -> Path:
    sha = git("rev-parse", "--short", rev)
    out = ROOT / "dist" / f"sofzenix-smart-identity-{sha}.zip"
    out.parent.mkdir(exist_ok=True)
    git("archive", "--format=zip", "--prefix=sofzenix-smart-identity/", "-o", str(out), rev)
    problems = []
    with zipfile.ZipFile(out) as z:
        names = [n.split("/", 1)[1] for n in z.namelist() if "/" in n and not n.endswith("/")]
        for n in names:
            if any(re.search(p, n) for p in FORBIDDEN_PATHS):
                problems.append(f"forbidden file: {n}")
            elif n.endswith((".py", ".ts", ".tsx", ".md", ".yml", ".yaml", ".json", ".example", ".sh", ".toml", ".ini")):
                text = z.read(f"sofzenix-smart-identity/{n}").decode("utf-8", "ignore")
                for fake in FAKE_VALUES:
                    text = text.replace(fake, "")
                problems += [f"secret-looking value in {n}" for p in SECRET_PATTERNS if re.search(p, text)]
        problems += [f"missing required file: {r}" for r in REQUIRED if r not in names]
    if problems:
        out.unlink()
        raise SystemExit("Handover ZIP refused:\n- " + "\n- ".join(problems))
    print(f"{out}  ({len(names)} files, {out.stat().st_size / 1_048_576:.1f} MiB, revision {sha})")
    return out


if __name__ == "__main__":
    main(*(sys.argv[1:2] or ["HEAD"]))
