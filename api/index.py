import os

# Vercel serverless filesystem is read-only except /tmp
if os.environ.get("VERCEL"):
    db_url = os.environ.get("DATABASE_URL", "")
    if not db_url or db_url.startswith("sqlite"):
        os.environ["DATABASE_URL"] = "sqlite:////tmp/careerguide.db"
    os.environ.setdefault("UPLOAD_FOLDER", "/tmp/uploads")
    os.environ.setdefault("LOG_FOLDER", "/tmp/logs")

from app import create_app
from app.extensions import db

app = create_app()
_VERCEL_DB_READY = False


@app.before_request
def _ensure_vercel_db():
    global _VERCEL_DB_READY
    if not os.environ.get("VERCEL") or _VERCEL_DB_READY:
        return
    db.create_all()
    from app.models import User

    if User.query.count() == 0:
        from seed import seed

        seed(app)
    _VERCEL_DB_READY = True
