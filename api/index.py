import os

# Vercel serverless filesystem is read-only except /tmp
if os.environ.get("VERCEL"):
    db_url = os.environ.get("DATABASE_URL", "")
    if not db_url or db_url.startswith("sqlite"):
        os.environ["DATABASE_URL"] = "sqlite:////tmp/careerguide.db"
    os.environ.setdefault("UPLOAD_FOLDER", "/tmp/uploads")

from app import create_app
from app.extensions import db

app = create_app()

if os.environ.get("VERCEL"):
    with app.app_context():
        db.create_all()
        try:
            from app.models import User

            if User.query.count() == 0:
                from seed import seed

                seed()
        except Exception:
            pass
