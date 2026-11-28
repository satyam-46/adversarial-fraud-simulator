import React from 'react';
import { FraudRule } from '../types';

interface Props {
  previousRules: FraudRule[];
  patchedRules: FraudRule[];
  hitCounts?: Record<string, number>;
}

export const RuleDiffPanel: React.FC<Props> = ({
  previousRules,
  patchedRules,
  hitCounts = {},
}) => {
  const prevMap = new Map(previousRules.map((r) => [r.rule_id, r]));

  return (
    <div className="rounded-2xl border border-[#E3E8EF] bg-white p-5 shadow-[0_1px_2px_rgba(16,24,40,0.03)]">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h4 className="text-sm font-semibold text-[#1F1F1F]">
            Active Detection Rules ({patchedRules.length})
          </h4>
          <p className="text-xs text-[#5F6368]">
            Deterministic Python AST allowlist · zero arbitrary eval()
          </p>
        </div>
      </div>

      <div className="space-y-3">
        {patchedRules.map((rule) => {
          const prev = prevMap.get(rule.rule_id);
          const isNew = !prev;
          const isModified =
            prev &&
            (prev.expression !== rule.expression ||
              prev.false_positive_guard !== rule.false_positive_guard);
          const hits = hitCounts[rule.rule_id] ?? 0;

          return (
            <div
              key={rule.rule_id}
              className="rounded-xl border border-[#E8EAED] bg-[#F8FAFD] p-4 transition"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs font-semibold text-[#1F1F1F]">
                    {rule.rule_id}
                  </span>
                  <span className="text-xs text-[#5F6368]">· {rule.name}</span>
                  {isNew && (
                    <span className="rounded-full bg-[#E6F4EA] px-2.5 py-0.5 text-[10px] font-medium text-[#137333]">
                      New
                    </span>
                  )}
                  {isModified && (
                    <span className="rounded-full bg-[#FEF7E0] px-2.5 py-0.5 text-[10px] font-medium text-[#B06000]">
                      Updated
                    </span>
                  )}
                </div>
                <span className="text-[11px] font-medium text-[#5F6368]">
                  {hits} matches
                </span>
              </div>

              {isModified && prev && (
                <div className="mb-1.5 rounded-lg bg-[#FCE8E6]/60 px-3 py-1.5 font-mono text-[11px] text-[#C5221F] line-through">
                  {prev.expression}
                </div>
              )}

              <div className="rounded-lg bg-white border border-[#E3E8EF] px-3 py-2 font-mono text-xs text-[#0B57D0] break-words">
                {rule.expression}
              </div>

              <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
                {rule.false_positive_guard ? (
                  <span className="inline-flex items-center rounded-full bg-[#E6F4EA] px-2.5 py-0.5 font-mono text-[11px] text-[#137333]">
                    Guard: {rule.false_positive_guard}
                  </span>
                ) : (
                  <span className="text-[11px] text-[#80868B]">No separate guard</span>
                )}
                <span className="text-xs text-[#5F6368]">{rule.rationale}</span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
