from dataclasses import dataclass
from typing import Iterable

from app.models.exam import GradingRule


@dataclass
class StationScoreResult:
    raw_score: float
    final_score: float
    eliminated: bool
    block_scores: dict[int, float]


def calculate_block_max_score(items: Iterable[object]) -> float:
    """Calcula a pontuacao maxima teorica de um bloco (sem aplicar o teto)."""
    total = 0.0
    for item in items:
        if getattr(item, "is_annulled", False):
            continue
        options = getattr(item, "options", []) or []
        best = max((float(opt.get("points", 0.0)) for opt in options), default=0.0)
        if best > 0:
            total += best
    return round(total, 4)


def calculate_station_max_score(blocks: Iterable[object]) -> float:
    """Calcula a pontuacao maxima da estacao considerando tetos por bloco."""
    total = 0.0
    for block in blocks:
        block_max = calculate_block_max_score(getattr(block, "items", []) or [])
        cap = getattr(block, "max_score", None)
        if cap is not None:
            block_max = min(block_max, float(cap))
        total += block_max
    return round(total, 4)


def calculate_station_score(
    blocks: Iterable[object],
    answers: dict[str, str],
    floor_at_zero: bool = True,
) -> StationScoreResult:
    """Calcula a nota de uma estacao a partir das respostas marcadas.

    Suporta:
    - opcoes com valores positivos ou negativos (penalidades);
    - teto maximo por bloco (max_score);
    - item eliminatorio (zera toda a estacao se a opcao eliminatoria for marcada);
    - trava de nota minima da estacao em 0,0 (floor_at_zero).
    """
    block_scores: dict[int, float] = {}
    eliminated = False
    raw_total = 0.0

    for block in blocks:
        block_id = int(getattr(block, "id", 0))
        block_sum = 0.0
        for item in getattr(block, "items", []) or []:
            if getattr(item, "is_annulled", False):
                continue

            item_id_str = str(getattr(item, "id"))
            selected_opt_id = answers.get(item_id_str)
            if not selected_opt_id:
                continue

            elim_opt_id = getattr(item, "eliminatory_option_id", None)
            if elim_opt_id and selected_opt_id == elim_opt_id:
                eliminated = True

            for opt in getattr(item, "options", []) or []:
                if opt.get("id") == selected_opt_id:
                    block_sum += float(opt.get("points", 0.0))
                    break

        cap = getattr(block, "max_score", None)
        if cap is not None and block_sum > float(cap):
            block_sum = float(cap)

        block_sum = round(block_sum, 4)
        block_scores[block_id] = block_sum
        raw_total += block_sum

    raw_total = round(raw_total, 4)
    if eliminated:
        return StationScoreResult(
            raw_score=raw_total,
            final_score=0.0,
            eliminated=True,
            block_scores=block_scores,
        )

    final_score = max(0.0, raw_total) if floor_at_zero else raw_total
    return StationScoreResult(
        raw_score=raw_total,
        final_score=round(final_score, 4),
        eliminated=False,
        block_scores=block_scores,
    )


def calculate_final_exam_score(
    station_scores: list[float],
    station_weights: list[float],
    station_max_scores: list[float],
    grading_rule: GradingRule,
    target_scale: float = 10.0,
) -> float:
    """Consolida a nota final do OSCE conforme a regra configurada na prova."""
    if not station_scores:
        return 0.0

    if grading_rule == GradingRule.SUM:
        return round(sum(station_scores), 4)

    if grading_rule == GradingRule.SIMPLE_AVERAGE:
        return round(sum(station_scores) / len(station_scores), 4)

    if grading_rule == GradingRule.WEIGHTED_AVERAGE:
        total_weight = sum(station_weights)
        if total_weight <= 0:
            return 0.0
        weighted = sum(s * w for s, w in zip(station_scores, station_weights))
        return round(weighted / total_weight, 4)

    if grading_rule == GradingRule.PROPORTIONAL_SCALE:
        max_sum = sum(station_max_scores)
        if max_sum <= 0:
            return 0.0
        return round((sum(station_scores) * target_scale) / max_sum, 4)

    return 0.0
