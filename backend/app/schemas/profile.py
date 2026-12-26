from typing import Literal

from pydantic import BaseModel, Field, model_validator

Profile = Literal["law_student", "legal_professional", "academic", "business", "citizen", "other"]
StudyLevel = Literal["bachelor", "master", "doctorate", "exam"]
Goal = Literal["rights", "study", "research", "documents", "procedures"]


class ProfileRequest(BaseModel):
    """Onboarding answers. Labels live in frontend/lib/profile.ts."""
    profile: Profile
    study_level: StudyLevel | None = None
    goals: list[Goal] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def only_students_have_a_level(self):
        # The form can still hold a level picked before the profile changed.
        if self.profile != "law_student":
            self.study_level = None
        self.goals = list(dict.fromkeys(self.goals))
        return self
