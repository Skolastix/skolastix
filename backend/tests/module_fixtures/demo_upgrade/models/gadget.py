from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.modules import ModelExtension
from backend.app.models.base import Base
from backend.app.modules.timetable_base.models.material import Material


class DemoGadget(Base):
    __tablename__ = "demo_gadgets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    label: Mapped[str] = mapped_column(String(50), nullable=True)


class DemoUpgradeLog(Base):
    """Trace des scripts joués (installation, migrations), pour les tests."""
    __tablename__ = "demo_upgrade_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event: Mapped[str] = mapped_column(String(100), nullable=False)


class MaterialDemo(ModelExtension):
    __extends__ = Material

    demo_serial = mapped_column(String(30), nullable=True, unique=True, info={"label": "Série démo", "after": "code"})
