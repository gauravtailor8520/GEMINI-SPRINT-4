# FinPilot AI — Design System

## 1. Color Palette
FinPilot AI uses the following 6-color palette across the entire application:

| Name | Hex | Tailwind Token(s) | Role |
|---|---|---|---|
| **Coconut White** | `#e7ebf4` | `coconut` (`canvas`) | Main application background, neutral pill fill |
| **Simplicity** | `#ced1dc` | `simplicity` (`mist`, `divider`) | Sidebar surface, table headers, hairline borders, chart gridlines |
| **Fashion Mauve** | `#b4a6a8` | `mauve` (`periwinkle`) | Secondary highlights, warning badges, budget/CI chart series |
| **Sultry Smoke** | `#756b70` | `smoke` (`muted-icon`) | Subtitles, inactive icons, secondary metrics & AP aging series |
| **Wood Brown** | `#534444` | `wood` (`coral`) | Expense/outflow chart series, risk alerts, warm dark contrast |
| **Cold and Dark** | `#133f4b` | `cold-dark` (`brand`, `ink`) | Primary CTA buttons, sidebar logo, active links, headings, primary chart series |

Elevated cards use crisp `#FFFFFF` over the `#e7ebf4` Coconut White canvas. Dark mode remains optionally available via `ThemeContext`.

## 2. Typography & Numerals
- Primary font: `Inter`, sans-serif.
- All monetary figures, percentages, ratios, and token counts use `.tabular-nums` (`font-variant-numeric: tabular-nums`).

## 3. Core Reusable Primitives (`frontend/src/components/ui/Primitives.tsx`)
- `Card`, `PageHeader`, `Badge`, `StatCard` (currency, period, trend tone, drill-down link)
- `LoadingState`, `ErrorState`, `EmptyState`
