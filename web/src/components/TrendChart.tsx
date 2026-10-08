import { compareInstants, formatDay, type Instant } from "@/lib/date"

/**
 * An outcome's readings over time, against what it must be.
 *
 * Placed by date, not by rank: three readings over three months and three over
 * three days are different stories, and the evenly-spaced sparkline told them
 * the same — a reading added in October looked exactly like no reading added
 * (2026-10-07). The band the outcome asks for is shaded, so whether a point is
 * inside it is visible without reading a number.
 */
export function TrendChart({
  entries,
  min,
  max,
  unit,
}: {
  entries: { value: number; recorded_at: Instant }[]
  /** The band the outcome asks for, either end open. */
  min: number | null
  max: number | null
  unit?: string | null
}) {
  if (entries.length === 0) return null
  const W = 600
  const H = 160
  const L = 44 // room for the band labels
  const B = 20 // room for the date labels
  const sorted = [...entries].sort((a, b) => compareInstants(a.recorded_at, b.recorded_at))
  const ts = sorted.map((e) => new Date(e.recorded_at).getTime())
  const t0 = ts[0]
  const t1 = Math.max(ts[ts.length - 1], t0 + 86_400_000)
  const vals = sorted.map((e) => e.value)
  const lo = Math.min(...vals, ...(min != null ? [min] : []), ...(max != null ? [max] : []))
  const hi = Math.max(...vals, ...(min != null ? [min] : []), ...(max != null ? [max] : []))
  const padV = (hi - lo || 1) * 0.15
  const vLo = lo - padV
  const vHi = hi + padV
  const x = (t: number) => L + ((t - t0) / (t1 - t0)) * (W - L - 8)
  const y = (v: number) => 8 + (1 - (v - vLo) / (vHi - vLo)) * (H - B - 8)
  const bandTop = y(max ?? vHi)
  const bandBottom = y(min ?? vLo)
  // The axis edge holds the number alone — the unit made "100 mg/dL" too wide
  // for the margin and left only "mg/dL" showing. The unit rides in the tooltip.
  const num = (v: number) => `${Number.isInteger(v) ? v : v.toFixed(1)}`
  const label = (v: number) => `${num(v)}${unit ? ` ${unit}` : ""}`

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Readings over time">
      {(min != null || max != null) && (
        <rect
          x={L}
          y={bandTop}
          width={W - L - 8}
          height={Math.max(0, bandBottom - bandTop)}
          className="fill-emerald-500/10"
        />
      )}
      {[min, max].map(
        (v, i) =>
          v != null && (
            <g key={i}>
              <line
                x1={L}
                x2={W - 8}
                y1={y(v)}
                y2={y(v)}
                className="stroke-emerald-500/60"
                strokeDasharray="4 3"
              />
              <text x={L - 4} y={y(v) + 3} textAnchor="end" className="fill-emerald-700 text-[10px]">
                {num(v)}
              </text>
            </g>
          ),
      )}
      <polyline
        points={sorted.map((e, i) => `${x(ts[i]).toFixed(1)},${y(e.value).toFixed(1)}`).join(" ")}
        fill="none"
        className="stroke-indigo-500"
        strokeWidth={2}
      />
      {sorted.map((e, i) => (
        <g key={i}>
          <circle cx={x(ts[i])} cy={y(e.value)} r={3.5} className="fill-indigo-600" />
          <title>
            {label(e.value)} · {formatDay(e.recorded_at)}
          </title>
        </g>
      ))}
      <text x={L} y={H - 4} className="fill-slate-400 text-[10px]">
        {formatDay(sorted[0].recorded_at)}
      </text>
      <text x={W - 8} y={H - 4} textAnchor="end" className="fill-slate-400 text-[10px]">
        {formatDay(sorted[sorted.length - 1].recorded_at)}
      </text>
    </svg>
  )
}
