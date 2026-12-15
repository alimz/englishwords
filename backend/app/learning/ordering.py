from collections.abc import Callable, Iterable
from dataclasses import dataclass
from math import log
from random import random

from app.schemas import Status


@dataclass(frozen=True)
class Candidate:
    magnet_id: int
    status: Status
    exposures: int


def weighted_order(
    candidates: Iterable[Candidate], draw: Callable[[], float] = random
) -> list[int]:
    """Retain ascending U^(1/weight), using its logarithm for stable comparison."""

    def priority(candidate: Candidate) -> tuple[float, int]:
        if candidate.exposures < 0:
            raise ValueError("Exposure count must be nonnegative")
        value = draw()
        if not 0 <= value < 1:
            raise ValueError("Random draw must be in [0, 1)")
        score = (
            log(value) / (candidate.status + candidate.exposures * 0.1) if value else float("-inf")
        )
        return score, candidate.magnet_id

    return [candidate.magnet_id for candidate in sorted(candidates, key=priority)]
