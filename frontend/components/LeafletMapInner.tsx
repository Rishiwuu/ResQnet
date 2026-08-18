"use client";

import { useEffect, useState } from "react";
import { MapContainer, TileLayer, Marker, Popup, useMap } from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { LocationSearch, GeoResult } from "./LocationSearch";
import { Maximize2 } from "lucide-react";

// Fix missing default Leaflet icons in webpack/Next.js
const createCustomIcon = (color: string, label: string) => {
  return L.divIcon({
    className: "custom-leaflet-marker",
    html: `
      <div style="
        background-color: ${color};
        width: 24px;
        height: 24px;
        border-radius: 50%;
        border: 2px solid white;
        box-shadow: 0 0 10px rgba(0,0,0,0.6);
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: bold;
        font-size: 10px;
        color: white;
      ">
        ${label}
      </div>
    `,
    iconSize: [24, 24],
    iconAnchor: [12, 12],
  });
};

const icons = {
  verified: createCustomIcon("#ef4444", "!"),
  corroborated: createCustomIcon("#f97316", "C"),
  unverified: createCustomIcon("#eab308", "?"),
  rejected: createCustomIcon("#64748b", "×"),
  shelter: createCustomIcon("#3b82f6", "S"),
  hospital: createCustomIcon("#10b981", "H"),
  team: createCustomIcon("#8b5cf6", "T"),
  searchedPin: createCustomIcon("#ec4899", "📍"),
};

interface MapProps {
  data?: {
    incidents: Array<{ id: string; type: string; severity: string; verification_status?: string; description: string; lat: number | null; lng: number | null }>;
    shelters: Array<{ id: string; name: string; capacity: number; occupancy: number; water_units: number; lat: number | null; lng: number | null }>;
    hospitals: Array<{ id: string; name: string; bed_available: number; bed_total: number; lat: number | null; lng: number | null }>;
    relief_teams: Array<{ id: string; name: string; status: string; lat: number | null; lng: number | null }>;
  };
}

function MapFlyTo({ center }: { center: [number, number] | null }) {
  const map = useMap();
  useEffect(() => {
    if (center) {
      map.flyTo(center, 14, { duration: 1.5 });
    }
  }, [center, map]);
  return null;
}

function MapFitBoundsTrigger({ trigger, points }: { trigger: number; points: [number, number][] }) {
  const map = useMap();
  useEffect(() => {
    if (trigger > 0 && points.length > 0) {
      const bounds = L.latLngBounds(points);
      map.fitBounds(bounds, { padding: [50, 50], maxZoom: 15 });
    }
  }, [trigger, points, map]);
  return null;
}

function MapInvalidateSize() {
  const map = useMap();
  useEffect(() => {
    const timer = setTimeout(() => {
      map.invalidateSize();
    }, 250);
    return () => clearTimeout(timer);
  }, [map]);
  return null;
}

