import React, { useState } from 'react';
import { CheckCircle2 } from 'lucide-react';
import { EnrichedTransaction } from '../types';

interface Props {
  initialEvaded: EnrichedTransaction[];
  remainingEvaded: EnrichedTransaction[];
  falsePositives: EnrichedTransaction[];
}

export const TransactionTable: React.FC<Props> = ({
  initialEvaded,
  remainingEvaded,
  falsePositives,
}) => {
  const [tab, setTab] = useState<'evaded' | 'fp' | 'residual'>('evaded');

  const rows =
    tab === 'evaded'
      ? initialEvaded
      : tab === 'fp'
      ? falsePositives
      : remainingEvaded;

  return (
    <div className="rounded-2xl border border-[#E3E8EF] bg-white p-5 shadow-[0_1px_2px_rgba(16,24,40,0.03)]">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h4 className="text-sm font-semibold text-[#1F1F1F]">Transaction Inspection</h4>
        <div className="inline-flex rounded-full bg-[#F1F3F4] p-1 text-xs">
          <button
            onClick={() => setTab('evaded')}
            className={`px-3 py-1 rounded-full font-medium transition cursor-pointer ${
              tab === 'evaded'
                ? 'bg-white text-[#1F1F1F] shadow-xs'
                : 'text-[#5F6368] hover:text-[#1F1F1F]'
            }`}
          >
            Pre-Patch Evaded ({initialEvaded.length})
          </button>
          <button
            onClick={() => setTab('residual')}
            className={`px-3 py-1 rounded-full font-medium transition cursor-pointer ${
              tab === 'residual'
                ? 'bg-white text-[#1F1F1F] shadow-xs'
                : 'text-[#5F6368] hover:text-[#1F1F1F]'
            }`}
          >
            Post-Patch Missed ({remainingEvaded.length})
          </button>
          <button
            onClick={() => setTab('fp')}
            className={`px-3 py-1 rounded-full font-medium transition cursor-pointer ${
              tab === 'fp'
                ? 'bg-white text-[#1F1F1F] shadow-xs'
                : 'text-[#5F6368] hover:text-[#1F1F1F]'
            }`}
          >
            False Alarms ({falsePositives.length})
          </button>
        </div>
      </div>

      {rows.length === 0 ? (
        <div className="flex items-center justify-center gap-2 rounded-xl bg-[#F8FAFD] py-8 text-xs text-[#137333]">
          <CheckCircle2 className="h-4 w-4" />
          {tab === 'evaded'
            ? 'Active rules caught 100% of test transactions before patching.'
            : tab === 'residual'
            ? 'Zero residual missed items — Defender patch covered every case.'
            : 'Zero collateral false positives on legitimate traffic.'}
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E8EAED] text-[11px] font-medium text-[#5F6368]">
                <th className="pb-2.5 pr-4">Transaction</th>
                <th className="pb-2.5 pr-4">Route</th>
                <th className="pb-2.5 pr-4">Amount</th>
                <th className="pb-2.5">Computed Graph &amp; Velocity Signals</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F3F4]">
              {rows.map((tx) => (
                <tr key={tx.tx_id} className="hover:bg-[#F8FAFD] transition">
                  <td className="py-3 pr-4 align-top">
                    <div className="font-mono font-medium text-[#1F1F1F]">{tx.tx_id}</div>
                    <span
                      className={`inline-block mt-1 rounded-full px-2 py-0.5 text-[10px] font-medium ${
                        tx.is_fraud
                          ? 'bg-[#FCE8E6] text-[#C5221F]'
                          : 'bg-[#E8F0FE] text-[#0B57D0]'
                      }`}
                    >
                      {tx.attack_tag}
                    </span>
                  </td>
                  <td className="py-3 pr-4 align-top font-mono text-[11px] text-[#3C4043]">
                    <div>{tx.sender_id}</div>
                    <div className="text-[#80868B]">→ {tx.receiver_id}</div>
                  </td>
                  <td className="py-3 pr-4 align-top">
                    <div className="font-semibold text-[#1F1F1F]">
                      ${tx.amount.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                    </div>
                    <div className="text-[11px] text-[#5F6368]">{tx.channel}</div>
                  </td>
                  <td className="py-3 align-top">
                    <div className="flex flex-wrap gap-1.5">
                      {tx.in_2hop_cycle && (
                        <span className="rounded-full bg-[#FCE8E6] px-2 py-0.5 text-[10px] font-mono text-[#C5221F]">
                          in_2hop_cycle
                        </span>
                      )}
                      {tx.invoice_mismatch_flag && (
                        <span className="rounded-full bg-[#FCE8E6] px-2 py-0.5 text-[10px] font-mono text-[#C5221F]">
                          invoice_mismatch
                        </span>
                      )}
                      {tx.near_threshold_count_24h > 0 && (
                        <span className="rounded-full bg-[#FEF7E0] px-2 py-0.5 text-[10px] font-mono text-[#B06000]">
                          near_10k={tx.near_threshold_count_24h}
                        </span>
                      )}
                      <span className="rounded-full bg-[#F1F3F4] px-2 py-0.5 text-[10px] font-mono text-[#3C4043]">
                        tx_1h={tx.tx_count_1h}
                      </span>
                      <span className="rounded-full bg-[#F1F3F4] px-2 py-0.5 text-[10px] font-mono text-[#3C4043]">
                        rcv_age={tx.receiver_account_age_days}d
                      </span>
                      {tx.sender_dormant_days >= 30 && (
                        <span className="rounded-full bg-[#FEF7E0] px-2 py-0.5 text-[10px] font-mono text-[#B06000]">
                          dormant={tx.sender_dormant_days}d
                        </span>
                      )}
                      {tx.shared_device_sender_count > 1 && (
                        <span className="rounded-full bg-[#E8F0FE] px-2 py-0.5 text-[10px] font-mono text-[#0B57D0]">
                          shared_dev={tx.shared_device_sender_count}
                        </span>
                      )}
                      {tx.amount_vs_30d_ratio >= 3 && (
                        <span className="rounded-full bg-[#E8F0FE] px-2 py-0.5 text-[10px] font-mono text-[#0B57D0]">
                          ratio={tx.amount_vs_30d_ratio}x
                        </span>
                      )}
                      {tx.is_verified_payroll && (
                        <span className="rounded-full bg-[#E6F4EA] px-2 py-0.5 text-[10px] font-mono text-[#137333]">
                          payroll
                        </span>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
