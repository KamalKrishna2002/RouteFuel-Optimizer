import {useCallback, useEffect, useState, type FormEvent} from 'react';
import {AlertCircle, ArrowUpDown, Code2, Map as MapIcon, Navigation} from 'lucide-react';
import {ApiInspector} from './components/ApiInspector';
import {RouteMap} from './components/RouteMap';
import {StopLedger} from './components/StopLedger';
import type {RouteResponse} from './types/route';

const ROUTE_PRESETS = [
  {label: 'Chicago → Austin', start: 'Chicago, IL', finish: 'Austin, TX'},
  {label: 'NYC → Los Angeles', start: 'New York, NY', finish: 'Los Angeles, CA'},
  {label: 'Seattle → Miami', start: 'Seattle, WA', finish: 'Miami, FL'},
  {label: 'NYC → Boston', start: 'New York, NY', finish: 'Boston, MA'},
];

export default function App() {
  const [startInput, setStartInput] = useState('Chicago, IL');
  const [finishInput, setFinishInput] = useState('Austin, TX');
  const [activeTab, setActiveTab] = useState<'map' | 'api'>('map');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [routeData, setRouteData] = useState<RouteResponse | null>(null);
  const [selectedStopNumber, setSelectedStopNumber] = useState<number | null>(null);

  const runRouteQuery = useCallback(async (start: string, finish: string) => {
    setLoading(true);
    setError(null);
    setSelectedStopNumber(null);

    try {
      const res = await fetch('/api/route/', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({start, finish}),
      });
      const payload = await res.json();
      if (!res.ok) {
        setError(payload.error || 'Failed to compute route.');
        return;
      }
      setRouteData(payload as RouteResponse);
    } catch {
      setError('Unable to reach the Django routing service.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void runRouteQuery('Chicago, IL', 'Austin, TX');
  }, [runRouteQuery]);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void runRouteQuery(startInput, finishInput);
  };

  const handleSwap = () => {
    setStartInput(finishInput);
    setFinishInput(startInput);
  };

  const handlePreset = (start: string, finish: string) => {
    setStartInput(start);
    setFinishInput(finish);
    void runRouteQuery(start, finish);
  };

  const summary = routeData?.fuel_summary;

  return (
    <div className="flex h-screen w-full flex-col bg-slate-50 text-slate-900 overflow-hidden">
      {/* Top Bar Contract: Breadcrumb/title left, concise view switcher right */}
      <header className="flex h-14 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-4 lg:px-5">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-emerald-700 text-white">
            <Navigation className="h-3.5 w-3.5" />
          </div>
          <div className="flex items-baseline gap-2 min-w-0 truncate">
            <h1 className="font-display text-sm font-bold tracking-tight text-slate-900 truncate">
              RouteFuel Optimizer
            </h1>
            <span className="hidden sm:inline text-xs text-slate-400">/</span>
            <span className="hidden sm:inline text-xs text-slate-500 truncate">
              US Fuel-Optimal Dispatch · 500 mi Max Range · 10 MPG
            </span>
          </div>
        </div>

        <div className="flex items-center gap-1 rounded-md border border-slate-200 bg-slate-100 p-0.5 shrink-0">
          <button
            type="button"
            onClick={() => setActiveTab('map')}
            className={`flex items-center gap-1.5 rounded px-2.5 py-1 text-xs font-medium transition-colors whitespace-nowrap shrink-0 ${
              activeTab === 'map'
                ? 'bg-white text-slate-900 shadow-xs'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <MapIcon className="h-3.5 w-3.5" />
            Route Map
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('api')}
            className={`flex items-center gap-1.5 rounded px-2.5 py-1 text-xs font-medium transition-colors whitespace-nowrap shrink-0 ${
              activeTab === 'api'
                ? 'bg-white text-slate-900 shadow-xs'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Code2 className="h-3.5 w-3.5" />
            API Inspector
          </button>
        </div>
      </header>

      {/* Main Split Workspace */}
      <div className="flex flex-1 flex-col md:flex-row min-h-0 overflow-hidden">
        {/* Left Dispatch & Ledger Sidebar */}
        <aside className="flex w-full md:w-[330px] lg:w-[390px] xl:w-[410px] shrink-0 flex-col border-b md:border-b-0 md:border-r border-slate-200 bg-white max-h-[46vh] md:max-h-none overflow-y-auto">
          <form onSubmit={handleSubmit} className="border-b border-slate-200 p-4 space-y-3">
            <div className="space-y-2">
              <div>
                <label
                  htmlFor="start-location"
                  className="block text-[11px] font-semibold uppercase tracking-wider text-slate-500"
                >
                  Start Location (USA)
                </label>
                <input
                  id="start-location"
                  type="text"
                  value={startInput}
                  onChange={(e) => setStartInput(e.target.value)}
                  placeholder="City, State or US Address"
                  className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-emerald-600 focus:outline-none"
                  required
                />
              </div>

              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] text-slate-400">
                  Max range 500 mi · 50 gal tank · 10 MPG
                </span>
                <button
                  type="button"
                  onClick={handleSwap}
                  title="Swap start and finish"
                  className="flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium text-slate-500 hover:bg-slate-100 hover:text-slate-800 whitespace-nowrap shrink-0"
                >
                  <ArrowUpDown className="h-3 w-3" />
                  Swap
                </button>
              </div>

              <div>
                <label
                  htmlFor="finish-location"
                  className="block text-[11px] font-semibold uppercase tracking-wider text-slate-500"
                >
                  Finish Location (USA)
                </label>
                <input
                  id="finish-location"
                  type="text"
                  value={finishInput}
                  onChange={(e) => setFinishInput(e.target.value)}
                  placeholder="City, State or US Address"
                  className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-emerald-600 focus:outline-none"
                  required
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-md bg-emerald-700 px-3.5 py-2 text-xs font-semibold text-white transition-colors hover:bg-emerald-800 disabled:opacity-60 whitespace-nowrap"
            >
              {loading ? 'Optimizing Route & Stops...' : 'Find Optimal Fuel Route'}
            </button>

            <div className="flex flex-wrap gap-1.5 pt-0.5">
              {ROUTE_PRESETS.map((preset) => (
                <button
                  key={preset.label}
                  type="button"
                  onClick={() => handlePreset(preset.start, preset.finish)}
                  className="rounded border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-600 transition-colors hover:border-slate-300 hover:bg-slate-100 hover:text-slate-900 whitespace-nowrap"
                >
                  {preset.label}
                </button>
              ))}
            </div>
          </form>

          {error && (
            <div className="mx-4 mt-3 flex items-start gap-2 rounded-md border border-red-200 bg-red-50 px-3 py-2.5 text-xs text-red-800">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
              <span>{error}</span>
            </div>
          )}

          {/* Route Cost & Distance Summary Grid */}
          {summary && routeData && (
            <div className="border-b border-slate-200">
              <div className="grid grid-cols-2 divide-x divide-y divide-slate-200">
                <div className="px-4 py-3">
                  <div className="text-[11px] font-medium text-slate-500">Total Fuel Spend</div>
                  <div className="mt-0.5 font-mono text-lg font-bold text-emerald-700">
                    ${summary.total_fuel_cost.toFixed(2)}
                  </div>
                </div>
                <div className="px-4 py-3">
                  <div className="text-[11px] font-medium text-slate-500">Route Distance</div>
                  <div className="mt-0.5 font-mono text-lg font-bold text-slate-900">
                    {routeData.route.distance_miles.toLocaleString()}{' '}
                    <span className="text-xs font-normal text-slate-500">mi</span>
                  </div>
                </div>
                <div className="px-4 py-3">
                  <div className="text-[11px] font-medium text-slate-500">Total Fuel (10 MPG)</div>
                  <div className="mt-0.5 font-mono text-sm font-semibold text-slate-900">
                    {summary.total_gallons_consumed.toFixed(1)} gal
                  </div>
                </div>
                <div className="px-4 py-3">
                  <div className="text-[11px] font-medium text-slate-500">Blended Avg Price</div>
                  <div className="mt-0.5 font-mono text-sm font-semibold text-slate-900">
                    ${summary.average_price_per_gallon.toFixed(3)}/gal
                  </div>
                </div>
              </div>

              <div className="bg-slate-50 px-4 py-2 text-[11px] text-slate-600 flex flex-wrap items-center justify-between gap-2 border-t border-slate-200">
                <span className="font-mono">
                  Initial tank: {summary.starting_tank_gallons_used.toFixed(1)} gal ($
                  {summary.starting_tank_cost.toFixed(2)})
                </span>
                <span className="font-mono">
                  En-route: {summary.en_route_gallons_purchased.toFixed(1)} gal ($
                  {summary.en_route_fuel_cost.toFixed(2)})
                </span>
              </div>
            </div>
          )}

          {/* Optimal Fuel Stops Section */}
          <div className="flex-1 p-4">
            <div className="mb-2.5 flex items-center justify-between">
              <h2 className="font-display text-xs font-bold uppercase tracking-wider text-slate-700">
                Optimal Fuel Stops
              </h2>
              {routeData && (
                <span className="font-mono text-[11px] text-slate-500">
                  {routeData.diagnostics.elapsed_ms.toFixed(0)} ms ·{' '}
                  {routeData.diagnostics.external_api_calls.routing_api} routing call
                </span>
              )}
            </div>

            <StopLedger
              data={routeData}
              selectedStopNumber={selectedStopNumber}
              onSelectStop={(num) => {
                setSelectedStopNumber(num);
                setActiveTab('map');
              }}
              loading={loading}
            />
          </div>
        </aside>

        {/* Right Primary Map / API Inspector Canvas */}
        <main className="flex-1 min-h-0 relative">
          {activeTab === 'map' ? (
            <RouteMap
              data={routeData}
              selectedStopNumber={selectedStopNumber}
              onSelectStop={setSelectedStopNumber}
              loading={loading}
            />
          ) : (
            <ApiInspector start={startInput} finish={finishInput} data={routeData} />
          )}
        </main>
      </div>
    </div>
  );
}
