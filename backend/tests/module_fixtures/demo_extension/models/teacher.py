from sqlalchemy import String
from sqlalchemy.orm import mapped_column

from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.teacher import Teacher


class TeacherBadge(ModelExtension):
    __extends__ = Teacher

    badge_number = mapped_column(String(20), nullable=True, info={"label": "N° de badge", "after": "email"})