export default function LeafletMapInner({ data }: MapProps) {
  const defaultCenter: [number, number] = [28.6139, 77.2090];
  const [searchedGeo, setSearchedGeo] = useState<GeoResult | null>(null);
  const [mapCenter, setMapCenter] = useState<[number, number] | null>(null);
  const [fitTrigger, setFitTrigger] = useState<number>(0);

  // Collect all valid lat/lng points from data
  const allPoints: [number, number][] = [];
  data?.incidents.forEach((i) => { if (i.lat && i.lng) allPoints.push([i.lat, i.lng]); });
  data?.shelters.forEach((s) => { if (s.lat && s.lng) allPoints.push([s.lat, s.lng]); });
  data?.hospitals.forEach((h) => { if (h.lat && h.lng) allPoints.push([h.lat, h.lng]); });
  data?.relief_teams.forEach((t) => { if (t.lat && t.lng) allPoints.push([t.lat, t.lng]); });

  const handleSelectSearchedGeo = (geo: GeoResult | null) => {
    setSearchedGeo(geo);
    if (geo) {
      setMapCenter([geo.lat, geo.lng]);
    }
  };

  const handleFitAll = () => {
    setFitTrigger((prev) => prev + 1);
  };

  return (
    <div className="w-full h-[420px] min-h-[420px] rounded-xl overflow-hidden border border-slate-800 shadow-2xl relative bg-slate-950">
      {/* Map Search Control Overlay */}
      <div className="absolute top-3 left-3 z-[1000] w-72 sm:w-80 shadow-2xl">
        <LocationSearch
          value={searchedGeo}
          onChange={handleSelectSearchedGeo}
          placeholder="🔍 Search map location (e.g. YMCA Road)..."
        />
      </div>

      {/* Fit All Button Overlay */}
      {allPoints.length > 0 && (
        <button
          onClick={handleFitAll}
          className="absolute top-3 right-3 z-[1000] bg-[#0D121D]/90 backdrop-blur-md hover:bg-[#162032] border border-[#1E293B] text-slate-200 hover:text-white px-2.5 py-1.5 rounded-md text-xs font-mono font-semibold flex items-center gap-1.5 shadow-xl transition-colors cursor-pointer"
          title="Fit all markers in view"
        >
          <Maximize2 className="w-3.5 h-3.5 text-orange-400" />
          <span className="hidden sm:inline">Fit All Markers</span>
        </button>
      )}

      <MapContainer
        center={defaultCenter}
        zoom={13}
        scrollWheelZoom={true}
        style={{ height: "420px", width: "100%" }}
      >
        <MapInvalidateSize />
        <MapFlyTo center={mapCenter} />
        <MapFitBoundsTrigger trigger={fitTrigger} points={allPoints} />

        {/* CartoDB Dark Tiles — free, no API key */}
        <TileLayer
          attribution='&copy; <a href="https://carto.com/">CARTO</a>'
          url="https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"
          maxZoom={19}
        />

        {/* Search Result Temporary Marker */}
        {searchedGeo && (
          <Marker position={[searchedGeo.lat, searchedGeo.lng]} icon={icons.searchedPin}>
            <Popup>
              <div className="text-xs">
                <div className="font-bold text-pink-400 mb-1">{searchedGeo.name}</div>
                <div className="text-slate-300 mb-1">{searchedGeo.formatted_address}</div>
                <div className="font-mono text-[10px] text-slate-400">
                  {searchedGeo.lat.toFixed(5)}, {searchedGeo.lng.toFixed(5)}
                </div>
              </div>
            </Popup>
          </Marker>
        )}

        {/* Incidents Markers */}
        {data?.incidents.map((inc) => {
          if (!inc.lat || !inc.lng) return null;
          const icon = inc.verification_status === "verified" ? icons.verified : inc.verification_status === "corroborated" ? icons.corroborated : inc.verification_status === "rejected" ? icons.rejected : icons.unverified;
          return (
            <Marker key={`inc-${inc.id}`} position={[inc.lat, inc.lng]} icon={icon}>
              <Popup>
                <div className="text-xs">
                  <div className="font-bold uppercase text-red-400 mb-1">Incident: {inc.type}</div>
                  <div className="text-slate-300 mb-1">{inc.description}</div>
                  <div className="font-mono text-[10px] text-slate-400">Severity: {inc.severity}</div>
                  <div className="font-mono text-[10px] text-slate-400">Verification: {inc.verification_status || "unverified"}</div>
                </div>
              </Popup>
            </Marker>
          );
        })}

        {/* Shelters Markers */}
        {data?.shelters.map((s) => {
          if (!s.lat || !s.lng) return null;
          return (
            <Marker key={`sh-${s.id}`} position={[s.lat, s.lng]} icon={icons.shelter}>
              <Popup>
                <div className="text-xs">
                  <div className="font-bold text-blue-400 mb-1">Shelter: {s.name}</div>
                  <div className="text-slate-300">Occupancy: {s.occupancy} / {s.capacity}</div>
                  <div className="text-slate-400">Water stock: {s.water_units} units</div>
                </div>
              </Popup>
            </Marker>
          );
        })}

        {/* Hospitals Markers */}
        {data?.hospitals.map((h) => {
          if (!h.lat || !h.lng) return null;
          return (
            <Marker key={`hosp-${h.id}`} position={[h.lat, h.lng]} icon={icons.hospital}>
              <Popup>
                <div className="text-xs">
                  <div className="font-bold text-emerald-400 mb-1">Hospital: {h.name}</div>
                  <div className="text-slate-300">Beds available: {h.bed_available} / {h.bed_total}</div>
                </div>
              </Popup>
            </Marker>
          );
        })}

        {/* Relief Teams */}
        {data?.relief_teams.map((t) => {
          if (!t.lat || !t.lng) return null;
          return (
            <Marker key={`team-${t.id}`} position={[t.lat, t.lng]} icon={icons.team}>
              <Popup>
                <div className="text-xs">
                  <div className="font-bold text-purple-400 mb-1">Relief Team: {t.name}</div>
                  <div className="text-slate-300">Status: {t.status}</div>
                </div>
              </Popup>
            </Marker>
          );
        })}
      </MapContainer>

      {/* Legend Overlay */}
      <div className="absolute bottom-3 left-3 z-[1000] bg-slate-900/90 backdrop-blur-md p-2.5 rounded-lg border border-slate-800 text-[11px] text-slate-300 flex flex-wrap gap-3 shadow-xl">
        <div className="flex items-center gap-1.5"><span className="w-3 h-3 rounded-full bg-red-500 inline-block"></span><span>Verified</span></div>
        <div className="flex items-center gap-1.5"><span className="w-3 h-3 rounded-full bg-orange-500 inline-block"></span><span>Corroborated</span></div>
        <div className="flex items-center gap-1.5"><span className="w-3 h-3 rounded-full bg-yellow-500 inline-block"></span><span>Unverified</span></div>
        <div className="flex items-center gap-1.5"><span className="w-3 h-3 rounded-full bg-blue-500 inline-block"></span><span>Shelter</span></div>
        <div className="flex items-center gap-1.5"><span className="w-3 h-3 rounded-full bg-emerald-500 inline-block"></span><span>Hospital</span></div>
        <div className="flex items-center gap-1.5"><span className="w-3 h-3 rounded-full bg-purple-500 inline-block"></span><span>Relief Team</span></div>
        <div className="flex items-center gap-1.5"><span className="w-3 h-3 rounded-full bg-pink-500 inline-block"></span><span>Searched Location</span></div>
      </div>
    </div>
  );
}
