import {useEffect, useRef} from 'react';
import L from 'leaflet';
import type {FuelStop, RouteResponse} from '../types/route';

interface RouteMapProps {
  data: RouteResponse | null;
  selectedStopNumber: number | null;
  onSelectStop: (stopNumber: number) => void;
  loading: boolean;
}

function escapeHtml(value: string): string {
  return value
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

export function RouteMap({data, selectedStopNumber, onSelectStop, loading}: RouteMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);
  const markerMapRef = useRef<Map<number, L.Marker>>(new Map());

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [39.5, -98.35],
      zoom: 4,
      zoomControl: false,
    });

    L.control.zoom({position: 'bottomright'}).addTo(map);

    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19,
    }).addTo(map);

    const group = L.layerGroup().addTo(map);
    mapRef.current = map;
    layerGroupRef.current = group;

    return () => {
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const group = layerGroupRef.current;
    if (!map || !group) return;

    group.clearLayers();
    markerMapRef.current.clear();

    if (!data) return;

    const latLngs: L.LatLngTuple[] = data.route.geometry.coordinates.map(([lon, lat]) => [lat, lon]);

    // Outer subtle casing + crisp emerald route line
    L.polyline(latLngs, {
      color: '#064e3b',
      weight: 6,
      opacity: 0.2,
    }).addTo(group);

    const routeLine = L.polyline(latLngs, {
      color: '#059669',
      weight: 3.5,
      opacity: 0.95,
    }).addTo(group);

    const startIcon = L.divIcon({
      className: 'routefuel-pin',
      iconSize: [28, 28],
      iconAnchor: [14, 14],
      html: `<div style="width:28px;height:28px;border-radius:9999px;background:#0f172a;color:#ffffff;border:2.5px solid #ffffff;box-shadow:0 2px 8px rgba(15,23,42,0.35);display:flex;align-items:center;justify-content:center;font-family:'JetBrains Mono',monospace;font-size:11px;font-weight:700;">A</div>`,
    });

    const finishIcon = L.divIcon({
      className: 'routefuel-pin',
      iconSize: [28, 28],
      iconAnchor: [14, 14],
      html: `<div style="width:28px;height:28px;border-radius:9999px;background:#059669;color:#ffffff;border:2.5px solid #ffffff;box-shadow:0 2px 8px rgba(5,150,105,0.4);display:flex;align-items:center;justify-content:center;font-family:'JetBrains Mono',monospace;font-size:11px;font-weight:700;">B</div>`,
    });

    L.marker([data.start.latitude, data.start.longitude], {icon: startIcon})
      .bindPopup(
        `<div style="min-width:170px;">
          <div style="font-size:11px;font-weight:600;color:#64748b;text-transform:uppercase;letter-spacing:0.04em;">Start Origin</div>
          <div style="font-size:13px;font-weight:700;color:#0f172a;margin-top:2px;">${escapeHtml(data.start.display_name)}</div>
          <div style="font-size:11px;color:#475569;font-family:'JetBrains Mono',monospace;margin-top:4px;">50.0 gal full tank · 500 mi range</div>
        </div>`
      )
      .addTo(group);

    L.marker([data.finish.latitude, data.finish.longitude], {icon: finishIcon})
      .bindPopup(
        `<div style="min-width:170px;">
          <div style="font-size:11px;font-weight:600;color:#059669;text-transform:uppercase;letter-spacing:0.04em;">Destination</div>
          <div style="font-size:13px;font-weight:700;color:#0f172a;margin-top:2px;">${escapeHtml(data.finish.display_name)}</div>
          <div style="font-size:11px;color:#475569;font-family:'JetBrains Mono',monospace;margin-top:4px;">${data.route.distance_miles.toLocaleString()} mi · $${data.fuel_summary.total_fuel_cost.toFixed(2)} total fuel</div>
        </div>`
      )
      .addTo(group);

    const stopsToPlot: FuelStop[] =
      data.fuel_stops.length > 0
        ? data.fuel_stops
        : data.recommended_single_tank_station
          ? [data.recommended_single_tank_station]
          : [];

    for (const stop of stopsToPlot) {
      const isSelected = selectedStopNumber === stop.stop_number;
      const stopIcon = L.divIcon({
        className: 'routefuel-pin',
        iconSize: [28, 28],
        iconAnchor: [14, 14],
        html: `<div style="width:28px;height:28px;border-radius:9999px;background:${
          isSelected ? '#b45309' : '#d97706'
        };color:#ffffff;border:2.5px solid #ffffff;box-shadow:0 2px 10px rgba(217,119,6,0.45);display:flex;align-items:center;justify-content:center;font-family:'JetBrains Mono',monospace;font-size:11px;font-weight:700;">${
          stop.stop_number
        }</div>`,
      });

      const marker = L.marker([stop.latitude, stop.longitude], {icon: stopIcon})
        .bindPopup(
          `<div style="min-width:210px;">
            <div style="font-size:11px;font-weight:600;color:#d97706;text-transform:uppercase;letter-spacing:0.04em;">
              ${data.fuel_stops.length > 0 ? `Fuel Stop #${stop.stop_number}` : 'Origin / Corridor Fuel'} · Mile ${stop.route_mile.toFixed(1)}
            </div>
            <div style="font-size:13px;font-weight:700;color:#0f172a;margin-top:2px;">${escapeHtml(stop.name)}</div>
            <div style="font-size:12px;color:#475569;margin-top:2px;">${escapeHtml(stop.address)}<br/>${escapeHtml(stop.city)}, ${escapeHtml(stop.state)}</div>
            <div style="margin-top:8px;padding-top:6px;border-top:1px solid #e2e8f0;display:flex;justify-content:space-between;font-family:'JetBrains Mono',monospace;font-size:12px;">
              <span style="color:#0f172a;font-weight:600;">$${stop.retail_price.toFixed(3)}/gal</span>
              <span style="color:#059669;font-weight:600;">+${stop.gallons_purchased.toFixed(1)} gal ($${stop.stop_cost.toFixed(2)})</span>
            </div>
          </div>`
        )
        .on('click', () => onSelectStop(stop.stop_number))
        .addTo(group);

      markerMapRef.current.set(stop.stop_number, marker);
    }

    const bounds = routeLine.getBounds();
    if (bounds.isValid()) {
      map.fitBounds(bounds, {padding: [42, 42]});
    }
  }, [data, selectedStopNumber, onSelectStop]);

  useEffect(() => {
    if (selectedStopNumber == null) return;
    const marker = markerMapRef.current.get(selectedStopNumber);
    const map = mapRef.current;
    if (marker && map) {
      map.panTo(marker.getLatLng(), {animate: true});
      marker.openPopup();
    }
  }, [selectedStopNumber]);

  return (
    <div className="relative h-full w-full bg-slate-100">
      <div ref={containerRef} className="h-full w-full z-0" />

      {data && (
        <div className="pointer-events-none absolute top-3 left-3 right-3 z-[400] flex flex-wrap items-center justify-between gap-2">
          <div className="pointer-events-auto rounded-md border border-slate-200 bg-white/95 px-3 py-1.5 backdrop-blur-sm">
            <div className="flex flex-wrap items-center gap-x-2 text-xs text-slate-600">
              <span className="font-semibold text-slate-900">
                {data.start.display_name} &rarr; {data.finish.display_name}
              </span>
              <span className="text-slate-300">·</span>
              <span className="font-mono text-slate-700">
                {data.route.distance_miles.toLocaleString()} mi
              </span>
              <span className="text-slate-300">·</span>
              <span className="font-mono text-slate-700">
                {Math.floor(data.route.duration_minutes / 60)}h{' '}
                {Math.round(data.route.duration_minutes % 60)}m
              </span>
              <span className="text-slate-300">·</span>
              <span className="font-mono text-emerald-700 font-medium">
                {data.fuel_summary.stops_required}{' '}
                {data.fuel_summary.stops_required === 1 ? 'stop' : 'stops'}
              </span>
            </div>
          </div>

          <div className="pointer-events-auto hidden sm:flex items-center gap-3 rounded-md border border-slate-200 bg-white/95 px-3 py-1.5 text-xs text-slate-600 backdrop-blur-sm">
            <span className="flex items-center gap-1.5">
              <span className="inline-block h-2.5 w-2.5 rounded-full bg-slate-900" />
              Origin
            </span>
            <span className="flex items-center gap-1.5">
              <span className="inline-block h-2.5 w-2.5 rounded-full bg-amber-600" />
              Fuel Stop
            </span>
            <span className="flex items-center gap-1.5">
              <span className="inline-block h-2.5 w-2.5 rounded-full bg-emerald-600" />
              Destination
            </span>
          </div>
        </div>
      )}

      {loading && (
        <div className="absolute inset-0 z-[500] flex items-center justify-center bg-slate-50/70 backdrop-blur-[1px]">
          <div className="rounded-md border border-slate-200 bg-white px-4 py-3 text-xs font-medium text-slate-700 shadow-sm">
            Computing optimal route &amp; 500-mile refueling schedule...
          </div>
        </div>
      )}
    </div>
  );
}
