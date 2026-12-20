from flask_wtf import FlaskForm
from wtforms import FloatField
from wtforms.validators import InputRequired, NumberRange

WEIGHT_TOLERANCE = 0.001
_RANGE = NumberRange(0, 1, message="Enter a number between 0 and 1.")


class EngineWeightsForm(FlaskForm):
    skill_match = FloatField(
        "Technical skills", validators=[InputRequired("Enter a weight."), _RANGE]
    )
    interest_match = FloatField(
        "Interests", validators=[InputRequired("Enter a weight."), _RANGE]
    )
    degree_relevance = FloatField(
        "Degree relevance", validators=[InputRequired("Enter a weight."), _RANGE]
    )
    soft_skill_match = FloatField(
        "Soft skills", validators=[InputRequired("Enter a weight."), _RANGE]
    )
    preferred_field_match = FloatField(
        "Preferred field", validators=[InputRequired("Enter a weight."), _RANGE]
    )

    FIELDS = (
        "skill_match",
        "interest_match",
        "degree_relevance",
        "soft_skill_match",
        "preferred_field_match",
    )

    def validate(self, extra_validators=None):
        if not super().validate(extra_validators):
            return False
        total = sum(self[name].data for name in self.FIELDS)
        if abs(total - 1.0) > WEIGHT_TOLERANCE:
            self.skill_match.errors = [
                *self.skill_match.errors,
                f"The weights add up to {total:.3f}; they must add up to 1.00.",
            ]
            return False
        return True
