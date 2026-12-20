import io

import pytest
from pypdf import PdfReader

from app.services.cv import CvData
from app.services.cv_pdf import render_cv_pdf, safe


def _text(pdf: bytes) -> str:
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(pdf)).pages)


def _full():
    return CvData(
        name="Sara Khan",
        email="sara@example.com",
        phone="0300 1234567",
        summary="Keen graduate.",
        education=[
            {
                "title": "BS Computer Science",
                "place": "FAST University",
                "years": "2022 - 2026",
            }
        ],
        technical_skills=["Python (Advanced)", "SQL (Basic)"],
        soft_skills=["Teamwork (Intermediate)"],
        experience=[
            {
                "title": "Intern",
                "place": "Acme",
                "years": "Jun 2025 - Aug 2025",
                "description": "Built features",
            }
        ],
        projects=[
            {
                "title": "CareerGuide",
                "description": "A career app",
                "link": "https://example.com/p",
            }
        ],
        certifications=[
            {"title": "Data Analytics", "place": "Google", "years": "2025"}
        ],
    )


def test_pdf_is_valid_and_contains_every_section():
    pdf = render_cv_pdf(_full())
    text = _text(pdf)

    assert pdf.startswith(b"%PDF-") and len(PdfReader(io.BytesIO(pdf)).pages) == 1
    for expected in (
        "Sara Khan",
        "sara@example.com | 0300 1234567",
        "CAREER OBJECTIVE",
        "Keen graduate.",
        "EDUCATION",
        "BS Computer Science",
        "FAST University | 2022 - 2026",
        "SKILLS",
        "Technical: Python (Advanced), SQL (Basic)",
        "Soft skills: Teamwork (Intermediate)",
        "WORK EXPERIENCE",
        "Intern",
        "Acme | Jun 2025 - Aug 2025",
        "Built features",
        "PROJECTS",
        "CareerGuide",
        "https://example.com/p",
        "A career app",
        "CERTIFICATIONS",
        "Data Analytics",
        "Google | 2025",
    ):
        assert expected in text, expected


def test_sections_without_data_are_left_out():
    text = _text(
        render_cv_pdf(
            CvData(
                name="Sara",
                email="s@x.com",
                phone="",
                summary="",
                education=[{"title": "BS", "place": "FAST", "years": ""}],
            )
        )
    )

    assert (
        "EDUCATION" in text
        and "PROJECTS" not in text
        and "SKILLS" not in text
        and "CAREER OBJECTIVE" not in text
    )


def test_an_empty_cv_still_produces_a_pdf_with_a_note():
    text = _text(
        render_cv_pdf(
            CvData(name="Empty Person", email="e@x.com", phone="", summary="")
        )
    )

    assert "Empty Person" in text and "no content yet" in text


NASTY = "<b>bold <font color=red>red </para> & <<< >>> <img src='file:///etc/passwd'/> <a href='x'>l</a> %s {x} \\ &amp; &lt;"


def test_markup_in_user_text_is_printed_literally_never_interpreted():
    data = CvData(
        name=NASTY,
        email="a@b.c",
        phone="",
        summary=NASTY,
        experience=[
            {"title": NASTY, "place": NASTY, "years": NASTY, "description": NASTY}
        ],
    )
    text = _text(render_cv_pdf(data))

    assert "<b>bold <font color=red>red </para>" in text
    assert (
        "<img src='file:///etc/passwd'/>" in text and "&amp;" in text and "&lt;" in text
    )
    assert "root:" not in text  # nothing was read from the server's files


def test_control_characters_do_not_break_the_pdf():
    data = CvData(
        name="Name\x00With\x07Controls",
        email="a@b.c",
        phone="",
        summary="Line one\nLine two\x1b[31m",
    )
    text = _text(render_cv_pdf(data))

    assert "NameWithControls" in text and "Line one" in text and "Line two" in text


def test_very_long_input_paginates_and_unbroken_words_do_not_crash():
    long = CvData(
        name="Long",
        email="l@x.com",
        phone="",
        summary="word " * 300,
        experience=[
            {
                "title": f"Role {i}",
                "place": "Org",
                "years": "2020 - 2021",
                "description": "text " * 150,
            }
            for i in range(10)
        ],
        projects=[{"title": "Unbroken", "description": "A" * 600, "link": ""}],
    )
    pdf = render_cv_pdf(long)

    assert len(PdfReader(io.BytesIO(pdf)).pages) >= 2 and "Role 9" in _text(pdf)


def test_characters_the_font_cannot_draw_become_question_marks():
    assert safe("محمد Ali") == "???? Ali"
    assert (
        safe("Café – “quoted”") == "Café – “quoted”"
    )  # Windows-1252 punctuation is fine


def test_safe_escapes_and_keeps_line_breaks():
    assert safe("a < b & c > d") == "a &lt; b &amp; c &gt; d"
    assert safe("one\ntwo") == "one<br/>two"
    assert safe(None) == "" and safe(2026) == "2026"


@pytest.mark.parametrize("name", ["", "   ", "A" * 300])
def test_odd_names_do_not_crash(name):
    assert render_cv_pdf(
        CvData(name=name, email="a@b.c", phone="", summary="")
    ).startswith(b"%PDF-")
