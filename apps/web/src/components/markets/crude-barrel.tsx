import { formatChange, formatDate, formatNumber } from "@/lib/format";

interface CrudeBarrelProps {
  /** Latest days of cover. */
  days: number;
  /** Mean over the chart window; null to hide the line. */
  avgDays: number | null;
  /** Top of the scale: the highest value in the chart window, so the barrel is full at that value. */
  maxDays: number;
  date: string;
  /** e.g. "5-year". */
  windowLabel: string;
}

const W = 120;
const H = 190;
const TOP = 16;
const BOTTOM = H - 16;
const LEFT = 20;
const RIGHT = W - 20;
/** Barrel bulge: how far the staves bow out at mid-height (SVG units). */
const BULGE = 8;
/** Hoops, as fractions of the height from the top. */
const HOOPS = [0.14, 0.38, 0.62, 0.86];

function yOf(days: number, maxDays: number): number {
  const share = maxDays > 0 ? Math.min(1, Math.max(0, days / maxDays)) : 0;
  return BOTTOM - share * (BOTTOM - TOP);
}

/** Outline of a barrel: straight top and bottom, staves bowing out at mid-height. */
const BODY = [
  `M${LEFT} ${TOP}`,
  `L${RIGHT} ${TOP}`,
  `Q${RIGHT + BULGE * 2} ${(TOP + BOTTOM) / 2} ${RIGHT} ${BOTTOM}`,
  `L${LEFT} ${BOTTOM}`,
  `Q${LEFT - BULGE * 2} ${(TOP + BOTTOM) / 2} ${LEFT} ${TOP}`,
  "Z",
].join(" ");

/**
 * A crude barrel filled to the latest days of cover, on a scale whose top is the highest value of
 * the chart window, with the window average drawn across it. Illustrates the chart beside it; the
 * fill rises when the page opens (CSS, off under reduced motion).
 */
export function CrudeBarrel({ days, avgDays, maxDays, date, windowLabel }: CrudeBarrelProps) {
  const level = yOf(days, maxDays);
  const gap = avgDays === null ? null : days - avgDays;
  return (
    <figure className="flex flex-col items-center gap-3">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="h-52 w-auto"
        role="img"
        aria-label={`US crude stocks cover ${formatNumber(days, 1)} days of refinery runs in the week to ${formatDate(date)}`}
      >
        <defs>
          <clipPath id="barrel-body">
            <path d={BODY} />
          </clipPath>
          <linearGradient id="barrel-oil" x1="0" x2="1">
            <stop offset="0" stopColor="var(--c-crude)" stopOpacity="0.7" />
            <stop offset="0.5" stopColor="var(--c-crude)" stopOpacity="1" />
            <stop offset="1" stopColor="var(--c-crude)" stopOpacity="0.7" />
          </linearGradient>
        </defs>
        <path d={BODY} fill="var(--muted)" />
        <g clipPath="url(#barrel-body)">
          <rect
            x={0}
            y={level}
            width={W}
            height={BOTTOM - level}
            fill="url(#barrel-oil)"
            className="tank-fill"
          />
          {HOOPS.map((f) => {
            const y = TOP + f * (BOTTOM - TOP);
            return (
              <line
                key={f}
                x1={0}
                x2={W}
                y1={y}
                y2={y}
                stroke="var(--border-strong)"
                strokeWidth={2.5}
                strokeOpacity={0.55}
              />
            );
          })}
        </g>
        {avgDays !== null && (
          <line
            x1={LEFT - 10}
            x2={RIGHT + 10}
            y1={yOf(avgDays, maxDays)}
            y2={yOf(avgDays, maxDays)}
            stroke="var(--chart-avg)"
            strokeDasharray="4 3"
            strokeWidth={1.5}
          >
            <title>{`${windowLabel} average: ${formatNumber(avgDays, 1)} days`}</title>
          </line>
        )}
        <path d={BODY} fill="none" stroke="var(--border-strong)" strokeWidth={1.5} />
        <text
          x={W / 2}
          y={Math.min(level + 22, BOTTOM - 8)}
          textAnchor="middle"
          className="fill-foreground font-mono text-[17px] font-semibold"
          stroke="var(--surface)"
          strokeWidth={3}
          paintOrder="stroke"
        >
          {formatNumber(days, 1)} d
        </text>
      </svg>
      <figcaption className="space-y-1 text-center text-xs text-text-secondary">
        <p className="text-sm font-medium text-foreground">Week to {formatDate(date)}</p>
        {gap !== null && (
          <p>
            {formatChange(gap, 1)} days vs the {windowLabel} average (dashed line)
          </p>
        )}
        <p>Full barrel: the {windowLabel} high</p>
      </figcaption>
    </figure>
  );
}
