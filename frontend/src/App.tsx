import React, { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  KeyRound,
  Maximize2,
  Minimize2,
  Play,
  SlidersHorizontal,
  Sparkles,
} from 'lucide-react';
import { CanaryAndInvoiceLab } from './components/CanaryAndInvoiceLab';
import { MetricsChart } from './components/MetricsChart';
import { RuleDiffPanel } from './components/RuleDiffPanel';
import { TransactionTable } from './components/TransactionTable';
import {
  BlastRadius,
  FraudRule,
  RoundRecord,
  ScenarioPreset,
  ThoughtEntry,
} from './types';

export const App: React.FC = () => {
  const [scenarios, setScenarios] = useState<ScenarioPreset[]>([]);
  const [selectedScenarioId, setSelectedScenarioId] = useState<string>('smurfing_payroll');
  const [apiKeyConfigured, setApiKeyConfigured] = useState<boolean>(true);
  const [sessionApiKey, setSessionApiKey] = useState<string>('');
  const [showCustomControls, setShowCustomControls] = useState<boolean>(false);
  const [expandedThoughts, setExpandedThoughts] = useState<boolean>(false);

  const [numRounds, setNumRounds] = useState<number>(3);
  const [customAttack, setCustomAttack] = useState<string>('');
  const [enableMultimodal, setEnableMultimodal] = useState<boolean>(false);
  const [forceCarbon, setForceCarbon] = useState<boolean>(false);

  const [isRunning, setIsRunning] = useState<boolean>(false);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [currentRound, setCurrentRound] = useState<number>(0);
  const [currentStage, setCurrentStage] = useState<string>('idle');
  const [stageMessage, setStageMessage] = useState<string>(
    'Ready — choose a preset scenario above to start.'
  );
  const [activeModels, setActiveModels] = useState<string[]>([]);
  const [rounds, setRounds] = useState<RoundRecord[]>([]);
  const [selectedTab, setSelectedTab] = useState<number | 'canary'>(1);
  const [thoughts, setThoughts] = useState<ThoughtEntry[]>([]);
  const [finalRules, setFinalRules] = useState<FraudRule[]>([]);
  const [blastRadius, setBlastRadius] = useState<BlastRadius | null>(null);
  const [baselineBlastRadius, setBaselineBlastRadius] = useState<BlastRadius | null>(null);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  const thoughtContainerRef = useRef<HTMLDivElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const fetchConfig = async (overrideKey?: string) => {
    try {
      const headers: Record<string, string> = {};
      if (overrideKey || sessionApiKey) {
        headers['x-gemini-api-key'] = overrideKey ?? sessionApiKey;
      }
      const res = await fetch('/api/config', { headers });
      if (res.ok) {
        const data = await res.json();
        setApiKeyConfigured(Boolean(data.api_key_configured));
        setScenarios(data.scenarios || []);
      }
    } catch {
      // Backend initializing
    }
  };

  useEffect(() => {
    fetchConfig();
  }, []);

  useEffect(() => {
    if (thoughtContainerRef.current) {
      thoughtContainerRef.current.scrollTop = thoughtContainerRef.current.scrollHeight;
    }
  }, [thoughts]);

  const selectScenario = (preset: ScenarioPreset) => {
    setSelectedScenarioId(preset.id);
    setNumRounds(preset.default_rounds);
    setEnableMultimodal(preset.enable_multimodal_invoices);
  };

  const startArenaRun = async (overrideScenarioId?: string) => {
    const targetScenario = overrideScenarioId || selectedScenarioId;
    if (overrideScenarioId) {
      const found = scenarios.find((s) => s.id === overrideScenarioId);
      if (found) selectScenario(found);
    }

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setIsRunning(true);
    setErrorBanner(null);
    setRounds([]);
    setThoughts([]);
    setSessionId(null);
    setBlastRadius(null);
    setBaselineBlastRadius(null);
    setCurrentRound(1);
    setSelectedTab(1);
    setCurrentStage('starting');
    setStageMessage('Initializing deterministic AST sandbox & Gemini 4 session...');

    const presetObj = scenarios.find((s) => s.id === targetScenario);
    const useMulti =
      overrideScenarioId && presetObj ? presetObj.enable_multimodal_invoices : enableMultimodal;
    const roundsToRun = overrideScenarioId && presetObj ? presetObj.default_rounds : numRounds;

    const params = new URLSearchParams({
      scenario_id: targetScenario,
      rounds: String(roundsToRun),
      multimodal: String(useMulti),
      force_carbon: String(forceCarbon),
    });
    if (customAttack.trim()) {
      params.set('custom_attack', customAttack.trim());
    }

    const headers: Record<string, string> = {};
    if (sessionApiKey.trim()) {
      headers['x-gemini-api-key'] = sessionApiKey.trim();
    }

    try {
      const response = await fetch(`/api/arena/stream?${params.toString()}`, {
        headers,
        signal: controller.signal,
      });

      if (!response.ok || !response.body) {
        const errJson = await response.json().catch(() => ({}));
        throw new Error(
          errJson.detail || `HTTP ${response.status}: Check GEMINI_API_KEY in .env`
        );
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const parts = buffer.split('\n\n');
        buffer = parts.pop() || '';

        for (const rawEvent of parts) {
          const line = rawEvent.split('\n').find((l) => l.startsWith('data: '));
          if (!line) continue;
          const payload = JSON.parse(line.slice(6));

          if (payload.event === 'session_init') {
            setSessionId(payload.session_id);
            setFinalRules(payload.active_rules || []);
          } else if (payload.event === 'round_start') {
            setCurrentRound(payload.round);
          } else if (payload.event === 'stage_change') {
            setCurrentStage(payload.stage);
            setStageMessage(payload.message);
            setActiveModels(payload.models || []);
          } else if (payload.event === 'agent_thought') {
            setThoughts((prev) => {
              const last = prev[prev.length - 1];
              if (
                last &&
                last.round === payload.round &&
                last.agent === payload.agent &&
                last.model === payload.model
              ) {
                const updated = [...prev];
                updated[updated.length - 1] = {
                  ...last,
                  text: last.text + payload.text,
                };
                return updated;
              }
              return [
                ...prev,
                {
                  id: `${payload.round}_${payload.agent}_${Date.now()}_${Math.random()}`,
                  round: payload.round,
                  agent: payload.agent,
                  model: payload.model,
                  text: payload.text,
                },
              ];
            });
          } else if (payload.event === 'round_complete') {
            setRounds((prev) => [...prev, payload as RoundRecord]);
            setFinalRules(payload.patched_rules || []);
            setSelectedTab(payload.round);
          } else if (payload.event === 'arena_complete') {
            setCurrentStage('completed');
            setActiveModels([]);
            setStageMessage('Simulation complete — ready for Canary review.');
            setFinalRules(payload.final_rules || []);
            setBlastRadius(payload.blast_radius);
            setBaselineBlastRadius(payload.baseline_blast_radius);
          } else if (payload.event === 'arena_error') {
            setErrorBanner(payload.message);
            setCurrentStage('error');
          }
        }
      }
    } catch (err: any) {
      if (err.name !== 'AbortError') {
        setErrorBanner(err.message || 'Arena stream interrupted');
      }
    } finally {
      setIsRunning(false);
      setActiveModels([]);
    }
  };

  const latestRound = rounds[rounds.length - 1];
  const activeRoundRecord =
    typeof selectedTab === 'number'
      ? rounds.find((r) => r.round === selectedTab) || latestRound
      : null;

  const allInvoiceAudits = rounds.flatMap((r) => r.invoice_audits || []);

  return (
    <div className="min-h-screen bg-[#F8F9FA] text-[#1F1F1F] flex flex-col">
      {/* Minimal Material 3 Top App Bar */}
      <header className="sticky top-0 z-30 bg-white/95 backdrop-blur border-b border-[#E8EAED]">
        <div className="mx-auto max-w-[1480px] px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="h-8 w-8 rounded-xl bg-[#E8F0FE] text-[#0B57D0] flex items-center justify-center font-semibold text-sm">
              G4
            </div>
            <div>
              <h1 className="text-[15px] font-semibold tracking-tight text-[#1F1F1F]">
                Adversarial Fraud Simulator
              </h1>
              <p className="text-[11px] text-[#5F6368]">
                Closed-loop red-team arena · Deterministic Python AST sandbox
              </p>
            </div>
          </div>

          <div className="hidden md:flex items-center gap-2 text-xs">
            {[
              { id: 'gemini-4-hydrogen', label: 'Hydrogen' },
              { id: 'gemini-4-neon', label: 'Neon' },
              { id: 'gemini-4-carbon', label: 'Carbon' },
            ].map((m) => {
              const active = activeModels.includes(m.id);
              return (
                <span
                  key={m.id}
                  className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 font-medium transition ${
                    active
                      ? 'bg-[#E8F0FE] text-[#0B57D0]'
                      : 'bg-[#F1F3F4] text-[#5F6368]'
                  }`}
                >
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${
                      active ? 'bg-[#0B57D0] animate-pulse' : 'bg-[#9AA0A6]'
                    }`}
                  />
                  {m.label}
                </span>
              );
            })}
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-[1480px] flex-1 px-6 py-6 space-y-6">
        {/* Optional API Key Notice */}
        {!apiKeyConfigured && !sessionApiKey && (
          <div className="rounded-2xl border border-[#FEF7E0] bg-[#FEF7E0]/70 px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 text-xs text-[#5F6368]">
              <KeyRound className="h-4 w-4 text-[#B06000] shrink-0" />
              <span>
                Add <code className="text-[#1F1F1F]">GEMINI_API_KEY</code> in <code className="text-[#1F1F1F]">.env</code> or paste a temporary session key:
              </span>
            </div>
            <div className="flex items-center gap-2">
              <input
                type="password"
                placeholder="Paste API key..."
                onChange={(e) => {
                  setSessionApiKey(e.target.value);
                  if (e.target.value.length > 12) setApiKeyConfigured(true);
                }}
                className="rounded-full border border-[#DADCE0] bg-white px-3.5 py-1.5 text-xs w-52 focus:border-[#0B57D0] focus:outline-none"
              />
              <button
                onClick={() => fetchConfig()}
                className="rounded-full bg-white border border-[#DADCE0] px-3 py-1.5 text-xs font-medium text-[#3C4043] cursor-pointer"
              >
                Re-check
              </button>
            </div>
          </div>
        )}

        {errorBanner && (
          <div className="rounded-2xl bg-[#FCE8E6] px-5 py-3.5 flex items-center gap-2.5 text-xs text-[#C5221F]">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{errorBanner}</span>
          </div>
        )}

        {/* Minimal Preset Scenario Strip */}
        <section className="rounded-2xl border border-[#E3E8EF] bg-white p-5 shadow-[0_1px_2px_rgba(16,24,40,0.03)]">
          <div className="flex items-center justify-between mb-4">
            <span className="text-xs font-medium text-[#5F6368]">Scenarios</span>
            <button
              onClick={() => setShowCustomControls((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium text-[#0B57D0] hover:bg-[#F1F3F4] transition cursor-pointer"
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              {showCustomControls ? 'Hide Options' : 'Simulation Options'}
            </button>
          </div>

          <div className="grid md:grid-cols-3 gap-4">
            {scenarios.map((preset) => {
              const selected = preset.id === selectedScenarioId;
              return (
                <div
                  key={preset.id}
                  onClick={() => selectScenario(preset)}
                  className={`rounded-2xl border p-4 transition cursor-pointer flex flex-col justify-between ${
                    selected
                      ? 'border-[#0B57D0] bg-[#F8FAFD]'
                      : 'border-[#E8EAED] bg-white hover:border-[#DADCE0]'
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <span className="text-sm font-semibold text-[#1F1F1F]">{preset.title}</span>
                      {preset.enable_multimodal_invoices && (
                        <span className="rounded-full bg-[#E8F0FE] px-2 py-0.5 text-[10px] font-medium text-[#0B57D0]">
                          Multimodal
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-[#5F6368] leading-relaxed mb-4">
                      {preset.subtitle}
                    </p>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-[11px] text-[#80868B] truncate max-w-[180px]">
                      {preset.baseline_rules[0]?.expression}
                    </span>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        startArenaRun(preset.id);
                      }}
                      disabled={isRunning}
                      className="inline-flex items-center gap-1.5 rounded-full bg-[#0B57D0] hover:bg-[#0842A0] disabled:opacity-45 px-4 py-1.5 text-xs font-medium text-white transition cursor-pointer"
                    >
                      <Play className="h-3 w-3 fill-current" /> Run
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          {showCustomControls && (
            <div className="mt-4 pt-4 border-t border-[#F1F3F4] grid md:grid-cols-12 gap-4 items-end">
              <div className="md:col-span-6">
                <label className="block text-[11px] font-medium text-[#5F6368] mb-1.5">
                  Custom Red-Team Test Directive (Optional)
                </label>
                <input
                  type="text"
                  value={customAttack}
                  onChange={(e) => setCustomAttack(e.target.value)}
                  placeholder="e.g., Split $4,900 across 5 accounts sharing one device ID..."
                  className="w-full rounded-full border border-[#DADCE0] bg-white px-4 py-2 text-xs text-[#1F1F1F] focus:border-[#0B57D0] focus:outline-none"
                />
              </div>
              <div className="md:col-span-2">
                <label className="block text-[11px] font-medium text-[#5F6368] mb-1.5">
                  Rounds: {numRounds}
                </label>
                <input
                  type="range"
                  min={2}
                  max={6}
                  value={numRounds}
                  onChange={(e) => setNumRounds(Number(e.target.value))}
                  className="w-full accent-[#0B57D0]"
                />
              </div>
              <div className="md:col-span-2 flex flex-col gap-1.5 text-xs text-[#3C4043]">
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={enableMultimodal}
                    onChange={(e) => setEnableMultimodal(e.target.checked)}
                    className="accent-[#0B57D0]"
                  />
                  Invoice Check
                </label>
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={forceCarbon}
                    onChange={(e) => setForceCarbon(e.target.checked)}
                    className="accent-[#0B57D0]"
                  />
                  Force Carbon
                </label>
              </div>
              <div className="md:col-span-2">
                <button
                  onClick={() => startArenaRun()}
                  disabled={isRunning}
                  className="w-full rounded-full bg-[#0B57D0] hover:bg-[#0842A0] disabled:opacity-45 py-2 text-xs font-medium text-white transition cursor-pointer"
                >
                  Start Custom Run
                </button>
              </div>
            </div>
          )}
        </section>

        {/* Split-Screen Minimal Workspace */}
        <div className="grid lg:grid-cols-12 gap-6 items-start">
          {/* LEFT COLUMN (5 cols): Status + Minimal KPIs + Double-Height Live Thought Stream + Chart */}
          <div className="lg:col-span-5 space-y-5">
            {/* Compact Status + KPI Card */}
            <div className="rounded-2xl border border-[#E3E8EF] bg-white p-5 shadow-[0_1px_2px_rgba(16,24,40,0.03)]">
              <div className="flex items-center justify-between text-xs mb-3">
                <span className="font-medium text-[#1F1F1F]">
                  {isRunning
                    ? `Round ${currentRound} of ${numRounds}`
                    : currentStage === 'completed'
                    ? 'Simulation Complete'
                    : 'Idle'}
                </span>
                <span className="text-[#5F6368] truncate max-w-[280px]">{stageMessage}</span>
              </div>

              {/* Thin Material Progress Bar */}
              <div className="h-1 w-full rounded-full bg-[#F1F3F4] overflow-hidden mb-5">
                <div
                  className={`h-full bg-[#0B57D0] transition-all duration-500 ${
                    isRunning ? 'animate-pulse' : ''
                  }`}
                  style={{
                    width:
                      currentStage === 'completed'
                        ? '100%'
                        : isRunning
                        ? `${Math.max(15, ((currentRound - 0.4) / Math.max(numRounds, 1)) * 100)}%`
                        : '0%',
                  }}
                />
              </div>

              <div className="grid grid-cols-3 divide-x divide-[#F1F3F4] text-center">
                <div className="px-2">
                  <div className="text-[11px] text-[#5F6368]">Vault F1</div>
                  <div className="text-2xl font-semibold tracking-tight text-[#0B57D0] mt-0.5">
                    {latestRound
                      ? `${(latestRound.post_patch_vault_metrics.f1 * 100).toFixed(1)}%`
                      : '—'}
                  </div>
                </div>
                <div className="px-2">
                  <div className="text-[11px] text-[#5F6368]">Precision</div>
                  <div className="text-2xl font-semibold tracking-tight text-[#1F1F1F] mt-0.5">
                    {latestRound
                      ? `${(latestRound.post_patch_vault_metrics.precision * 100).toFixed(0)}%`
                      : '—'}
                  </div>
                </div>
                <div className="px-2">
                  <div className="text-[11px] text-[#5F6368]">Recall</div>
                  <div className="text-2xl font-semibold tracking-tight text-[#1F1F1F] mt-0.5">
                    {latestRound
                      ? `${(latestRound.post_patch_vault_metrics.recall * 100).toFixed(0)}%`
                      : '—'}
                  </div>
                </div>
              </div>
            </div>

            {/* DOUBLE-SIZE Live Gemini 4 Thought Summaries (560px default, expandable to 780px) */}
            <div className="rounded-2xl border border-[#E3E8EF] bg-white p-5 shadow-[0_1px_2px_rgba(16,24,40,0.03)]">
              <div className="flex items-center justify-between mb-3">
                <div>
                  <h3 className="text-sm font-semibold text-[#1F1F1F]">
                    Live Gemini 4 Thought Summaries
                  </h3>
                  <p className="text-[11px] text-[#5F6368]">
                    Streaming chain-of-thought summaries across Hydrogen, Neon &amp; Carbon
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  {thoughts.length > 0 && (
                    <span className="rounded-full bg-[#F1F3F4] px-2.5 py-0.5 text-[11px] font-medium text-[#5F6368]">
                      {thoughts.length} blocks
                    </span>
                  )}
                  <button
                    onClick={() => setExpandedThoughts((v) => !v)}
                    title={expandedThoughts ? 'Standard height' : 'Expand panel'}
                    className="rounded-full p-1.5 text-[#5F6368] hover:bg-[#F1F3F4] transition cursor-pointer"
                  >
                    {expandedThoughts ? (
                      <Minimize2 className="h-3.5 w-3.5" />
                    ) : (
                      <Maximize2 className="h-3.5 w-3.5" />
                    )}
                  </button>
                </div>
              </div>

              <div
                ref={thoughtContainerRef}
                className={`${
                  expandedThoughts ? 'h-[780px]' : 'h-[560px]'
                } overflow-y-auto space-y-3 rounded-xl bg-[#F8FAFD] p-4 border border-[#E8EAED] transition-all`}
              >
                {thoughts.length === 0 ? (
                  <div className="h-full flex items-center justify-center text-[#80868B] text-xs text-center px-6">
                    Click Run on any preset to stream live reasoning summaries from Gemini 4 models here.
                  </div>
                ) : (
                  thoughts.map((t) => {
                    const isCarbon = t.model.includes('carbon');
                    const isDefender = t.agent === 'defender';
                    return (
                      <div
                        key={t.id}
                        className="rounded-xl bg-white border border-[#E8EAED] p-3.5 shadow-[0_1px_2px_rgba(16,24,40,0.02)]"
                      >
                        <div className="flex items-center justify-between gap-2 mb-1.5">
                          <span
                            className={`rounded-full px-2.5 py-0.5 text-[10px] font-medium ${
                              isCarbon
                                ? 'bg-[#FEF7E0] text-[#B06000]'
                                : isDefender
                                ? 'bg-[#E6F4EA] text-[#137333]'
                                : 'bg-[#E8F0FE] text-[#0B57D0]'
                            }`}
                          >
                            Round {t.round} · {t.agent.replace('_', ' ')}
                          </span>
                          <span className="font-mono text-[10px] text-[#80868B]">{t.model}</span>
                        </div>
                        <p className="text-[13px] leading-relaxed text-[#3C4043] whitespace-pre-wrap">
                          {t.text}
                        </p>
                      </div>
                    );
                  })
                )}
              </div>
            </div>

            {/* Trajectory Chart */}
            <MetricsChart rounds={rounds} totalRounds={numRounds} />
          </div>

          {/* RIGHT COLUMN (7 cols): Material Underline Tabs + Clean Forensics */}
          <div className="lg:col-span-7 space-y-5">
            {/* Material Underline Tab Bar */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E3E8EF] px-1">
              <div className="flex items-center gap-5">
                {rounds.map((r) => {
                  const active = selectedTab === r.round;
                  return (
                    <button
                      key={r.round}
                      onClick={() => setSelectedTab(r.round)}
                      className={`pb-3 text-xs font-medium border-b-2 transition cursor-pointer flex items-center gap-1.5 ${
                        active
                          ? 'border-[#0B57D0] text-[#0B57D0]'
                          : 'border-transparent text-[#5F6368] hover:text-[#1F1F1F]'
                      }`}
                    >
                      Round {r.round}
                      {r.escalated_to_carbon && (
                        <span className="rounded-full bg-[#FEF7E0] px-1.5 py-0.2 text-[9px] font-semibold text-[#B06000]">
                          Carbon
                        </span>
                      )}
                    </button>
                  );
                })}
                {rounds.length === 0 && (
                  <span className="pb-3 text-xs text-[#80868B]">Arena Rounds</span>
                )}
              </div>

              <button
                onClick={() => setSelectedTab('canary')}
                className={`mb-2 inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition cursor-pointer ${
                  selectedTab === 'canary'
                    ? 'bg-[#0B57D0] text-white'
                    : blastRadius
                    ? 'bg-[#E6F4EA] text-[#137333]'
                    : 'bg-white border border-[#DADCE0] text-[#3C4043] hover:bg-[#F1F3F4]'
                }`}
              >
                Canary Gate &amp; Invoice Lab
              </button>
            </div>

            {selectedTab === 'canary' ? (
              <CanaryAndInvoiceLab
                sessionId={sessionId}
                finalRules={finalRules}
                blastRadius={blastRadius}
                baselineBlastRadius={baselineBlastRadius}
                roundInvoiceAudits={allInvoiceAudits}
                apiKeyHeader={sessionApiKey || undefined}
                onRulesUpdated={(newRules, newBlast) => {
                  setFinalRules(newRules);
                  setBlastRadius(newBlast);
                }}
              />
            ) : activeRoundRecord ? (
              <div className="space-y-5">
                {activeRoundRecord.escalated_to_carbon && (
                  <div className="rounded-2xl bg-[#FEF7E0] px-5 py-3.5 flex items-center justify-between gap-3 text-xs text-[#B06000]">
                    <div>
                      <strong className="font-semibold">Escalated to Gemini 4 Carbon:</strong>{' '}
                      {activeRoundRecord.escalation_reason}
                    </div>
                    <span className="font-mono text-[11px] shrink-0">gemini-4-carbon</span>
                  </div>
                )}

                {/* Unified Clean Side-by-Side Agent Summary Card */}
                <div className="rounded-2xl border border-[#E3E8EF] bg-white shadow-[0_1px_2px_rgba(16,24,40,0.03)] grid md:grid-cols-2 divide-y md:divide-y-0 md:divide-x divide-[#E8EAED]">
                  <div className="p-5">
                    <div className="flex items-center justify-between mb-2">
                      <span className="rounded-full bg-[#FCE8E6] px-2.5 py-0.5 text-[10px] font-medium text-[#C5221F]">
                        Attacker · Hydrogen
                      </span>
                      <span className="text-[11px] text-[#80868B]">
                        Pre-Patch F1: {(activeRoundRecord.pre_patch_round_metrics.f1 * 100).toFixed(0)}%
                      </span>
                    </div>
                    <h4 className="text-sm font-semibold text-[#1F1F1F] mb-1.5">
                      {activeRoundRecord.tactic_name}
                    </h4>
                    <p className="text-xs text-[#5F6368] leading-relaxed mb-3">
                      {activeRoundRecord.evasion_hypothesis}
                    </p>
                    <div className="text-[11px] text-[#3C4043] bg-[#F8FAFD] rounded-lg px-3 py-2">
                      <span className="font-medium text-[#1F1F1F]">Gap probed:</span>{' '}
                      {activeRoundRecord.targeted_blind_spot}
                    </div>
                  </div>

                  <div className="p-5">
                    <div className="flex items-center justify-between mb-2">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[10px] font-medium ${
                          activeRoundRecord.escalated_to_carbon
                            ? 'bg-[#FEF7E0] text-[#B06000]'
                            : 'bg-[#E6F4EA] text-[#137333]'
                        }`}
                      >
                        Defender · {activeRoundRecord.defender_model.replace('gemini-4-', '')}
                      </span>
                      <span className="text-[11px] font-medium text-[#137333]">
                        Post-Patch F1: {(activeRoundRecord.post_patch_round_metrics.f1 * 100).toFixed(0)}%
                      </span>
                    </div>
                    <p className="text-xs text-[#3C4043] leading-relaxed mb-3">
                      {activeRoundRecord.defender_diagnosis}
                    </p>
                    <div className="text-[11px] text-[#3C4043] bg-[#F8FAFD] rounded-lg px-3 py-2">
                      <span className="font-medium text-[#1F1F1F]">False-positive guard:</span>{' '}
                      {activeRoundRecord.guardrail_explanation}
                    </div>
                  </div>
                </div>

                <RuleDiffPanel
                  previousRules={activeRoundRecord.previous_rules}
                  patchedRules={activeRoundRecord.patched_rules}
                  hitCounts={activeRoundRecord.rule_hit_counts}
                />

                <TransactionTable
                  initialEvaded={activeRoundRecord.initial_evaded_fraud}
                  remainingEvaded={activeRoundRecord.remaining_evaded_fraud}
                  falsePositives={activeRoundRecord.false_positives}
                />
              </div>
            ) : (
              <div className="rounded-2xl border border-[#E3E8EF] bg-white p-14 text-center space-y-3 shadow-[0_1px_2px_rgba(16,24,40,0.03)]">
                <div className="mx-auto h-10 w-10 rounded-full bg-[#E8F0FE] text-[#0B57D0] flex items-center justify-center">
                  <Sparkles className="h-5 w-5" />
                </div>
                <h3 className="text-sm font-semibold text-[#1F1F1F]">
                  No Active Simulation Yet
                </h3>
                <p className="text-xs text-[#5F6368] max-w-md mx-auto leading-relaxed">
                  Select any scenario card above and click <strong>Run</strong> to stream live
                  Attacker mutations, Gemini 4 reasoning summaries, and AST rule patches.
                </p>
                <div className="pt-1">
                  <button
                    onClick={() => setSelectedTab('canary')}
                    className="rounded-full border border-[#DADCE0] bg-white hover:bg-[#F8F9FA] px-4 py-1.5 text-xs font-medium text-[#3C4043] transition cursor-pointer"
                  >
                    Open Multimodal Invoice Lab
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </main>
    </div>
  );
};

export default App;
