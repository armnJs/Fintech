"use client";

import { useEffect, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import * as echarts from "echarts";
import type { SentimentCity, SentimentState } from "@/lib/types";

const ReactECharts = dynamic(() => import("echarts-for-react"), { ssr: false });

interface Props {
  states: SentimentState[];
  cities: SentimentCity[];
}

interface GeoFeature {
  type: string;
  properties: Record<string, unknown>;
  geometry: unknown;
}

interface GeoJsonCollection {
  type: string;
  features: GeoFeature[];
}

let mapsRegistered = false;

export default function IndiaChoroplethMap({ states, cities }: Props) {
  const [geoReady, setGeoReady] = useState(mapsRegistered);

  useEffect(() => {
    if (mapsRegistered) {
      setGeoReady(true);
      return;
    }
    Promise.all([
      fetch("/world.geojson").then((r) => r.json()),
      fetch("/india-states.geojson").then((r) => r.json()),
    ])
      .then(([worldJson, indiaJson]: [GeoJsonCollection, GeoJsonCollection]) => {
        for (const f of indiaJson.features || []) {
          if (f.properties) {
            f.properties.name =
              f.properties.ST_NM || f.properties.NAME_1 || f.properties.name || "";
          }
        }
        echarts.registerMap("world", worldJson as Parameters<typeof echarts.registerMap>[1]);
        echarts.registerMap("india", indiaJson as Parameters<typeof echarts.registerMap>[1]);
        mapsRegistered = true;
        setGeoReady(true);
      })
      .catch(() => {
        setGeoReady(false);
      });
  }, []);

  const option = useMemo(() => {
    const stateMap = new Map<string, SentimentState>();
    for (const s of states) {
      stateMap.set(s.state.toLowerCase(), s);
    }

    const mapData = states.map((s) => ({
      name: s.state,
      value: s.avg_score, // -1 to 1
      sentiment: s,
    }));

    return {
      backgroundColor: "#F8FAFC",
      tooltip: {
        trigger: "item",
        backgroundColor: "#FFFFFF",
        borderColor: "#E2E8F0",
        borderWidth: 1,
        padding: 12,
        textStyle: { color: "#0F172A", fontSize: 12 },
        formatter: (params: {
          name: string;
          data?: { sentiment?: SentimentState };
        }) => {
          const st = params.data?.sentiment || stateMap.get(params.name.toLowerCase());
          if (!st) {
            return `<div style="font-weight:700">${params.name}</div><div style="color:#64748B;font-size:11px">No active cases</div>`;
          }
          const pct = Math.round((st.avg_score + 1) * 50);
          const moodLabel =
            st.overall_mood === "POSITIVE"
              ? "Positive"
              : st.overall_mood === "NEGATIVE"
                ? "Negative"
                : "Neutral";
          const stateCities = cities.filter(
            (c) => c.state.toLowerCase() === st.state.toLowerCase()
          );

          const cityRows = stateCities
            .slice(0, 4)
            .map((c) => {
              const cpct = Math.round((c.avg_score + 1) * 50);
              const barColor =
                cpct >= 60 ? "#10B981" : cpct >= 40 ? "#F59E0B" : "#DC2626";
              return `
                <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:4px;font-size:11px">
                  <span style="color:#334155;min-width:72px">${c.city}</span>
                  <div style="flex:1;height:6px;background:#E2E8F0;border-radius:999px;overflow:hidden;min-width:64px">
                    <div style="width:${cpct}%;height:100%;background:${barColor};border-radius:999px"></div>
                  </div>
                  <span style="color:#0F172A;font-weight:600;min-width:28px;text-align:right">${cpct}%</span>
                </div>
              `;
            })
            .join("");

          return `
            <div style="min-width:190px">
              <div style="font-weight:700;font-size:13px;color:#0F172A">${st.state}</div>
              <div style="margin-top:2px;font-size:12px;color:#334155">
                Sentiment: <strong style="color:#0F172A">${pct}%</strong> ${moodLabel}
              </div>
              ${
                cityRows
                  ? `<div style="margin-top:8px;padding-top:6px;border-top:1px solid #E2E8F0">
                       <div style="font-size:11px;font-weight:600;color:#64748B;margin-bottom:2px">City Level:</div>
                       ${cityRows}
                     </div>`
                  : ""
              }
            </div>
          `;
        },
      },
      visualMap: {
        show: false,
        min: -1,
        max: 1,
        seriesIndex: 1,
        inRange: {
          color: ["#B91C1C", "#DC2626", "#F59E0B", "#34D399", "#047857"],
        },
      },
      series: [
        {
          name: "World Base",
          type: "map",
          map: "world",
          roam: false,
          boundingCoords: [
            [66, 6],
            [98, 37],
          ],
          zoom: 1,
          silent: true,
          itemStyle: {
            areaColor: "#E5E7EB",
            borderColor: "#FFFFFF",
            borderWidth: 0.7,
          },
        },
        {
          name: "India States",
          type: "map",
          map: "india",
          roam: false,
          boundingCoords: [
            [66, 6],
            [98, 37],
          ],
          zoom: 1,
          itemStyle: {
            areaColor: "#E2E8F0",
            borderColor: "#FFFFFF",
            borderWidth: 0.9,
          },
          emphasis: {
            label: { show: false },
            itemStyle: { areaColor: undefined },
          },
          data: mapData,
        },
      ],
    };
  }, [states, cities]);

  if (!geoReady) {
    return (
      <div className="flex h-[340px] items-center justify-center rounded-xl border border-stone-200 bg-[#F8FAFC] text-xs text-stone-500">
        Loading India Sentiment Map...
      </div>
    );
  }

  return (
    <div className="h-[340px] w-full overflow-hidden rounded-xl border border-stone-200 bg-[#F8FAFC]">
      <ReactECharts option={option} style={{ height: "100%", width: "100%" }} />
    </div>
  );
}
