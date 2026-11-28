import React, { useState } from 'react';
import { RoundRecord } from '../types';

interface Props {
  rounds: RoundRecord[];
  totalRounds: number;
}

export const MetricsChart: React.FC<Props> = ({ rounds, totalRounds }) => {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const width = 520;
  const height = 168;
  const padL = 38;
  const padR = 16;
  const padT = 14;
  const padB = 26;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const maxX = Math.max(totalRounds, rounds.length, 2);
  const xFor = (roundNum: number) =>
    padL + ((roundNum - 1) / Math.max(maxX - 1, 1)) * plotW;
  const yFor = (val: number) => padT + (1 - Math.max(0, Math.min(1, val))) * plotH;

  const buildPath = (getter: (r: RoundRecord) => number) =>
    rounds
      .map((r, i) => `${i === 0 ? 'M' : 'L'} ${xFor(r.round).toFixed(1)} ${yFor(getter(r)).toFixed(1)}`)
      .join(' ');

  const preF1Path = buildPath((r) => r.pre_patch_round_metrics.f1);
  const postF1Path = buildPath((r) => r.post_patch_round_metrics.f1);
  const vaultF1Path = buildPath((r) => r.post_patch_vault_metrics.f1);

  const activeRound = hoverIdx !== null ? rounds[hoverIdx] : rounds[rounds.length - 1];

  return (
    <div className="rounded-2xl border border-[#E3E8EF] bg-white p-5 shadow-[0_1px_2px_rgba(16,24,40,0.03)]">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs font-medium text-[#5F6368]">F1 Score Trajectory</span>
        <div className="flex items-center gap-4 text-[11px] text-[#5F6368]">
          <span className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-[#0B57D0]" /> Vault F1
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-[#137333]" /> Post-Patch
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-0.5 w-3 border-t-2 border-dashed border-[#C5221F]" /> Pre-Patch
          </span>
        </div>
      </div>

      <svg viewBox={`0 0 ${width} ${height}`} className="w-full overflow-visible">
        {[0, 0.5, 1.0].map((tick) => (
          <g key={tick}>
            <line
              x1={padL}
              x2={width - padR}
              y1={yFor(tick)}
              y2={yFor(tick)}
              stroke="#F1F3F4"
              strokeWidth={1}
            />
            <text
              x={padL - 8}
              y={yFor(tick) + 3}
              textAnchor="end"
              className="fill-[#80868B] text-[10px]"
            >
              {(tick * 100).toFixed(0)}%
            </text>
          </g>
        ))}

        {Array.from({ length: maxX }, (_, i) => i + 1).map((rNum) => (
          <text
            key={rNum}
            x={xFor(rNum)}
            y={height - 6}
            textAnchor="middle"
            className="fill-[#5F6368] text-[10px] font-medium"
          >
            R{rNum}
          </text>
        ))}

        {rounds.length > 1 && (
          <>
            <path
              d={preF1Path}
              fill="none"
              stroke="#C5221F"
              strokeOpacity={0.65}
              strokeWidth={1.5}
              strokeDasharray="4 4"
            />
            <path d={postF1Path} fill="none" stroke="#137333" strokeWidth={1.75} />
            <path d={vaultF1Path} fill="none" stroke="#0B57D0" strokeWidth={2.5} />
          </>
        )}

        {rounds.map((r, idx) => (
          <g
            key={r.round}
            className="cursor-pointer"
            onMouseEnter={() => setHoverIdx(idx)}
            onMouseLeave={() => setHoverIdx(null)}
          >
            <circle
              cx={xFor(r.round)}
              cy={yFor(r.pre_patch_round_metrics.f1)}
              r={3}
              fill="#C5221F"
            />
            <circle
              cx={xFor(r.round)}
              cy={yFor(r.post_patch_round_metrics.f1)}
              r={3.5}
              fill="#137333"
            />
            <circle
              cx={xFor(r.round)}
              cy={yFor(r.post_patch_vault_metrics.f1)}
              r={4.5}
              fill={r.escalated_to_carbon ? '#B06000' : '#0B57D0'}
              stroke="#FFFFFF"
              strokeWidth={1.5}
            />
          </g>
        ))}

        {rounds.length === 0 && (
          <text
            x={width / 2}
            y={height / 2}
            textAnchor="middle"
            className="fill-[#80868B] text-xs"
          >
            Run a preset above to plot live F1 trajectory
          </text>
        )}
      </svg>

      {activeRound && (
        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#F8FAFD] px-3.5 py-2 text-[11px] text-[#5F6368]">
          <span className="font-medium text-[#1F1F1F]">
            Round {activeRound.round} · {activeRound.defender_model}
          </span>
          <div className="flex flex-wrap gap-3">
            <span>
              Pre: <strong className="text-[#C5221F]">{(activeRound.pre_patch_round_metrics.f1 * 100).toFixed(0)}%</strong>
            </span>
            <span>
              Post: <strong className="text-[#137333]">{(activeRound.post_patch_round_metrics.f1 * 100).toFixed(0)}%</strong>
            </span>
            <span>
              Vault F1: <strong className="text-[#0B57D0]">{(activeRound.post_patch_vault_metrics.f1 * 100).toFixed(1)}%</strong>
            </span>
          </div>
        </div>
      )}
    </div>
  );
};
