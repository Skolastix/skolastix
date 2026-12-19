"""Masques de périodes des moteurs de résolution, construits sur les DATES des périodes.

Les deux moteurs testent la coexistence de deux éléments (cours, vœu, besoin en salle) dans
l'année avec `periods_overlap(mask_a, mask_b)` : un ET binaire entre deux masques, un masque nul
valant « toute l'année ». Ce test n'est juste que si deux bits distincts désignent toujours deux
morceaux d'année disjoints.

Un bit par période ne le garantit pas : le trimestre 1 et le semestre 1, la période « Année » et le
semestre 2, ou les semestres 1 du collège et du lycée d'une cité scolaire (mêmes dates, deux
périodes distinctes) se recouvrent sans partager de bit. Les moteurs les croyaient donc
incompatibles dans le temps et pouvaient placer une même ressource sur les deux au même créneau,
alors que le placement manuel (`Course.validate_placement_conflicts`) les refuse.

Ici, chaque bit désigne une TRANCHE DE CALENDRIER : l'année est découpée aux dates de début et de
fin de toutes les périodes, et une période allume les bits des tranches qu'elle couvre. Deux
périodes partagent un bit si et seulement si leurs dates se recouvrent. Les moteurs eux-mêmes
(`periods_overlap` en Python et en Rust) ne changent pas.
"""
from datetime import date, timedelta
from typing import Iterable, Protocol

# Le masque traverse la frontière PyO3 vers un i64 Rust : 63 bits utilisables, le bit de signe
# exclu.
MAX_CALENDAR_SLICES = 63


class _DatedPeriod(Protocol):
    id: int
    start_date: date
    end_date: date


def build_period_masks(periods: Iterable[_DatedPeriod]) -> dict[int, int]:
    """Retourne `{period_id: masque}`, un bit par tranche de calendrier couverte par la période.

    Les bornes sont inclusives (`end_date` est le dernier jour de la période). Les tranches que
    ne couvre aucune période (vacances entre deux périodes d'un découpage non contigu) ne
    reçoivent pas de bit : aucun élément ne peut s'y trouver, elles ne départageraient rien.
    """
    periods = list(periods)
    # Bornes demi-ouvertes [début, lendemain de la fin) : deux périodes contiguës (S1 finit le 31
    # janvier, S2 commence le 1er février) ne partagent aucune tranche.
    boundaries = sorted({p.start_date for p in periods} | {p.end_date + timedelta(days=1) for p in periods})
    slices = [
        (start, end) for start, end in zip(boundaries, boundaries[1:])
        if any(p.start_date <= start and end <= p.end_date + timedelta(days=1) for p in periods)
    ]
    if len(slices) > MAX_CALENDAR_SLICES:
        raise ValueError(
            f"Les périodes découpent l'année en {len(slices)} tranches de calendrier : les moteurs de "
            f"résolution en gèrent au plus {MAX_CALENDAR_SLICES}."
        )
    return {
        p.id: sum(
            1 << i for i, (start, end) in enumerate(slices)
            if p.start_date <= start and end <= p.end_date + timedelta(days=1)
        )
        for p in periods
    }


def combined_period_mask(period_to_mask: dict[int, int], period_ids: Iterable[int]) -> int:
    """Masque d'un élément rattaché à plusieurs périodes : l'union de leurs tranches. Un OU
    binaire et non une somme : deux périodes qui se recouvrent partagent des bits, une somme les
    compterait deux fois et produirait un masque faux."""
    mask = 0
    for period_id in period_ids:
        mask |= period_to_mask.get(period_id, 0)
    return mask
