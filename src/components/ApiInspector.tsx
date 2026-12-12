import {Check, Copy} from 'lucide-react';
import {useState} from 'react';
import type {RouteResponse} from '../types/route';

interface ApiInspectorProps {
  start: string;
  finish: string;
  data: RouteResponse | null;
}

export function ApiInspector({start, finish, data}: ApiInspectorProps) {
  const [copiedCurl, setCopiedCurl] = useState(false);
  const [copiedJson, setCopiedJson] = useState(false);

  const curlCmd = `curl -X POST "${window.location.origin}/api/route/" \\
  -H "Content-Type: application/json" \\
  -d '${JSON.stringify({start, finish})}'`;

  const previewJson = data
    ? JSON.stringify(
        {
          ...data,
          route: {
            ...data.route,
            geometry: {
              type: data.route.geometry.type,
              coordinates_count: data.route.geometry.coordinates.length,
              coordinates_sample: data.route.geometry.coordinates.slice(0, 3),
            },
          },
        },
        null,
        2
      )
    : '// Submit a route query to inspect the Django REST API payload';

  const copyText = async (text: string, setter: (v: boolean) => void) => {
    try {
      await navigator.clipboard.writeText(text);
      setter(true);
      setTimeout(() => setter(false), 1800);
    } catch {
      // Clipboard blocked in sandboxed iframe fallback ignored
    }
  };

  return (
    <div className="h-full overflow-y-auto bg-slate-50 p-5">
      <div className="mx-auto max-w-4xl space-y-4">
        <div className="rounded-md border border-slate-200 bg-white p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-display text-sm font-bold text-slate-900">
                Django REST Endpoint
              </h2>
              <p className="mt-0.5 text-xs text-slate-500">
                Supports both <span className="font-mono text-slate-700">POST /api/route/</span> and{' '}
                <span className="font-mono text-slate-700">
                  GET /api/route/?start=...&amp;finish=...
                </span>
              </p>
            </div>

            {data && (
              <div className="flex items-center gap-3 font-mono text-xs text-slate-600">
                <span>200 OK</span>
                <span className="text-slate-300">·</span>
                <span>{data.diagnostics.elapsed_ms.toFixed(1)} ms</span>
                <span className="text-slate-300">·</span>
                <span className="text-emerald-700 font-medium">
                  {data.diagnostics.external_api_calls.routing_api} routing API call
                </span>
              </div>
            )}
          </div>

          <div className="mt-3 relative rounded-md border border-slate-200 bg-slate-950 p-3 text-xs text-slate-100">
            <button
              type="button"
              onClick={() => copyText(curlCmd, setCopiedCurl)}
              className="absolute top-2.5 right-2.5 flex items-center gap-1 rounded border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-800 whitespace-nowrap"
            >
              {copiedCurl ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
              {copiedCurl ? 'Copied' : 'Copy cURL'}
            </button>
            <pre className="overflow-x-auto pr-24 font-mono leading-relaxed">{curlCmd}</pre>
          </div>
        </div>

        {data && (
          <div className="grid grid-cols-2 sm:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-slate-200 rounded-md border border-slate-200 bg-white">
            <div className="p-3.5">
              <div className="text-[11px] font-medium text-slate-500">Routing API Calls</div>
              <div className="mt-1 font-mono text-base font-bold text-slate-900">
                {data.diagnostics.external_api_calls.routing_api}
              </div>
            </div>
            <div className="p-3.5">
              <div className="text-[11px] font-medium text-slate-500">Geocoding API Calls</div>
              <div className="mt-1 font-mono text-base font-bold text-slate-900">
                {data.diagnostics.external_api_calls.geocoding_api}
              </div>
            </div>
            <div className="p-3.5">
              <div className="text-[11px] font-medium text-slate-500">Corridor Stations Checked</div>
              <div className="mt-1 font-mono text-base font-bold text-slate-900">
                {data.diagnostics.corridor_candidates_evaluated.toLocaleString()}
              </div>
            </div>
            <div className="p-3.5">
              <div className="text-[11px] font-medium text-slate-500">US Station Index</div>
              <div className="mt-1 font-mono text-base font-bold text-slate-900">
                {data.diagnostics.station_database_count.toLocaleString()}
              </div>
            </div>
          </div>
        )}

        <div className="rounded-md border border-slate-200 bg-white">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-2.5">
            <span className="text-xs font-semibold text-slate-800">
              JSON Response Payload (LineString abbreviated for display)
            </span>
            <button
              type="button"
              onClick={() => copyText(data ? JSON.stringify(data, null, 2) : '', setCopiedJson)}
              className="flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-50 whitespace-nowrap"
            >
              {copiedJson ? <Check className="h-3 w-3 text-emerald-600" /> : <Copy className="h-3 w-3" />}
              {copiedJson ? 'Copied Full JSON' : 'Copy Full JSON'}
            </button>
          </div>
          <pre className="max-h-[480px] overflow-auto p-4 font-mono text-[11px] leading-relaxed text-slate-800">
            {previewJson}
          </pre>
        </div>
      </div>
    </div>
  );
}
