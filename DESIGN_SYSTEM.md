# ALTRAIL Signature design system

**ALTRAIL INDIA** is a professional Indian travel technology brand. The project title is **Intelligent Alternative Train Route Recommendation System** and the official tagline is **Intelligence Behind Every Journey.**

## Logo

The approved concept combines a modern train, connected railway route nodes, and an interconnected A/L monogram. Keep approved artwork in `assets/branding/`, preserve its proportions, and use the approved light or dark variant if supplied. Use the plain text name **ALTRAIL INDIA** while the directory is waiting for an approved asset.

## Colours

| Official colour | Hex | Role |
| --- | --- | --- |
| Midnight Blue | `#0A192F` | Sidebar navigation in both appearances and cards in dark mode |
| Indigo | `#4338CA` | Primary actions with white labels |
| Turquoise | `#2DD4BF` | Route nodes, route intelligence indicators, and dark-mode focus rings |
| Amber | `#F59E0B` | Transfer alerts with a clear label and outline icon |
| Cloud White | `#F8FAFC` | Light page background and dark-mode text |
| Deep Slate | `#0F172A` | Dark page background and default text in light mode |

Light cards use white with a `#CBD5E1` border. Dark cards use Midnight Blue with a `#334155` border. Use Deep Slate text on filled Turquoise or Amber indicators and pair each indicator with a text label. Body and control labels should meet a contrast ratio of at least 4.5:1. Keep a visible focus outline on keyboard-operated controls.

## Typography and spacing

| Use | Style |
| --- | --- |
| Page title | Plus Jakarta Sans, bold, 24 px on narrow screens and 30 px from 640 px |
| Section heading | Plus Jakarta Sans, bold, 20 px on narrow screens and 24 px from 640 px |
| Body, labels, and controls | Inter, typically 14–16 px, with comfortable line spacing |

Both font stacks fall back to Segoe UI, system UI, and sans-serif. The browser uses the preferred faces when available. Start at 4 px increments, with 8–12 px between related elements, 16 px card padding on narrow screens, and 24 px where space allows.

## Intelligent Dashboard layout

- Put primary navigation in a 272 px collapsible sidebar. Use the responsive NiceGUI drawer so that it opens alongside content from 1024 px and starts closed as an overlay below 1024 px. Keep the Menu control reachable from the page header in both layouts.
- Start with a single column. Use 16 px main gutters on narrow screens and increase them to 24 px from 640 px. Expand form fields and panels into columns only when each has enough room for its content. Wrap labels and keep reading and keyboard order consistent.
- Place journey planning first, followed by supporting panels as future features are implemented. Put theme controls where users can find them in either layout.

## Components and interactions

- **Cards** use 16 px corners, a subtle border, and a light shadow in light mode. Dark mode uses the surface and border to define the card.
- **Primary buttons** use Indigo with white text, 12 px corners, and a minimum height of 44 px. Give each action a short verb-led label.
- **Navigation and icons** use NiceGUI’s bundled Material Icons Outlined. Use visible labels with navigation controls and a visible label or accessible name for icon-only controls.
- **Interactions** use NiceGUI and Quasar’s built-in hover, focus, press, and drawer transitions. Keep motion subtle and retain keyboard access and visible focus.

## Python foundations

`frontend/theme.py` supplies named colour and font values. Call `apply_theme()` once per NiceGUI page to set the brand palette and obtain the page’s light/dark controller. `frontend/components.py` provides headings, cards, primary actions, and a responsive navigation drawer with a Menu control.
