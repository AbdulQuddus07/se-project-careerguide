from flask import Blueprint, abort, current_app, send_from_directory
from flask_login import current_user, login_required

from app.extensions import db
from app.models import Application
from app.services.applications import can_view_application
from app.utils.uploads import CV_MIMETYPES, cv_folder

applications_bp = Blueprint("applications", __name__, url_prefix="/applications")


@applications_bp.get("/<int:application_id>/cv")
@login_required
def cv(application_id):
    """Download a CV. Only the applicant, the listing's employer and admins may; everyone else gets a 404."""
    application = db.session.get(Application, application_id)
    if (
        application is None
        or not application.cv_filename
        or not can_view_application(current_user, application)
    ):
        abort(404)
    extension = application.cv_filename.rsplit(".", 1)[-1]
    return send_from_directory(
        cv_folder(current_app.config["UPLOAD_FOLDER"]),
        application.cv_filename,
        as_attachment=True,  # downloaded, never displayed inside the site
        download_name=application.cv_original_name or f"cv.{extension}",
        mimetype=CV_MIMETYPES.get(extension, "application/octet-stream"),
    )
