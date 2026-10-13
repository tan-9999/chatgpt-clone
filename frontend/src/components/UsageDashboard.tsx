"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import type { UsageSummary } from "@/lib/types";

const num = (n: number | null) => (n === null ? "–" : n.toLocaleString());

export function UsageDashboard() {
  const [days, setDays] = useState(30);
  const [data, setData] = useState<UsageSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .usageSummary(days)
      .then((d) => {
        if (!cancelled) {
          setData(d);
          setError(null);
        }
      })
      .catch((e) => {
        if (!cancelled)
          setError(e instanceof Error ? e.message : "Failed to load usage.");
      });
    return () => {
      cancelled = true;
    };
  }, [days]);

  const maxDay = Math.max(
    1,
    ...(data?.by_day.map((d) => d.total_tokens) ?? [1]),
  );
  const cards: [string, string][] = data
    ? [
        ["Requests", num(data.totals.requests)],
        ["Total tokens", num(data.totals.total_tokens)],
        [
          "Avg latency",
          data.totals.avg_latency_ms === null
            ? "–"
            : `${(data.totals.avg_latency_ms / 1000).toFixed(1)} s`,
        ],
        [
          "Avg first token",
          data.totals.avg_ttft_ms === null
            ? "–"
            : `${data.totals.avg_ttft_ms} ms`,
        ],
      ]
    : [];

  return (
    <div className="h-dvh overflow-y-auto p-6">
      <div className="mx-auto max-w-3xl space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-semibold">Usage</h1>
          <div className="flex items-center gap-3 text-sm">
            <select
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              className="rounded-lg border border-zinc-700 bg-zinc-900 px-2 py-1.5"
            >
              <option value={7}>Last 7 days</option>
              <option value={30}>Last 30 days</option>
              <option value={90}>Last 90 days</option>
            </select>
            <Link href="/chat" className="text-indigo-400 hover:underline">
              Back to chat
            </Link>
          </div>
        </div>

        {error && <p className="text-sm text-red-400">{error}</p>}
        {!data && !error && <p className="text-zinc-500">Loading…</p>}

        {data && (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {cards.map(([label, value]) => (
                <div
                  key={label}
                  className="rounded-xl border border-zinc-800 bg-zinc-900 p-4"
                >
                  <p className="text-xs text-zinc-500">{label}</p>
                  <p className="mt-1 text-xl font-semibold">{value}</p>
                </div>
              ))}
            </div>

            <section>
              <h2 className="mb-2 text-sm font-medium text-zinc-300">
                Tokens per day
              </h2>
              {data.by_day.length === 0 && (
                <p className="text-sm text-zinc-500">No usage yet.</p>
              )}
              <div className="space-y-1.5">
                {data.by_day.map((d) => (
                  <div key={d.date} className="flex items-center gap-3 text-xs">
                    <span className="w-24 shrink-0 text-zinc-500">
                      {d.date}
                    </span>
                    <div className="h-4 flex-1 rounded bg-zinc-900">
                      <div
                        className="h-4 rounded bg-indigo-600"
                        style={{ width: `${(d.total_tokens / maxDay) * 100}%` }}
                      />
                    </div>
                    <span className="w-20 shrink-0 text-right text-zinc-400">
                      {d.total_tokens.toLocaleString()}
                    </span>
                  </div>
                ))}
              </div>
            </section>

            <section>
              <h2 className="mb-2 text-sm font-medium text-zinc-300">
                By model
              </h2>
              <table className="w-full text-left text-sm">
                <thead className="text-xs text-zinc-500">
                  <tr>
                    <th className="py-1">Model</th>
                    <th>Requests</th>
                    <th>Tokens</th>
                    <th>Avg latency</th>
                    <th>Avg first token</th>
                  </tr>
                </thead>
                <tbody>
                  {data.by_model.map((m) => (
                    <tr key={m.model} className="border-t border-zinc-800">
                      <td className="py-1.5">{m.model}</td>
                      <td>{num(m.requests)}</td>
                      <td>{num(m.total_tokens)}</td>
                      <td>
                        {m.avg_latency_ms === null
                          ? "–"
                          : `${m.avg_latency_ms} ms`}
                      </td>
                      <td>
                        {m.avg_ttft_ms === null ? "–" : `${m.avg_ttft_ms} ms`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          </>
        )}
      </div>
    </div>
  );
}
