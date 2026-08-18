"use client";

import { useEffect, useState } from "react";
import { X, ShieldCheck, Loader2 } from "lucide-react";
import { api } from "@/lib/axios";
import { Incident } from "@/lib/types";

interface VerificationResult {
  status: string;
  confidence: number;
  supporting_sources: Array<{ type: string; id: string; source: string }>;
  conflicting_sources: Array<{ type: string; id: string; source: string }>;
  reasoning: string;
  evidence_count: number;
}
interface EvidenceItem { id: string; original_filename: string; url?: string; }

export function IncidentVerificationDrawer({ incident, onClose }: { incident: Incident; onClose: () => void }) {
  const [details, setDetails] = useState<VerificationResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [evidence, setEvidence] = useState<EvidenceItem[]>([]);

  useEffect(() => {
    let active = true;
    Promise.all([api.get(`/incidents/${incident.id}/verification`), api.get(`/evidence/${incident.id}`)])
      .then(([verification, files]) => {
        if (!active) return;
        setDetails(verification.data);
        setEvidence(files.data);
      })
      .catch(() => active && setError("Verification details are temporarily unavailable."));
    return () => { active = false; };
  }, [incident.id]);

  const status = details?.status || incident.verification_status || "unverified";
  return (
    <div className="fixed inset-0 z-[2000] bg-black/60 flex justify-end" role="dialog" aria-modal="true" aria-label="Incident verification details">
      <section className="h-full w-full max-w-md bg-[#0D121D] border-l border-[#1E293B] p-5 overflow-y-auto shadow-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-[#1E293B] pb-4">
          <div>
            <div className="flex items-center gap-2 text-orange-400"><ShieldCheck className="w-5 h-5" /><span className="text-xs font-mono font-bold">VERIFICATION DETAILS</span></div>
            <h2 className="mt-2 text-base font-semibold text-white uppercase">{incident.type}</h2>
            <p className="text-xs text-slate-400 mt-1">{incident.location?.name || "Location not assigned"}</p>
          </div>
          <button onClick={onClose} className="p-1.5 text-slate-400 hover:text-white" aria-label="Close verification details"><X className="w-5 h-5" /></button>
        </div>

        {!details && !error && <div className="py-10 flex justify-center"><Loader2 className="w-5 h-5 animate-spin text-orange-400" /></div>}
        {error && <p className="py-5 text-sm text-red-300">{error}</p>}
        {details && <div className="mt-5 space-y-5 text-sm">
          <div className="grid grid-cols-2 gap-3">
            <Detail label="Status" value={status.toUpperCase()} />
            <Detail label="Confidence" value={`${Math.round(details.confidence * 100)}%`} />
            <Detail label="Source" value={incident.source_type || "citizen"} />
            <Detail label="Evidence" value={`${details.evidence_count} file(s)`} />
          </div>
          <Block title="Reasoning" empty="No verification reasoning has been recorded.">{details.reasoning}</Block>
          <Sources title="Supporting evidence" items={details.supporting_sources} empty="No supporting sources recorded." />
          <div><h3 className="text-[10px] uppercase font-mono font-bold text-slate-500">Evidence files</h3><div className="mt-1.5 space-y-1">{evidence.length ? evidence.map((file) => file.url ? <a key={file.id} href={file.url} target="_blank" rel="noreferrer" className="block rounded border border-[#1E293B] bg-[#111722] p-2 text-xs text-cyan-300 hover:text-cyan-200">View {file.original_filename}</a> : <p key={file.id} className="rounded border border-[#1E293B] bg-[#111722] p-2 text-xs text-slate-400">{file.original_filename} (retrieval unavailable)</p>) : <p className="text-xs text-slate-500">No evidence files attached.</p>}</div></div>
          <Sources title="Conflicting evidence" items={details.conflicting_sources} empty="No conflicting sources recorded." />
          <Block title="Historical memory" empty="Historical memory is evaluated when available.">Use the AI dispatch page to inspect retrieved historical memories.</Block>
        </div>}
      </section>
    </div>
  );
}

function Detail({ label, value }: { label: string; value: string }) {
  return <div className="rounded border border-[#1E293B] bg-[#111722] p-2.5"><p className="text-[10px] uppercase font-mono text-slate-500">{label}</p><p className="mt-1 text-xs text-slate-200 capitalize">{value}</p></div>;
}

function Block({ title, children, empty }: { title: string; children: string; empty: string }) {
  return <div><h3 className="text-[10px] uppercase font-mono font-bold text-slate-500">{title}</h3><p className="mt-1.5 rounded border border-[#1E293B] bg-[#111722] p-3 text-xs leading-relaxed text-slate-300">{children || empty}</p></div>;
}

function Sources({ title, items, empty }: { title: string; items: VerificationResult["supporting_sources"]; empty: string }) {
  return <div><h3 className="text-[10px] uppercase font-mono font-bold text-slate-500">{title}</h3><div className="mt-1.5 space-y-1">{items.length ? items.map((item) => <div key={`${item.type}-${item.id}`} className="rounded border border-[#1E293B] bg-[#111722] p-2 text-xs text-slate-300"><span className="capitalize text-slate-500">{item.type}:</span> {item.source}</div>) : <p className="text-xs text-slate-500">{empty}</p>}</div></div>;
}
