from typing import Optional

from timefold.solver.config import TerminationConfig, Duration, TerminationCompositionStyle

from backend.app.modules.timetable_solver.models.engine_protocol import TerminationPolicy


def to_timefold_termination_config(policy: TerminationPolicy) -> TerminationConfig:
    """
    Traduit un `TerminationPolicy` neutre (engine_protocol.py) vers le `TerminationConfig` Timefold
    — partagé par les deux domaines (course_placement_adapter.py, classroom_assignment_adapter.py) :
    rien dans cette traduction n'est spécifique à l'un ou l'autre, c'est entièrement une question de
    « comment Timefold exprime un budget de résolution », jamais appelée en dehors de
    timefold_engine/.

    `best_score_feasible=True` (/course-placement) : s'arrête à la 1ère solution faisable OU au
    plafond de durée, le premier atteint. `best_score_feasible=False` (/classroom-assignment,
    /optimize) : PAS de best_score_feasible (on veut le budget de calcul complet, pas le premier
    arrêt venu), juste une durée max et une durée sans amélioration.
    """
    if policy.best_score_feasible:
        # Placement d'une sélection : arrêt aussi « sans amélioration » (unimproved_spent_limit_
        # seconds), le premier des trois atteint — une sélection qui ne peut pas tout placer
        # n'atteint jamais la 1ère solution faisable.
        terminations = [
            TerminationConfig(best_score_feasible=True),
            TerminationConfig(spent_limit=Duration(seconds=policy.spent_limit_seconds)),
        ]
        if policy.unimproved_spent_limit_seconds:
            terminations.append(TerminationConfig(unimproved_spent_limit=Duration(seconds=policy.unimproved_spent_limit_seconds)))
        return TerminationConfig(
            best_score_feasible=True,
            termination_config_list=terminations,
            termination_composition_style=TerminationCompositionStyle.OR,
        )
    return TerminationConfig(
        spent_limit=Duration(seconds=policy.spent_limit_seconds),
        unimproved_spent_limit=Duration(seconds=policy.unimproved_spent_limit_seconds) if policy.unimproved_spent_limit_seconds else None,
    )
