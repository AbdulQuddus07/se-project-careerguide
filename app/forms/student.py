from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField, FileRequired
from wtforms import IntegerField, SelectField, StringField, TextAreaField
from wtforms.fields.choices import SelectChoice
from wtforms.validators import (
    DataRequired,
    Length,
    NumberRange,
    Optional,
    Regexp,
    ValidationError,
)

from app.constants import PROFICIENCY_LEVELS
from app.utils.uploads import ALLOWED_EXTENSIONS


class ProfileForm(FlaskForm):
    name = StringField("Full name", validators=[DataRequired(), Length(min=2, max=120)])
    phone = StringField(
        "Phone number",
        validators=[
            Optional(),
            Regexp(r"^\+?[0-9][0-9\s\-]{6,18}$", message="Enter a valid phone number."),
        ],
        render_kw={"autocomplete": "tel", "placeholder": "+92 300 1234567"},
    )
    university = StringField("University", validators=[Optional(), Length(max=150)])
    degree = StringField("Degree", validators=[Optional(), Length(max=150)])
    preferred_field = SelectField(
        "Preferred career field",
        validators=[Optional()],
        choices=[SelectChoice("", "Select a field")],
    )
    interests = StringField(
        "Interests",
        validators=[Optional(), Length(max=300)],
        render_kw={"placeholder": "web, data, security"},
    )
    experience = TextAreaField(
        "Experience",
        validators=[Optional(), Length(max=2000)],
        render_kw={
            "rows": 4,
            "placeholder": "Internships, projects, part-time work. Write 'None yet' if you are just starting.",
        },
    )


class EducationForm(FlaskForm):
    institution = StringField(
        "Institution", validators=[DataRequired(), Length(max=150)]
    )
    degree = StringField("Degree", validators=[DataRequired(), Length(max=150)])
    field_of_study = StringField(
        "Field of study", validators=[Optional(), Length(max=150)]
    )
    start_year = IntegerField(
        "Start year", validators=[Optional(), NumberRange(1950, 2100)]
    )
    end_year = IntegerField(
        "End year", validators=[Optional(), NumberRange(1950, 2100)]
    )

    def validate_end_year(self, field):
        if field.data and self.start_year.data and field.data < self.start_year.data:
            raise ValidationError("End year cannot be before the start year.")


class SkillForm(FlaskForm):
    skill_id = SelectField("Skill", coerce=int, validators=[DataRequired()])
    proficiency = SelectField(
        "Level",
        coerce=int,
        choices=[
            SelectChoice(level, f"{level} - {label}")
            for level, label in PROFICIENCY_LEVELS.items()
        ],
        default=3,
    )


class PhotoForm(FlaskForm):
    photo = FileField(
        "Profile photo",
        validators=[
            FileRequired("Please choose an image."),
            FileAllowed(
                ALLOWED_EXTENSIONS, "Only JPG, PNG or WebP images are allowed."
            ),
        ],
    )
