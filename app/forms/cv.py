from flask_wtf import FlaskForm
from wtforms import IntegerField, StringField, TextAreaField
from wtforms.validators import (
    DataRequired,
    Length,
    NumberRange,
    Optional,
    Regexp,
    ValidationError,
)


class SummaryForm(FlaskForm):
    summary = TextAreaField(
        "Career objective",
        validators=[
            Optional(),
            Length(max=600, message="Keep your objective under 600 characters."),
        ],
        render_kw={
            "rows": 4,
            "placeholder": "Two or three sentences about the role you want and what you offer.",
        },
    )


class CvEducationForm(FlaskForm):
    institution = StringField(
        "Institution", validators=[DataRequired(), Length(max=150)]
    )
    degree = StringField("Degree", validators=[DataRequired(), Length(max=150)])
    start_year = IntegerField(
        "Start year", validators=[Optional(), NumberRange(1950, 2100)]
    )
    end_year = IntegerField(
        "End year", validators=[Optional(), NumberRange(1950, 2100)]
    )

    def validate_end_year(self, field):
        if field.data and self.start_year.data and field.data < self.start_year.data:
            raise ValidationError("End year cannot be before the start year.")


class ExperienceForm(FlaskForm):
    position = StringField("Position", validators=[DataRequired(), Length(max=150)])
    organization = StringField(
        "Organization", validators=[DataRequired(), Length(max=150)]
    )
    start_date = StringField(
        "From",
        validators=[Optional(), Length(max=30)],
        render_kw={"placeholder": "Jun 2025"},
    )
    end_date = StringField(
        "To",
        validators=[Optional(), Length(max=30)],
        render_kw={"placeholder": "Aug 2025 or Present"},
    )
    description = TextAreaField(
        "What you did", validators=[Optional(), Length(max=1000)], render_kw={"rows": 3}
    )


class ProjectForm(FlaskForm):
    name = StringField("Project name", validators=[DataRequired(), Length(max=150)])
    description = TextAreaField(
        "Description", validators=[Optional(), Length(max=800)], render_kw={"rows": 3}
    )
    link = StringField(
        "Link (optional)",
        validators=[
            Optional(),
            Length(max=255),
            Regexp(
                r"^https?://[^\s<>\"']+$",
                message="Enter a link starting with http:// or https://",
            ),
        ],
        render_kw={"placeholder": "https://github.com/you/project"},
    )


class CertificationForm(FlaskForm):
    name = StringField("Certificate", validators=[DataRequired(), Length(max=150)])
    issuer = StringField("Issued by", validators=[Optional(), Length(max=150)])
    year = IntegerField("Year", validators=[Optional(), NumberRange(1950, 2100)])


SECTION_FORMS = {
    "education": CvEducationForm,
    "experience": ExperienceForm,
    "projects": ProjectForm,
    "certifications": CertificationForm,
}
