from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import BooleanField, IntegerField, SelectField, StringField, TextAreaField
from wtforms.fields.choices import SelectChoice
from wtforms.validators import (
    DataRequired,
    Length,
    NumberRange,
    Optional,
    ValidationError,
)

from app.constants import EXPERIENCE_LEVELS, JOB_TYPES
from app.utils.uploads import CV_EXTENSIONS

_DESCRIPTION = [
    DataRequired(),
    Length(min=30, max=5000, message="Describe the role in 30 to 5000 characters."),
]


def _choices(values):
    return [SelectChoice(value, value.replace("-", " ").title()) for value in values]


class _ListingBase(FlaskForm):
    title = StringField("Title", validators=[DataRequired(), Length(min=3, max=150)])
    category = SelectField("Category", validators=[DataRequired("Choose a category.")])
    location = StringField(
        "Location",
        validators=[DataRequired(), Length(max=100)],
        render_kw={"placeholder": "Karachi, Lahore, Remote"},
    )
    description = TextAreaField(
        "Description", validators=_DESCRIPTION, render_kw={"rows": 6}
    )
    requirements = TextAreaField(
        "Requirements", validators=[Optional(), Length(max=3000)], render_kw={"rows": 4}
    )


class JobForm(_ListingBase):
    job_type = SelectField("Job type", choices=_choices(JOB_TYPES))
    experience_level = SelectField(
        "Experience level", choices=_choices(EXPERIENCE_LEVELS)
    )
    salary_min = IntegerField(
        "Minimum salary (PKR per month)",
        validators=[Optional(), NumberRange(0, 10_000_000)],
    )
    salary_max = IntegerField(
        "Maximum salary (PKR per month)",
        validators=[Optional(), NumberRange(0, 10_000_000)],
    )

    def validate_salary_max(self, field):
        if (
            field.data is not None
            and self.salary_min.data is not None
            and field.data < self.salary_min.data
        ):
            raise ValidationError("Maximum salary cannot be lower than the minimum.")


class InternshipForm(_ListingBase):
    duration_months = IntegerField(
        "Duration (months)", validators=[Optional(), NumberRange(1, 24)]
    )
    stipend = IntegerField(
        "Monthly stipend (PKR)", validators=[Optional(), NumberRange(0, 1_000_000)]
    )


class ApplyForm(FlaskForm):
    cover_note = TextAreaField(
        "Cover note (optional)",
        validators=[Optional(), Length(max=1500)],
        render_kw={"rows": 4, "placeholder": "Why are you a good fit?"},
    )
    cv = FileField(
        "Your CV (PDF or Word .docx, up to 2 MB)",
        validators=[
            FileAllowed(CV_EXTENSIONS, "Only PDF or Word (.docx) files are allowed.")
        ],
    )
    use_built_cv = BooleanField("Use my CV from the CV builder")

    def validate(self, extra_validators=None):
        if not super().validate(extra_validators):
            return False
        has_file = bool(self.cv.data and getattr(self.cv.data, "filename", ""))
        if self.use_built_cv.data and has_file:
            self.cv.errors = [
                *self.cv.errors,
                "Choose either an uploaded file or your built CV, not both.",
            ]
            return False
        if not self.use_built_cv.data and not has_file:
            self.cv.errors = [*self.cv.errors, "Please attach your CV."]
            return False
        return True
