from backend.app.core.modules import ModelExtension
from backend.app.modules.timetable_preparation.wizards.course_generation import WizardCourseGeneration


class WizardCourseGenerationSts(ModelExtension):
    __extends__ = WizardCourseGeneration

    @classmethod
    def _course_vals_from_service(cls, service, **kwargs) -> dict:
        # L'exclusion de la remontée STS du service est recopiée sur chaque cours généré, puis
        # reste modifiable cours par cours.
        return {**super()._course_vals_from_service(service, **kwargs), "is_excluded_from_sts": service.is_excluded_from_sts}
