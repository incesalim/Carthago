# UI design system

Modular, token-driven primitives used app-wide. Import everything from the
barrel:

```tsx
import { PageHeader, Stat, Card, Badge, ChartCard, Table } from "@/app/components/ui";
```

## Design tokens

Defined as CSS variables in `app/globals.css` and exposed as Tailwind utilities
via `@theme inline`. Light values live under `:root`, dark under `.dark`
(toggled by `next-themes`). **Never hard-code colours** — use the semantic
utility so light/dark stay correct:

| Token | Utilities | Use |
|---|---|---|
| `background` / `foreground` | `bg-background` `text-foreground` | page surface + body text |
| `card` / `card-foreground` | `bg-card` | raised surfaces (cards, charts) |
| `muted` / `muted-foreground` | `bg-muted` `text-muted-foreground` | secondary text, subtle fills |
| `border` / `input` | `border-border` | hairlines, inputs (default border colour app-wide) |
| `accent` | `bg-accent` | hover states |
| `primary` | `bg-primary` `text-primary` | brand accent — terracotta (`#C2603A`); eyebrows, links |
| `data` | `text-data` | data accent — editorial navy (`#1C3A60`); charts, sparklines |
| `faint` | `text-faint` | captions / chart axis labels (between muted-foreground and border) |

**Typography (editorial):** headings + chart titles use `font-serif` (Source Serif 4); **all numbers** use `font-mono` (IBM Plex Mono); body uses `font-sans` (IBM Plex Sans). **Mono ALL-CAPS is reserved for exactly three roles** — page eyebrows, "The Read" kicker, and `Section` index numbers (plus the brand tagline in the logo lockup). Everything else (KPI labels, nav group labels, captions) is sentence-case sans.

**Surfaces (redesign 2026-07):** cards are pure white (`--card #FFFFFF` light / `#26231C` dark) on the cream/charcoal page with a firmer hairline (`--border #D8D1C2` / `#3E382E`) — figure-ground comes from the surface step + border, **never shadows** (flat rule). `--negative` is a cooler crimson (`#B03246` / `#E7788A`), deliberately separated from brand terracotta. `chart-theme.ts` `tooltipBg/tooltipBorder` mirror `--card/--border` — change them in the same commit (lockstep rule).
| `positive` `negative` `warning` `info` | `text-positive`, `bg-warning/15`, … | data semantics (tint with `/10`–`/15`) |
| `chart-1…6` | `bg-chart-1` | categorical chart series (mirrors `useChartTheme`) |
| `--radius` | `rounded-md/lg/xl` | corner radii |

## Primitives

- **`PageHeader`** — page title block (`eyebrow`, `title`, `description`, action `children`).
- **`Section`** — labelled content block with optional heading row.
- **`Stat`** — KPI tile: `label`, `value`, `hint`, `tone`, optional sparkline child.
- **`Card`** (+ `CardHeader/Title/Description/Content/Footer`) — generic surface.
- **`ChartCard`** — card chrome shared by every chart (`title`, `description`, `action`). Auto-renders `ChartExport` (Copy-image / PNG-download / CSV-download / Expand buttons) in the header; tags the surface with `data-chart-card` (capture + expand target) and the title with `data-chart-title` (filename).
- **`ChartExport`** — hover-revealed Copy-to-clipboard / PNG-download / **CSV-download** / **Expand** controls. Copy/PNG rasterise the nearest `[data-chart-card]` with `modern-screenshot` (lazy-imported on click); the export background is resolved from the card's `oklch` token via a canvas round-trip so PNGs are theme-correct. Expand re-parents the *live* card node into a centred portal modal (backdrop / ✕ / Esc to close) so Recharts re-measures and the chart stays interactive at the larger size; the card is restored to its exact slot on close. Add `data-chart-no-export` to any node inside the card you want excluded from the image.
- **`ChartData`** — stamps a chart's underlying data into the card DOM as a hidden, screenshot-excluded `[data-chart-csv]` payload; `ChartExport` reads it (via `closest()`) to show the **CSV** pill and download the data. Charts build the payload from their Recharts wide-row array with `wideToTable` (`app/lib/chart-csv.ts`), or pass a `{ columns, rows }` table directly (e.g. `BarByBank`). No payload → no CSV pill (detected in a post-mount effect, so no hydration mismatch).
- **`Segmented`** — the single segmented-control idiom: bordered pill container, active segment always `bg-primary/10 text-primary font-semibold`. Use for new toggles; bespoke toggles that can't adopt the markup must still use these active classes (RangePills, HeatmapView tabs, PlSankey period pills, NimComponents toggles all conform).
- **`InfoTip`** — circled "i" beside a label that holds its definition (formula, direction). Hover or focus shows it; a click or tap pins it until a tap elsewhere or Esc, so it works on touch. Use it instead of printing a formula under every row label (Compare board).
- **`Badge`** — pill with `default/secondary/outline/positive/negative/warning/info`.
- **`Button`** (+ `buttonVariants`) — `default/secondary/outline/ghost/destructive/link` × `sm/default/lg/icon`.
- **`Table`** (+ `TableHeader/Body/Row/Head/Cell`) — token-styled, horizontally scrollable.
- **`Skeleton`**, **`Separator`** — loading + dividers.
- **`ThemeToggle`**, **`ThemeProvider`**, **`Toaster`** — theming + toasts.

## Charts

Recharts can't read CSS variables from SVG attributes, so chart colours come
from `useChartTheme()` (`app/lib/chart-theme.ts`), which returns the
theme-correct `palette`, grid/axis/cursor colours, and a `tooltipStyles()`
helper. All chart wrappers use `ChartCard`, so every chart gets the
Copy-image / PNG-download controls for free (see `ChartExport` above). A chart
also gets a **CSV** download by rendering `<ChartData table={…} />` once inside
the card (see `ChartData` above) — the five shared wrappers (`TrendChart`,
`TimeSeriesChart`, `StackedArea`, `BarByBank`, `BopFlowChart`) already do.

## Helper

`cn(...)` (`app/lib/cn.ts`) merges class names and resolves Tailwind conflicts —
every primitive routes its `className` through it, so callers can override.
