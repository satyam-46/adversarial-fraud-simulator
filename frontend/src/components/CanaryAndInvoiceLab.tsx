import React, { useState } from 'react';
import {
  CheckCircle2,
  Download,
  ImagePlus,
  Loader2,
  Upload,
} from 'lucide-react';
import { BlastRadius, FraudRule, InvoiceAudit } from '../types';

interface Props {
  sessionId: string | null;
  finalRules: FraudRule[];
  blastRadius: BlastRadius | null;
  baselineBlastRadius: BlastRadius | null;
  roundInvoiceAudits: InvoiceAudit[];
  apiKeyHeader?: string;
  onRulesUpdated: (newRules: FraudRule[], newBlast: BlastRadius) => void;
}

const QUICK_CONSTRAINTS = [
  'Never flag corporate_card transactions under $5,000 unless in_2hop_cycle is True',
  'Always exempt verified payroll (is_verified_payroll == True) across every rule',
  'Require receiver_account_age_days < 90 on velocity rules to protect established vendors',
];

export const CanaryAndInvoiceLab: React.FC<Props> = ({
  sessionId,
  finalRules,
  blastRadius,
  baselineBlastRadius,
  roundInvoiceAudits,
  apiKeyHeader,
  onRulesUpdated,
}) => {
  const [canaryState, setCanaryState] = useState<'pending' | 'approved' | 'repatched'>('pending');
  const [constraintText, setConstraintText] = useState('');
  const [busyCanary, setBusyCanary] = useState(false);
  const [repatchNote, setRepatchNote] = useState<string | null>(null);

  const [selectedFixture, setSelectedFixture] = useState<string>('forged_vendor_01');
  const [customPreviewUrl, setCustomPreviewUrl] = useState<string | null>(null);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [wireAmount, setWireAmount] = useState<number>(19850);
  const [wireReceiver, setWireReceiver] = useState<string>('acct_shell_991');
  const [wireMemo, setWireMemo] = useState<string>('URGENT INV-8841 Apex Cloud Infrastructure');
  const [busyInvoice, setBusyInvoice] = useState(false);
  const [busyNano, setBusyNano] = useState(false);
  const [labResult, setLabResult] = useState<any | null>(null);
  const [labError, setLabError] = useState<string | null>(null);

  const headers: Record<string, string> = {};
  if (apiKeyHeader) headers['x-gemini-api-key'] = apiKeyHeader;

  const handleApproveCanary = async () => {
    if (!sessionId) return;
    setBusyCanary(true);
    try {
      const res = await fetch(`/api/arena/${sessionId}/canary`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...headers },
        body: JSON.stringify({ session_id: sessionId, action: 'approve_canary' }),
      });
      if (res.ok) setCanaryState('approved');
    } finally {
      setBusyCanary(false);
    }
  };

  const handleConstrainRepatch = async () => {
    if (!sessionId || !constraintText.trim()) return;
    setBusyCanary(true);
    setRepatchNote(null);
    try {
      const res = await fetch(`/api/arena/${sessionId}/canary`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...headers },
        body: JSON.stringify({
          session_id: sessionId,
          action: 'constrain_and_repatch',
          human_constraint: constraintText.trim(),
        }),
      });
      const data = await res.json();
      if (res.ok) {
        setCanaryState('repatched');
        setRepatchNote(`${data.model_used}: ${data.guardrail_explanation}`);
        onRulesUpdated(data.patched_rules, data.post_blast_radius);
      } else {
        setRepatchNote(`Error: ${data.detail || 'Failed to re-patch'}`);
      }
    } finally {
      setBusyCanary(false);
    }
  };

  const exportRulesJson = () => {
    const blob = new Blob(
      [
        JSON.stringify(
          {
            session_id: sessionId,
            status: canaryState,
            approved_at: new Date().toISOString(),
            rules: finalRules,
            blast_radius: blastRadius,
          },
          null,
          2
        ),
      ],
      { type: 'application/json' }
    );
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${sessionId || 'arena'}_canary_rules.json`;
    a.click();
  };

  const handleSelectBuiltin = (fixId: string) => {
    setSelectedFixture(fixId);
    setUploadFile(null);
    setCustomPreviewUrl(null);
    setLabResult(null);
    if (fixId === 'legit_escrow_01') {
      setWireAmount(20400);
      setWireReceiver('acct_meridian_realty');
      setWireMemo('Meridian Commercial Realty Q4 Lease #Q4-2026-LEASE');
    } else {
      setWireAmount(19850);
      setWireReceiver('acct_shell_991');
      setWireMemo('URGENT INV-8841 Apex Cloud Infrastructure');
    }
  };

  const handleGenerateNanoBanana = async (kind: 'forged' | 'legit') => {
    setBusyNano(true);
    setLabError(null);
    try {
      const res = await fetch(`/api/invoices/generate-nano-banana?kind=${kind}`, {
        method: 'POST',
        headers,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Generation failed');
      setSelectedFixture(data.fixture_id);
      setCustomPreviewUrl(data.image_data_url);
      setUploadFile(null);
      if (kind === 'forged') {
        setWireAmount(19850);
        setWireReceiver('acct_shell_991');
      } else {
        setWireAmount(20400);
        setWireReceiver('acct_meridian_realty');
      }
    } catch (e: any) {
      setLabError(e.message);
    } finally {
      setBusyNano(false);
    }
  };

  const handleRunMultimodalCheck = async () => {
    setBusyInvoice(true);
    setLabError(null);
    try {
      const form = new FormData();
      form.append('wire_amount', String(wireAmount));
      form.append('wire_receiver_id', wireReceiver);
      form.append('wire_memo', wireMemo);
      if (uploadFile) {
        form.append('file', uploadFile);
      } else {
        form.append('fixture_id', selectedFixture);
      }
      const res = await fetch('/api/invoices/inspect', {
        method: 'POST',
        headers,
        body: form,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Inspection failed');
      setLabResult(data);
    } catch (e: any) {
      setLabError(e.message);
    } finally {
      setBusyInvoice(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* Canary Promotion Gate */}
      <div className="rounded-2xl border border-[#E3E8EF] bg-white p-6 shadow-[0_1px_2px_rgba(16,24,40,0.03)]">
        <div className="flex flex-wrap items-start justify-between gap-3 mb-5">
          <div>
            <div className="flex items-center gap-2.5">
              <h3 className="text-base font-semibold text-[#1F1F1F]">
                Canary Promotion Gate
              </h3>
              {canaryState === 'approved' && (
                <span className="rounded-full bg-[#E6F4EA] px-2.5 py-0.5 text-xs font-medium text-[#137333]">
                  Signed Off
                </span>
              )}
              {canaryState === 'repatched' && (
                <span className="rounded-full bg-[#FEF7E0] px-2.5 py-0.5 text-xs font-medium text-[#B06000]">
                  Re-Verified
                </span>
              )}
            </div>
            <p className="text-xs text-[#5F6368] mt-1">
              Human Risk Officer sign-off before ruleset promotion to shadow or production traffic.
            </p>
          </div>
          {finalRules.length > 0 && (
            <div className="flex items-center gap-2">
              <button
                onClick={handleApproveCanary}
                disabled={!sessionId || busyCanary || canaryState === 'approved'}
                className="inline-flex items-center gap-1.5 rounded-full bg-[#0B57D0] hover:bg-[#0842A0] disabled:opacity-50 px-4 py-2 text-xs font-medium text-white transition cursor-pointer"
              >
                {busyCanary ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <CheckCircle2 className="h-3.5 w-3.5" />
                )}
                {canaryState === 'approved' ? 'Approved' : 'Approve Ruleset'}
              </button>
              <button
                onClick={exportRulesJson}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#DADCE0] bg-white hover:bg-[#F8F9FA] px-4 py-2 text-xs font-medium text-[#3C4043] transition cursor-pointer"
              >
                <Download className="h-3.5 w-3.5" /> Export JSON
              </button>
            </div>
          )}
        </div>

        {blastRadius ? (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-5">
              <div className="rounded-xl bg-[#F8FAFD] p-3.5 border border-[#E8EAED]">
                <div className="text-[11px] text-[#5F6368]">Fraud Blocked</div>
                <div className="text-lg font-semibold text-[#137333] mt-0.5">
                  ${blastRadius.fraud_blocked_usd.toLocaleString()}
                </div>
                {baselineBlastRadius && (
                  <div className="text-[11px] text-[#80868B]">
                    Baseline: ${baselineBlastRadius.fraud_blocked_usd.toLocaleString()}
                  </div>
                )}
              </div>
              <div className="rounded-xl bg-[#F8FAFD] p-3.5 border border-[#E8EAED]">
                <div className="text-[11px] text-[#5F6368]">Fraud Missed</div>
                <div className="text-lg font-semibold text-[#C5221F] mt-0.5">
                  ${blastRadius.fraud_missed_usd.toLocaleString()}
                </div>
              </div>
              <div className="rounded-xl bg-[#F8FAFD] p-3.5 border border-[#E8EAED]">
                <div className="text-[11px] text-[#5F6368]">Benign Accounts Flagged</div>
                <div className="text-lg font-semibold text-[#1F1F1F] mt-0.5">
                  {blastRadius.benign_accounts_impacted}
                </div>
                <div className="text-[11px] text-[#80868B]">
                  Payroll frozen: {blastRadius.verified_payroll_blocked}
                </div>
              </div>
              <div className="rounded-xl bg-[#F8FAFD] p-3.5 border border-[#E8EAED]">
                <div className="text-[11px] text-[#5F6368]">Cumulative F1</div>
                <div className="text-lg font-semibold text-[#0B57D0] mt-0.5">
                  {(blastRadius.f1 * 100).toFixed(1)}%
                </div>
              </div>
            </div>

            <div className="rounded-xl bg-[#F8FAFD] border border-[#E8EAED] p-4">
              <div className="text-xs font-medium text-[#1F1F1F] mb-2">
                Add Guardrail Constraint &amp; Re-Verify (Stateful Gemini 4 Neon)
              </div>
              <div className="flex flex-wrap gap-1.5 mb-3">
                {QUICK_CONSTRAINTS.map((chip) => (
                  <button
                    key={chip}
                    onClick={() => setConstraintText(chip)}
                    className="rounded-full border border-[#DADCE0] bg-white hover:bg-[#F1F3F4] px-3 py-1 text-[11px] text-[#3C4043] transition cursor-pointer"
                  >
                    + {chip}
                  </button>
                ))}
              </div>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={constraintText}
                  onChange={(e) => setConstraintText(e.target.value)}
                  placeholder="Enter a Risk Officer constraint..."
                  className="flex-1 rounded-full border border-[#DADCE0] bg-white px-4 py-2 text-xs text-[#1F1F1F] focus:border-[#0B57D0] focus:outline-none"
                />
                <button
                  onClick={handleConstrainRepatch}
                  disabled={!sessionId || !constraintText.trim() || busyCanary}
                  className="rounded-full bg-[#0B57D0] hover:bg-[#0842A0] disabled:opacity-50 px-4 py-2 text-xs font-medium text-white transition cursor-pointer"
                >
                  {busyCanary ? 'Re-solving...' : 'Apply & Re-Verify'}
                </button>
              </div>
              {repatchNote && (
                <div className="mt-3 rounded-xl bg-[#E8F0FE] px-3.5 py-2.5 text-xs text-[#041E49]">
                  {repatchNote}
                </div>
              )}
            </div>
          </>
        ) : (
          <div className="rounded-xl bg-[#F8FAFD] py-7 text-center text-xs text-[#5F6368]">
            Run a preset simulation first to review cumulative blast radius and sign off.
          </div>
        )}
      </div>

      {/* Multimodal Invoice Verification Lab */}
      <div className="rounded-2xl border border-[#E3E8EF] bg-white p-6 shadow-[0_1px_2px_rgba(16,24,40,0.03)]">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <div>
            <h3 className="text-base font-semibold text-[#1F1F1F]">
              Multimodal Invoice Inspector
            </h3>
            <p className="text-xs text-[#5F6368] mt-0.5">
              Cross-checks attached vendor invoices against wire metadata via Gemini 4 Hydrogen.
            </p>
          </div>
          <button
            onClick={() => handleGenerateNanoBanana('forged')}
            disabled={busyNano}
            className="inline-flex items-center gap-1.5 rounded-full border border-[#DADCE0] bg-white hover:bg-[#F8F9FA] px-3.5 py-1.5 text-xs font-medium text-[#3C4043] transition cursor-pointer"
          >
            {busyNano ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <ImagePlus className="h-3.5 w-3.5 text-[#0B57D0]" />}
            Generate Test Invoice (Nano Banana 2.1)
          </button>
        </div>

        {roundInvoiceAudits.length > 0 && (
          <div className="mb-5 grid sm:grid-cols-2 gap-3">
            {roundInvoiceAudits.map((aud, idx) => (
              <div
                key={`${aud.tx_id}_${idx}`}
                className="rounded-xl border border-[#E8EAED] bg-[#F8FAFD] p-3.5 text-xs"
              >
                <div className="flex items-center justify-between mb-1">
                  <span className="font-mono font-semibold text-[#1F1F1F]">{aud.tx_id}</span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                      aud.flag_set
                        ? 'bg-[#FCE8E6] text-[#C5221F]'
                        : 'bg-[#E6F4EA] text-[#137333]'
                    }`}
                  >
                    mismatch={String(aud.flag_set)}
                  </span>
                </div>
                <p className="text-[11px] text-[#5F6368] leading-relaxed">
                  {aud.inspection.risk_summary}
                </p>
              </div>
            ))}
          </div>
        )}

        <div className="grid md:grid-cols-2 gap-5 items-start">
          <div className="space-y-3">
            <div className="flex flex-wrap gap-1.5">
              <button
                onClick={() => handleSelectBuiltin('forged_vendor_01')}
                className={`rounded-full px-3 py-1 text-xs font-medium transition cursor-pointer ${
                  selectedFixture === 'forged_vendor_01' && !uploadFile
                    ? 'bg-[#E8F0FE] text-[#0B57D0]'
                    : 'bg-[#F1F3F4] text-[#5F6368]'
                }`}
              >
                Doctored Invoice ($19,850)
              </button>
              <button
                onClick={() => handleSelectBuiltin('legit_escrow_01')}
                className={`rounded-full px-3 py-1 text-xs font-medium transition cursor-pointer ${
                  selectedFixture === 'legit_escrow_01' && !uploadFile
                    ? 'bg-[#E8F0FE] text-[#0B57D0]'
                    : 'bg-[#F1F3F4] text-[#5F6368]'
                }`}
              >
                Genuine Lease ($20,400)
              </button>
              <label className="inline-flex items-center gap-1 rounded-full bg-[#F1F3F4] hover:bg-[#E8EAED] px-3 py-1 text-xs font-medium text-[#3C4043] cursor-pointer">
                <Upload className="h-3 w-3" />
                Upload Image
                <input
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) {
                      setUploadFile(f);
                      setCustomPreviewUrl(URL.createObjectURL(f));
                      setLabResult(null);
                    }
                  }}
                />
              </label>
            </div>

            <div className="overflow-hidden rounded-xl border border-[#E8EAED] bg-[#F8FAFD] p-2">
              <img
                src={customPreviewUrl || `/api/invoices/fixture/${selectedFixture}`}
                alt="Invoice preview"
                className="w-full object-contain max-h-60 rounded-lg"
              />
            </div>
          </div>

          <div className="space-y-3 rounded-xl bg-[#F8FAFD] p-4 border border-[#E8EAED] text-xs">
            <div className="font-medium text-[#1F1F1F]">Wire Transfer Metadata</div>
            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="block text-[11px] text-[#5F6368] mb-1">Amount (USD)</label>
                <input
                  type="number"
                  value={wireAmount}
                  onChange={(e) => setWireAmount(Number(e.target.value))}
                  className="w-full rounded-lg border border-[#DADCE0] bg-white px-3 py-1.5 text-[#1F1F1F]"
                />
              </div>
              <div>
                <label className="block text-[11px] text-[#5F6368] mb-1">Beneficiary ID</label>
                <input
                  type="text"
                  value={wireReceiver}
                  onChange={(e) => setWireReceiver(e.target.value)}
                  className="w-full rounded-lg border border-[#DADCE0] bg-white px-3 py-1.5 font-mono text-[#1F1F1F]"
                />
              </div>
            </div>
            <div>
              <label className="block text-[11px] text-[#5F6368] mb-1">Wire Memo</label>
              <input
                type="text"
                value={wireMemo}
                onChange={(e) => setWireMemo(e.target.value)}
                className="w-full rounded-lg border border-[#DADCE0] bg-white px-3 py-1.5 text-[#1F1F1F]"
              />
            </div>
            <button
              onClick={handleRunMultimodalCheck}
              disabled={busyInvoice}
              className="w-full inline-flex items-center justify-center gap-2 rounded-full bg-[#0B57D0] hover:bg-[#0842A0] disabled:opacity-50 py-2 font-medium text-white transition cursor-pointer"
            >
              {busyInvoice && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Verify Attachment
            </button>

            {labError && <div className="text-[#C5221F] text-[11px]">{labError}</div>}

            {labResult && (
              <div
                className={`rounded-xl p-3 space-y-1 ${
                  labResult.invoice_mismatch_flag
                    ? 'bg-[#FCE8E6] text-[#C5221F]'
                    : 'bg-[#E6F4EA] text-[#137333]'
                }`}
              >
                <div className="font-mono font-semibold">
                  invoice_mismatch_flag = {String(labResult.invoice_mismatch_flag)}
                </div>
                <div className="text-[#1F1F1F]">
                  Vendor: <strong>{labResult.inspection.vendor_name_extracted}</strong> · Total:{' '}
                  <strong>${labResult.inspection.invoice_amount_extracted}</strong>
                </div>
                <div className="text-[11px] text-[#3C4043]">
                  {labResult.inspection.risk_summary}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
