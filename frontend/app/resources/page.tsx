"use client";

import { useEffect, useState } from "react";
import { Navbar } from "@/components/Navbar";
import { api } from "@/lib/axios";
import { Resource, AidRequest } from "@/lib/types";
import { Package, PlusCircle, Clock, MapPin, AlertCircle } from "lucide-react";

export default function ResourcesPage() {
  const [resources, setResources] = useState<Resource[]>([]);
  const [requests, setRequests] = useState<AidRequest[]>([]);
  const [loading, setLoading] = useState(true);

  const fetchData = async () => {
    try {
      const [resData, reqData] = await Promise.all([
        api.get("/resources"),
        api.get("/requests"),
      ]);
      setResources(resData.data);
      setRequests(reqData.data);
    } catch (err) {
      console.error("Resources fetch error:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      <Navbar />

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6 space-y-6">
        <div>
          <h1 className="text-xl font-bold text-white flex items-center gap-2">
            RESOURCE INVENTORY & REQUESTS
          </h1>
          <p className="text-xs text-slate-400 font-mono mt-1">
            Track water, food, medicine, fuel, and shelter materials in CockroachDB
          </p>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Current Resources */}
          <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
            <h2 className="text-xs font-bold uppercase tracking-wider text-slate-400 flex items-center justify-between">
              <span>Current Inventory Stocks</span>
              <Package className="w-4 h-4 text-orange-500" />
            </h2>

            {loading ? (
              <div className="text-xs text-slate-500 font-mono py-8 text-center">Loading inventory...</div>
            ) : (
              <div className="space-y-2 max-h-[500px] overflow-y-auto pr-1">
                {resources.map((res) => (
                  <div key={res.id} className="bg-slate-950 p-3 rounded-lg border border-slate-800 flex items-center justify-between text-xs">
                    <div>
                      <div className="font-bold text-white capitalize">{res.type}</div>
                      <div className="text-[10px] text-slate-400 font-mono mt-0.5">Status: {res.status}</div>
                    </div>
                    <div className="text-right">
                      <div className="font-mono text-base font-extrabold text-orange-400">{res.quantity} {res.unit}</div>
                      <div className="text-[10px] text-slate-500 font-mono">{new Date(res.updated_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Aid Requests */}
          <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
            <h2 className="text-xs font-bold uppercase tracking-wider text-slate-400 flex items-center justify-between">
              <span>Active Aid Requests</span>
              <AlertCircle className="w-4 h-4 text-red-500" />
            </h2>

            {loading ? (
              <div className="text-xs text-slate-500 font-mono py-8 text-center">Loading requests...</div>
            ) : (
              <div className="space-y-2.5 max-h-[500px] overflow-y-auto pr-1">
                {requests.map((req) => (
                  <div key={req.id} className="bg-slate-950 p-3 rounded-lg border border-slate-800 text-xs space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className={`font-mono text-[10px] uppercase font-bold px-2 py-0.5 rounded ${
                        req.priority === "critical" ? "bg-red-950 text-red-400 border border-red-800" :
                        req.priority === "high" ? "bg-orange-950 text-orange-400 border border-orange-800" :
                        "bg-slate-800 text-slate-300"
                      }`}>
                        {req.priority}
                      </span>
                      <span className="text-[10px] text-slate-500 font-mono">{req.status}</span>
                    </div>
                    <p className="text-slate-200 text-xs">{req.description}</p>
                    {req.quantity_needed && (
                      <div className="text-[11px] font-mono text-orange-400 font-bold">
                        Needed: {req.quantity_needed} {req.unit}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}
