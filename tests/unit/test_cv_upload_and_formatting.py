import io
import zipfile
from pathlib import Path

import pytest
from werkzeug.datastructures import FileStorage

from app.services.notifications import notify
from app.utils.formatting import salary_range, stipend_text
from app.utils.uploads import UploadError, delete_cv, save_cv


def _file(data, name="cv.pdf"):
    return FileStorage(stream=io.BytesIO(data), filename=name)


def _zip(members):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def test_pdf_is_accepted_and_stored_under_a_random_name(tmp_path, pdf_bytes):
    stored, shown = save_cv(_file(pdf_bytes, "My CV 2026.pdf"), tmp_path)

    assert stored.endswith(".pdf") and len(stored) == 36 and "CV" not in stored
    assert (tmp_path / "cvs" / stored).read_bytes() == pdf_bytes
    assert shown == "My_CV_2026.pdf"


def test_docx_is_accepted(tmp_path, docx_bytes):
    stored, shown = save_cv(_file(docx_bytes, "resume.docx"), tmp_path)

    assert stored.endswith(".docx") and shown == "resume.docx"


def test_file_type_comes_from_content_not_from_the_name(tmp_path, docx_bytes):
    stored, shown = save_cv(_file(docx_bytes, "actually-word.pdf"), tmp_path)

    assert stored.endswith(".docx") and shown.endswith(".docx")


def test_display_name_cannot_contain_path_parts(tmp_path, pdf_bytes):
    _, shown = save_cv(_file(pdf_bytes, "../../etc/passwd.pdf"), tmp_path)

    assert "/" not in shown and ".." not in shown and shown.endswith(".pdf")


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"plain text cv",
        b"<?php system($_GET['c']); ?>",
        b"MZ\x90\x00\x03\x00\x00\x00",  # a Windows program
        b"%PDF-1.4 but it never ends properly",
        b"\xd0\xcf\x11\xe0" + b"0" * 100,  # old .doc format is not accepted
        b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
    ],
)
def test_other_files_are_rejected_and_nothing_is_stored(tmp_path, payload):
    with pytest.raises(UploadError):
        save_cv(_file(payload, "cv.pdf"), tmp_path)

    assert list(Path(tmp_path).rglob("*.*")) == []


def test_zip_that_is_not_a_word_document_is_rejected(tmp_path):
    with pytest.raises(UploadError):
        save_cv(_file(_zip({"notes.txt": "hello"}), "cv.docx"), tmp_path)
    with pytest.raises(UploadError):
        save_cv(_file(b"PK\x03\x04 this is not really a zip file", "cv.docx"), tmp_path)


def test_zip_bombs_are_rejected(tmp_path):
    bomb = _zip(
        {
            "[Content_Types].xml": "<Types/>",
            "word/document.xml": "<d/>",
            "word/big.bin": "0" * (60 * 1024 * 1024),
        }
    )
    assert len(bomb) < 2 * 1024 * 1024  # small to upload, huge when unpacked

    with pytest.raises(UploadError):
        save_cv(_file(bomb, "cv.docx"), tmp_path)


def test_files_over_two_megabytes_are_rejected(tmp_path, pdf_bytes):
    with pytest.raises(UploadError, match="smaller than 2 MB"):
        save_cv(_file(pdf_bytes + b"0" * (2 * 1024 * 1024), "big.pdf"), tmp_path)


def test_delete_cv_only_touches_the_cv_folder(tmp_path, pdf_bytes):
    stored, _ = save_cv(_file(pdf_bytes), tmp_path)
    outside = tmp_path / "keep.txt"
    outside.write_text("keep")

    delete_cv("../keep.txt", tmp_path)
    assert outside.exists()
    delete_cv(stored, tmp_path)
    assert not (tmp_path / "cvs" / stored).exists()
    delete_cv(None, tmp_path)  # harmless


def test_salary_and_stipend_text():
    assert salary_range(80000, 120000) == "PKR 80,000 to 120,000 per month"
    assert salary_range(80000, None) == "From PKR 80,000 per month"
    assert salary_range(None, 120000) == "Up to PKR 120,000 per month"
    assert salary_range(None, None) == "Salary not stated"
    assert stipend_text(25000) == "PKR 25,000 per month"
    assert stipend_text(None) == "Unpaid or not stated"


def test_notification_links_must_stay_on_the_site(app, make_user):
    user_id = make_user("n@example.com")

    assert (
        notify(user_id, "Hi", "x", link="/student/applications").link
        == "/student/applications"
    )
    for bad in (
        "https://evil.example.com",
        "//evil.example.com",
        "javascript:alert(1)",
    ):
        assert notify(user_id, "Hi", "x", link=bad).link is None
