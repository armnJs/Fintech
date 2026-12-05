"use client";

import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import type { FieldMapPoint, SentimentCity } from "@/lib/types";

interface Props {
  mode: "gps" | "sentiment";
  fieldPoints: FieldMapPoint[];
  sentimentCities: SentimentCity[];
}

export default function IndiaLeafletMap({ mode, fieldPoints, sentimentCities }: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [21.1458, 79.0882],
      zoom: 5,
      zoomControl: true,
    });

    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 18,
    }).addTo(map);

    layerGroupRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const group = layerGroupRef.current;
    if (!group) return;
    group.clearLayers();

    if (mode === "gps") {
      fieldPoints.forEach((pt) => {
        const color =
          pt.sentiment_label === "POSITIVE"
            ? "#10b981"
            : pt.sentiment_label === "NEGATIVE"
            ? "#f43f5e"
            : "#38bdf8";

        const marker = L.circleMarker([pt.gps_lat, pt.gps_lng], {
          radius: 8,
          color,
          fillColor: color,
          fillOpacity: 0.75,
          weight: 2,
        });

        marker.bindPopup(
          `<div style="font-size:12px;line-height:1.4">
            <strong>${pt.account_no} — ${pt.borrower_name}</strong><br/>
            <span>Agent: ${pt.agent_name}</span><br/>
            <span>${pt.visit_type} · ${new Date(pt.checked_in_at).toLocaleString()}</span><br/>
            ${pt.note_text ? `<em>"${pt.note_text}"</em><br/>` : ""}
            <span>GPS: ${pt.gps_lat.toFixed(4)}, ${pt.gps_lng.toFixed(4)}</span>
          </div>`
        );
        marker.addTo(group);
      });
    } else {
      sentimentCities.forEach((city) => {
        const color =
          city.overall_mood === "POSITIVE"
            ? "#10b981"
            : city.overall_mood === "NEGATIVE"
            ? "#f43f5e"
            : "#f59e0b";

        const marker = L.circleMarker([city.lat, city.lng], {
          radius: Math.min(26, 10 + city.cases * 2.5),
          color,
          fillColor: color,
          fillOpacity: 0.45,
          weight: 2,
        });

        marker.bindPopup(
          `<div style="font-size:12px;line-height:1.4">
            <strong>${city.city}, ${city.state}</strong><br/>
            <span>Mood: <strong>${city.overall_mood}</strong> (avg ${city.avg_score})</span><br/>
            <span>Cases: ${city.cases} (+${city.positive} / ~${city.neutral} / -${city.negative})</span>
          </div>`
        );
        marker.addTo(group);
      });
    }
  }, [mode, fieldPoints, sentimentCities]);

  return <div ref={containerRef} className="h-[360px] w-full rounded-xl border border-stone-200" />;
}
