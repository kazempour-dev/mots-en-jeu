"""The ways to play a game, and what each one changes."""

from enum import StrEnum

from apps.games.domain.scoring import Weights


class Mode(StrEnum):
    CLASSIQUE = "classique"
    PRECISION = "precision"
    EQUIPES = "equipes"
    EVALUATION = "evaluation"

    @property
    def label(self) -> str:
        return {"precision": "Précision", "equipes": "Équipes", "evaluation": "Évaluation"}.get(
            self.value, self.value.capitalize()
        )

    @property
    def rewards_speed(self) -> bool:
        return self in (Mode.CLASSIQUE, Mode.EQUIPES)

    @property
    def is_competitive(self) -> bool:
        """An assessment has no ranking, no points to see and no answer before the end."""
        return self is not Mode.EVALUATION


def weights_for(mode: Mode, weights: Weights) -> Weights:
    """Without points for speed, their share goes to the answer itself."""
    if mode.rewards_speed:
        return weights
    return Weights(base=weights.base + weights.speed, speed=0, accuracy=weights.accuracy)
