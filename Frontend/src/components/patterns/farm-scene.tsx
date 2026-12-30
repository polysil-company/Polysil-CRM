"use client";

import { motion, useReducedMotion } from "motion/react";
import { useId } from "react";
import type * as React from "react";

const VIEW_WIDTH = 800;
const VIEW_HEIGHT = 1000;
/** Where the far field starts, under the near hill's edge. */
const FIELD_TOP = 368;
const BAND_COUNT = 26;

function round(value: number): number {
  return Math.round(value * 10) / 10;
}

interface Point {
  readonly x: number;
  readonly y: number;
}

/**
 * One furrow line across the field, from the far edge to the bottom. Far ends sit close together
 * and near ends wide apart, and every line bends the same way, so the field reads as rows
 * following a gentle slope rather than a grid drawn to a point.
 */
interface Furrow {
  readonly top: Point;
  readonly bend: Point;
  readonly bottom: Point;
}

const FURROWS: readonly Furrow[] = Array.from({ length: BAND_COUNT + 1 }, (_, index) => {
  const top = { x: 250 + index * 16, y: FIELD_TOP + round(Math.sin(index / 3) * 3) };
  const bottom = { x: -1100 + index * 118, y: VIEW_HEIGHT };
  return {
    top,
    bottom,
    bend: { x: round((top.x + bottom.x) / 2 + 110), y: 560 },
  };
});

/** A point along a furrow: 0 at the far edge, 1 at the bottom. */
function pointOn(furrow: Furrow, t: number): Point {
  const u = 1 - t;
  return {
    x: round(u * u * furrow.top.x + 2 * u * t * furrow.bend.x + t * t * furrow.bottom.x),
    y: round(u * u * furrow.top.y + 2 * u * t * furrow.bend.y + t * t * furrow.bottom.y),
  };
}

/** The strip of ground between two furrows. */
function bandPath(left: Furrow, right: Furrow): string {
  return [
    `M${left.top.x} ${left.top.y}`,
    `Q${left.bend.x} ${left.bend.y} ${left.bottom.x} ${left.bottom.y}`,
    `L${right.bottom.x} ${right.bottom.y}`,
    `Q${right.bend.x} ${right.bend.y} ${right.top.x} ${right.top.y}Z`,
  ].join(" ");
}

/** The middle of a strip, as a line: where a crop row and its drip lateral run. */
function middle(left: Furrow, right: Furrow): Furrow {
  const mid = (a: Point, b: Point): Point => ({ x: round((a.x + b.x) / 2), y: (a.y + b.y) / 2 });
  return {
    top: mid(left.top, right.top),
    bend: mid(left.bend, right.bend),
    bottom: mid(left.bottom, right.bottom),
  };
}

interface Band {
  readonly key: number;
  readonly d: string;
  /** Odd strips carry a crop row; even ones are the bare soil between rows. */
  readonly crop: boolean;
  readonly row: Furrow;
}

const BANDS: readonly Band[] = FURROWS.slice(0, -1).flatMap((left, index) => {
  const right = FURROWS[index + 1];
  if (right === undefined) return [];
  return [
    { key: index, d: bandPath(left, right), crop: index % 2 === 1, row: middle(left, right) },
  ];
});

/** Plants along each row, closer together towards the far edge, as in a photo. */
const PLANT_STEPS = Array.from({ length: 16 }, (_, step) => 0.06 + 0.94 * (step / 15) ** 1.5);

interface Plant {
  readonly key: string;
  readonly at: Point;
  readonly size: number;
}

const PLANTS: readonly Plant[] = BANDS.filter((band) => band.crop).flatMap((band) =>
  PLANT_STEPS.map((t, step) => ({
    key: `${band.key}-${step}`,
    at: pointOn(band.row, t),
    size: round(1.2 + 13 * t * t),
  })),
);

/** Small round trees on the hills: [x, y, radius]. */
const TREES: readonly (readonly [number, number, number])[] = [
  [18, 352, 9],
  [34, 348, 12],
  [52, 354, 8],
  [384, 344, 8],
  [398, 340, 11],
  [414, 345, 9],
  [470, 348, 7],
  [700, 352, 10],
  [718, 346, 13],
  [738, 353, 9],
  [780, 350, 11],
];

