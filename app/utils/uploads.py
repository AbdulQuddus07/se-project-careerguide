"""Safe handling of uploaded profile photos.

The file is never trusted: its size is limited, its real content is decoded with Pillow
(the extension and the browser-supplied type are ignored), and it is re-encoded as a small
JPEG under a random name. That removes EXIF data and anything hidden in the original file.
"""

import io
import uuid
import zipfile
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.utils import secure_filename

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
ALLOWED_EXTENSIONS = ["jpg", "jpeg", "png", "webp"]
MAX_PHOTO_BYTES = 2 * 1024 * 1024
MAX_PIXELS = 25_000_000
PHOTO_SIZE = (400, 400)


class UploadError(ValueError):
    """Raised with a message that is safe to show to the user."""


def profile_photo_folder(upload_root) -> Path:
    folder = Path(upload_root) / "profiles"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def save_profile_photo(storage, upload_root) -> str:
    """Validate an uploaded image, store a re-encoded copy and return the new filename."""
    data = storage.stream.read(MAX_PHOTO_BYTES + 1)
    if not data:
        raise UploadError("Please choose an image file.")
    if len(data) > MAX_PHOTO_BYTES:
        raise UploadError("The image must be smaller than 2 MB.")

    try:
        with Image.open(io.BytesIO(data)) as probe:
            if probe.format not in ALLOWED_FORMATS:
                raise UploadError("Only JPG, PNG or WebP images are allowed.")
            if probe.width * probe.height > MAX_PIXELS:
                raise UploadError("The image dimensions are too large.")
            probe.verify()
        with Image.open(io.BytesIO(data)) as image:
            image = ImageOps.exif_transpose(image).convert("RGB")
            image.thumbnail(PHOTO_SIZE)
            filename = f"{uuid.uuid4().hex}.jpg"
            image.save(
                profile_photo_folder(upload_root) / filename,
                "JPEG",
                quality=85,
                optimize=True,
            )
    except UploadError:
        raise
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        SyntaxError,
        ValueError,
    ):
        raise UploadError("That file is not a valid JPG, PNG or WebP image.") from None
    return filename


def delete_profile_photo(filename: str | None, upload_root) -> None:
    """Remove a stored photo; only the bare filename is used, so paths cannot escape the folder."""
    if not filename:
        return
    path = profile_photo_folder(upload_root) / Path(filename).name
    path.unlink(missing_ok=True)


# ----------------------------------------------------------------------------------------
# CV uploads (PDF or Word .docx)
# ----------------------------------------------------------------------------------------
CV_EXTENSIONS = ["pdf", "docx"]
MAX_CV_BYTES = 2 * 1024 * 1024
_MAX_DOCX_MEMBERS = 500
_MAX_DOCX_UNPACKED = 50 * 1024 * 1024  # guards against "zip bombs"
CV_MIMETYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def cv_folder(upload_root) -> Path:
    folder = Path(upload_root) / "cvs"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _detect_cv_type(data: bytes) -> str:
    """Decide the file type from its CONTENT (the filename and browser type are ignored)."""
    if data.startswith(b"%PDF-") and b"%%EOF" in data:
        return "pdf"
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                members = archive.infolist()
                names = {m.filename for m in members}
                if (
                    "word/document.xml" in names
                    and "[Content_Types].xml" in names
                    and len(members) <= _MAX_DOCX_MEMBERS
                    and sum(m.file_size for m in members) <= _MAX_DOCX_UNPACKED
                ):
                    return "docx"
        except zipfile.BadZipFile:
            pass
    raise UploadError("Only PDF or Word (.docx) files are allowed.")


def save_cv(storage, upload_root) -> tuple[str, str]:
    """Validate an uploaded CV and store it under a random name.

    Returns (stored_filename, display_name). The display name is only a cleaned-up label.
    """
    data = storage.stream.read(MAX_CV_BYTES + 1)
    if not data:
        raise UploadError("Please choose a CV file.")
    if len(data) > MAX_CV_BYTES:
        raise UploadError("The CV must be smaller than 2 MB.")
    extension = _detect_cv_type(data)
    stored = f"{uuid.uuid4().hex}.{extension}"
    (cv_folder(upload_root) / stored).write_bytes(data)
    stem = secure_filename(Path(storage.filename or "cv").stem) or "cv"
    return stored, f"{stem[:100]}.{extension}"


def delete_cv(filename: str | None, upload_root) -> None:
    if filename:
        (cv_folder(upload_root) / Path(filename).name).unlink(missing_ok=True)


def save_generated_pdf(data: bytes, display_stem: str, upload_root) -> tuple[str, str]:
    """Store a PDF that this application generated itself (the CV builder), under a random name."""
    stored = f"{uuid.uuid4().hex}.pdf"
    (cv_folder(upload_root) / stored).write_bytes(data)
    stem = secure_filename(display_stem) or "CV"
    return stored, f"{stem[:100]}_CV.pdf"
