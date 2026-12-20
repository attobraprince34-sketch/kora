# ADR 0011 — One design, colours derived from the accent, no chart library

* Status: accepted (2026-12-20)
* Date: 2026-12-20

## Context

After 0.1.0 the interface was redesigned before the first PyPI release. Several
directions were tried: an animated "aurora" theme, a live dashboard refreshing
itself, and interchangeable layouts chosen per project. The maintainer kept a
single, calm design instead. It has an icon rail, KPI cards and figures in rounded
cards, and a login card with a mascot. The design asks for few words and no
decoration.

ADR 0010 computed the button foreground and link colours from the accent in
`kora/ui.py`. The new design needs more shades of the accent: soft fills, the
active navigation item and five chart series. Each must stay readable in both
themes.

## Decision

* **One design, no variants.** Kora ships one layout and one font: Outfit, a
  variable woff2 under the SIL OFL, latin subset. Inter is dropped. The page has
  no gradient: bands, cards, marks and avatars are flat colours.
* **A calm default.** The default accent is a night blue (`#2f5bea`, brighter
  `#5b7cfa` in the dark theme): like Django's own blue, it suits most projects'
  brands. An accent close to black or white only has room for shades towards the
  surface, so its chart series spread over that range instead.
* **Every colour derives from `KORA["accent"]`.** `kora/design.py` computes the
  tokens of each theme from the accent:
  * a fill visible at 3:1 on the page;
  * a second accent tone and a soft tint;
  * button text and link text reaching 4.5:1 on every background;
  * the sidebar colours;
  * five chart series: the accent, green, a light shade of the accent, red and a
    deep shade. Green and red are never neighbours and differ in lightness, so
    colour-blind readers still tell them apart (`test_design.py` checks every
    pair under simulated protanopia, deuteranopia and tritanopia). An accent of
    the same hue as the green or the red takes an accent shade in that slot.

  The pure colour arithmetic (mixing, luminance, contrast ratio) lives in
  `kora/colors.py`, layer 0. The tokens travel as one `<meta name="kora-design">`
  JSON payload and are applied through `adoptedStyleSheets` (CSSOM, CSP-safe,
  ADR 0005). `tokens.css` keeps the tokens of the default accent as the
  fallback. `tests/unit/test_design.py` checks AA contrast for 216 accents in
  both themes.
* **No chart library.** uPlot is removed. The figures are drawn by `charts.js`:
  * the period's activity as stacked columns, made of HTML elements sized
    through the CSSOM;
  * distributions as a solid SVG ring;
  * KPI trends as a filled SVG area.

  Every mark announces its value; the activity chart has a data table one Tab
  away. KPI variations are green when the count rises and red when it falls; the
  signed number says the same thing.
* **Model icons.** A Lucide SVG sprite (`icons.svg`, ISC licence) provides the
  sidebar icons. `kora/icons.py` guesses an icon from the model's name, and
  `ModelAdmin.kora_icon` overrides the guess.
* **No live refresh.** Widgets load once per page and per period change. The
  `design_seed`, `design` and `dashboard_refresh` settings tried during the
  redesign never shipped.
* **Budget per page.** The test suite checks the whole dashboard page (CSS, JS,
  icon sprite and font) against 200 KB. The previous budget counted JS and CSS
  only. The dashboard script is a separate, deferred file loaded only on the
  index.

## Consequences

* The accent changes the whole interface, not only buttons and links. Any accent
  stays readable, and the tests prove it.
* Removing uPlot saves about 50 KB. The figures follow the theme without
  redrawing, but each new chart type has to be written by hand.
* Projects that relied on the default indigo accent (`#4f46e5`) now get night blue.
  They can set `KORA["accent"]` to keep indigo.
* This ADR supersedes the part of ADR 0010 that put the colour computations in
  `kora/ui.py`; the WCAG targets of ADR 0010 are unchanged.