const SHED_TEETH = 5;
/** The works: a north-light shed, as a pipe plant has, sitting on the middle hill. */
const SHED = `M96 346 V318 ${"l36 -16 v16 ".repeat(SHED_TEETH)}V346 Z`;

/** The sprinkler's throws: out to each side, a long arc and a short one. */
const SPRAY_ARCS = [
  "M612 566 Q540 490 446 560",
  "M612 566 Q560 512 500 600",
  "M612 566 Q690 490 784 560",
  "M612 566 Q664 512 724 600",
] as const;

/**
 * SITE-001, APP-013 · Polysil's business in one picture, for the sign-in screens: a sunrise over
 * the works on the hill, and in front, rows of crops on tilled soil with a drip lateral along
 * each row, watered by a mini sprinkler. Natural colours from the `--scene-*` tokens, so it
 * follows light and dark mode. Only the sprinkler's water moves, and not at all with reduced
 * motion. Decorative: the panel's words say the same.
 */
export function FarmScene({ className }: { className?: string }): React.JSX.Element {
  const reduceMotion = useReducedMotion();
  const ids = useId();
  const sky = `${ids}-sky`;
  const glow = `${ids}-glow`;
  const depth = `${ids}-depth`;

  return (
    <svg
      viewBox={`0 0 ${VIEW_WIDTH} ${VIEW_HEIGHT}`}
      preserveAspectRatio="xMidYMin slice"
      aria-hidden="true"
      className={className}
    >
      <defs>
        <linearGradient id={sky} x1="0" y1="0" x2="0" y2="380" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="currentColor" className="text-scene-sky" />
          <stop offset="0.55" stopColor="currentColor" className="text-scene-sky" />
          <stop offset="1" stopColor="currentColor" className="text-scene-sky-glow" />
        </linearGradient>
        <radialGradient id={glow} cx="560" cy="300" r="280" gradientUnits="userSpaceOnUse">
          <stop
            offset="0"
            stopColor="currentColor"
            stopOpacity="0.85"
            className="text-scene-sky-glow"
          />
          <stop
            offset="1"
            stopColor="currentColor"
            stopOpacity="0"
            className="text-scene-sky-glow"
          />
        </radialGradient>
        {/* Far ground is hazier: a wash of sky over the field, fading out towards the front. */}
        <linearGradient
          id={depth}
          x1="0"
          y1={FIELD_TOP}
          x2="0"
          y2="620"
          gradientUnits="userSpaceOnUse"
        >
          <stop
            offset="0"
            stopColor="currentColor"
            stopOpacity="0.25"
            className="text-scene-sky-glow"
          />
          <stop
            offset="1"
            stopColor="currentColor"
            stopOpacity="0"
            className="text-scene-sky-glow"
          />
        </linearGradient>
      </defs>

      {/* Sky at sunrise, a few clouds and birds. */}
      <rect width={VIEW_WIDTH} height="400" fill={`url(#${sky})`} />
      <rect width={VIEW_WIDTH} height="400" fill={`url(#${glow})`} />
      <circle cx="560" cy="300" r="54" className="fill-scene-sun" />
      <g className="fill-scene-cloud">
        <g opacity="0.55">
          <ellipse cx="190" cy="150" rx="70" ry="13" />
          <ellipse cx="160" cy="140" rx="34" ry="15" />
          <ellipse cx="214" cy="137" rx="28" ry="12" />
        </g>
        <g opacity="0.4">
          <ellipse cx="660" cy="96" rx="54" ry="10" />
          <ellipse cx="640" cy="88" rx="26" ry="11" />
        </g>
      </g>
      <g
        className="fill-none stroke-scene-tree"
        strokeOpacity="0.55"
        strokeWidth="2"
        strokeLinecap="round"
      >
        <path d="M300 200 q6 -5 12 0 q6 -5 12 0" />
        <path d="M334 182 q5 -4 10 0 q5 -4 10 0" />
        <path d="M282 178 q4 -3 8 0 q4 -3 8 0" />
      </g>

      {/* Hills, paler with distance. */}
      <path
        d="M0 318 C110 286 210 300 320 310 S500 282 610 300 S740 304 800 290 V400 H0Z"
        className="fill-scene-hill-far"
      />
      <path
        d="M0 344 C90 326 190 330 300 338 S520 322 640 334 S760 340 800 330 V400 H0Z"
        className="fill-scene-hill-mid"
      />

      {/* The works on the hill: sheds with the sun on their roof lights, silos, the name. */}
      <g>
        <path d={SHED} className="fill-scene-works" />
        {Array.from({ length: SHED_TEETH }, (_, tooth) => 132 + tooth * 36).map((x) => (
          <line
            key={x}
            x1={x}
            x2={x}
            y1="303"
            y2="317"
            className="stroke-scene-sun"
            strokeWidth="2.5"
          />
        ))}
        <rect x="64" y="326" width="32" height="20" className="fill-scene-works" />
        {[70, 80].map((x) => (
          <rect key={x} x={x} y="332" width="6" height="5" className="fill-scene-sun" />
        ))}
        <text
          x="186"
          y="337"
          textAnchor="middle"
          className="fill-scene-tree text-2xs font-semibold"
          letterSpacing="3"
        >
          POLYSIL
        </text>
        {[284, 304].map((x) => (
          <g key={x} className="fill-scene-works">
            <rect x={x} y="296" width="16" height="50" />
            <ellipse cx={x + 8} cy="296" rx="8" ry="3" />
          </g>
        ))}
      </g>
      <g className="fill-scene-tree">
        {TREES.map(([cx, cy, r]) => (
          <circle key={`${cx}-${cy}`} cx={cx} cy={cy} r={r} />
        ))}
      </g>

      {/* The near hill, then the field on it: crop rows on tilled soil. */}
      <path
        d="M0 362 C140 350 300 356 420 360 S660 352 800 358 V1000 H0Z"
        className="fill-scene-hill-near"
      />
      {BANDS.map((band) => (
        <path
          key={band.key}
          d={band.d}
          className={band.crop ? "fill-scene-crop-deep" : "fill-scene-soil"}
        />
      ))}
      {/* Each row's drip lateral, under the plants. */}
      <g className="fill-none stroke-scene-tree" strokeOpacity="0.6" strokeWidth="1.5">
        {BANDS.filter((band) => band.crop).map(({ key, row }) => (
          <path
            key={key}
            d={`M${row.top.x} ${row.top.y} Q${row.bend.x} ${row.bend.y} ${row.bottom.x} ${row.bottom.y}`}
          />
        ))}
      </g>
      {PLANTS.map((plant) => (
        <g key={plant.key}>
          <circle
            cx={plant.at.x}
            cy={round(plant.at.y - plant.size * 0.3)}
            r={plant.size}
            className="fill-scene-crop-deep"
          />
          <circle
            cx={round(plant.at.x - plant.size * 0.25)}
            cy={round(plant.at.y - plant.size * 0.55)}
            r={round(plant.size * 0.7)}
            className="fill-scene-crop"
          />
        </g>
      ))}
      <rect y={FIELD_TOP - 12} width={VIEW_WIDTH} height="270" fill={`url(#${depth})`} />

      {/* A mini sprinkler on its riser, throwing water over the rows. */}
      <g>
        <line
          x1="612"
          y1="660"
          x2="612"
          y2="572"
          className="stroke-scene-tree"
          strokeWidth="5"
          strokeLinecap="round"
        />
        <rect x="603" y="560" width="18" height="11" rx="3" className="fill-scene-sun" />
        <g
          className="fill-none stroke-scene-water"
          strokeOpacity="0.9"
          strokeWidth="3.5"
          strokeLinecap="round"
          strokeDasharray="1 12"
        >
          {SPRAY_ARCS.map((d) =>
            reduceMotion === true ? (
              <path key={d} d={d} />
            ) : (
              <motion.path
                key={d}
                d={d}
                initial={{ strokeDashoffset: 0 }}
                animate={{ strokeDashoffset: -26 }}
                transition={{ duration: 1.1, ease: "linear", repeat: Infinity }}
              />
            ),
          )}
        </g>
      </g>
    </svg>
  );
}
