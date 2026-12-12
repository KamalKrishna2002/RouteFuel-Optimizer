import {Fuel, MapPin} from 'lucide-react';
import type {FuelStop, RouteResponse} from '../types/route';

interface StopLedgerProps {
  data: RouteResponse | null;
  selectedStopNumber: number | null;
  onSelectStop: (stopNumber: number) => void;
  loading: boolean;
}

export function StopLedger({data, selectedStopNumber, onSelectStop, loading}: StopLedgerProps) {
  if (loading) {
    return (
      <div className="space-y-2">
        {[1, 2, 3].map((n) => (
          <div
            key={n}
            className="h-[76px] animate-pulse rounded-md border border-slate-200 bg-slate-100/80"
          />
        ))}
      </div>
    );
  }

  if (!data) {
    return (
      <div className="rounded-md border border-dashed border-slate-300 bg-slate-50 px-4 py-6 text-center">
        <Fuel className="mx-auto h-5 w-5 text-slate-400" />
        <p className="mt-2 text-sm font-medium text-slate-700">No route calculated yet</p>
        <p className="mt-1 text-xs text-slate-500">
          Enter any two US locations above to calculate optimal refueling stops and fuel cost.
        </p>
      </div>
    );
  }

  if (data.fuel_stops.length === 0) {
    const rec: FuelStop | null = data.recommended_single_tank_station;
    return (
      <div className="space-y-2.5">
        <div className="rounded-md border border-emerald-200 bg-emerald-50/70 px-3.5 py-2.5 text-xs text-emerald-900">
          <div className="font-semibold">Single-Tank Route (No Mid-Route Stops Required)</div>
          <p className="mt-0.5 text-emerald-800">
            Total distance ({data.route.distance_miles.toFixed(1)} mi) is within the 500-mile
            vehicle range. Trip fuel is priced from the lowest-cost nearby station below.
          </p>
        </div>

        {rec && (
          <button
            type="button"
            onClick={() => onSelectStop(rec.stop_number)}
            className={`w-full rounded-md border px-3.5 py-2.5 text-left transition-colors ${
              selectedStopNumber === rec.stop_number
                ? 'border-amber-500 bg-amber-50/40'
                : 'border-slate-200 bg-white hover:bg-slate-50'
            }`}
          >
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="text-xs font-semibold text-slate-900 truncate">{rec.name}</div>
                <div className="mt-0.5 text-[11px] text-slate-500 truncate">
                  {rec.city}, {rec.state} · OPIS #{rec.opis_id}
                </div>
              </div>
              <div className="text-right shrink-0">
                <div className="font-mono text-xs font-semibold text-slate-900">
                  ${rec.retail_price.toFixed(3)}/gal
                </div>
                <div className="font-mono text-[11px] text-emerald-700">
                  {rec.gallons_purchased.toFixed(1)} gal · ${rec.stop_cost.toFixed(2)}
                </div>
              </div>
            </div>
          </button>
        )}
      </div>
    );
  }

  return (
    <div className="divide-y divide-slate-200 rounded-md border border-slate-200 bg-white">
      {data.fuel_stops.map((stop) => {
        const active = selectedStopNumber === stop.stop_number;
        return (
          <button
            key={stop.stop_number}
            type="button"
            onClick={() => onSelectStop(stop.stop_number)}
            className={`w-full px-3.5 py-2.5 text-left transition-colors ${
              active ? 'bg-amber-50/60' : 'hover:bg-slate-50'
            }`}
          >
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-start gap-2.5 min-w-0">
                <span
                  className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full font-mono text-[11px] font-bold text-white ${
                    active ? 'bg-amber-700' : 'bg-amber-600'
                  }`}
                >
                  {stop.stop_number}
                </span>
                <div className="min-w-0">
                  <div className="truncate text-xs font-semibold text-slate-900">{stop.name}</div>
                  <div className="mt-0.5 flex items-center gap-1 text-[11px] text-slate-500 truncate">
                    <MapPin className="h-3 w-3 shrink-0 text-slate-400" />
                    <span className="truncate">
                      {stop.city}, {stop.state}
                    </span>
                    <span>·</span>
                    <span className="font-mono">Mile {stop.route_mile.toFixed(0)}</span>
                    {stop.leg_distance_miles !== undefined && (
                      <>
                        <span>·</span>
                        <span className="font-mono">Leg {stop.leg_distance_miles.toFixed(0)} mi</span>
                      </>
                    )}
                  </div>
                </div>
              </div>

              <div className="shrink-0 text-right">
                <div className="font-mono text-xs font-semibold text-slate-900">
                  ${stop.retail_price.toFixed(3)}/gal
                </div>
                <div className="mt-0.5 font-mono text-[11px] text-emerald-700">
                  +{stop.gallons_purchased.toFixed(1)} gal · ${stop.stop_cost.toFixed(2)}
                </div>
              </div>
            </div>
          </button>
        );
      })}
    </div>
  );
}
