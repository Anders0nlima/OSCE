import type { ChecklistBlock } from "../types/osce";

export interface ClientScoreSummary {
  rawScore: number;
  finalScore: number;
  eliminated: boolean;
}

/** Calcula a nota da estacao no navegador espelhando exatamente o motor do servidor. */
export function computeClientStationScore(
  blocks: ChecklistBlock[],
  answers: Record<string, string>,
  floorAtZero: boolean
): ClientScoreSummary {
  let eliminated = false;
  let rawTotal = 0;

  for (const block of blocks) {
    let blockSum = 0;
    for (const item of block.items) {
      if (item.is_annulled) continue;
      const selectedId = answers[String(item.id)];
      if (!selectedId) continue;

      if (item.eliminatory_option_id && selectedId === item.eliminatory_option_id) {
        eliminated = true;
      }

      const opt = item.options.find((o) => o.id === selectedId);
      if (opt) {
        blockSum += Number(opt.points) || 0;
      }
    }

    if (block.max_score !== null && block.max_score !== undefined && blockSum > block.max_score) {
      blockSum = block.max_score;
    }
    rawTotal += blockSum;
  }

  rawTotal = Math.round(rawTotal * 10000) / 10000;
  if (eliminated) {
    return { rawScore: rawTotal, finalScore: 0, eliminated: true };
  }

  const finalScore = floorAtZero ? Math.max(0, rawTotal) : rawTotal;
  return {
    rawScore: rawTotal,
    finalScore: Math.round(finalScore * 10000) / 10000,
    eliminated: false,
  };
}
