"""
Vignettes des photos (audit d'architecture, FRONT-7 ; architecture.md § 15.AR) : les colonnes
`photo_128` et `photo_128_version` des enseignants, des élèves et des personnels sont ajoutées par
la mise à niveau automatique du schéma ; ce script calcule la vignette des photos déjà enregistrées.
Une photo que Pillow ne sait pas lire reste sans vignette : l'avatar montre les initiales.
"""
from backend.app.core.images import backfill_thumbnails


def migrate(db, installed_version):
    from backend.app.modules.base_school.models.non_teaching_staff import NonTeachingStaff
    from backend.app.modules.base_school.models.student import Student
    from backend.app.modules.base_school.models.teacher import Teacher

    connection = db.connection()
    for model in (Teacher, Student, NonTeachingStaff):
        backfill_thumbnails(connection, model)
