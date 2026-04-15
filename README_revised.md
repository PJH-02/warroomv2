# assetx2-geomap Frontend Clone

This directory contains a frontend clone inspired by the UI of [assetx2-geomap.vercel.app](https://assetx2-geomap.vercel.app/). It is intended to recreate the layout and interaction patterns of the original site while remaining flexible enough to support an in-house macro analysis system.

## Structure Overview

- **`index.html`** — The core HTML file of the clone app. The header has been removed, leaving only the key UI elements: the sidebar, map area, and detail panel.
- **Sidebar** — A fixed panel on the left that provides tabs (Map / Issue / Country Info), layer filters, geopolitical bloc filters, and a country list. Each button can indicate its selected state using the `active` class.
- **Main Area** — The central portion where the map is displayed. A background image is currently used as a placeholder. In a production environment, this should be replaced with a WebGL-based 3D globe or a 2D map library such as Mapbox or MapLibre.
- **Relationship Type Legend** — Displayed as a semi-transparent box in the bottom-left corner. It provides five visual categories: Alliance / Cooperation, Hostility / War, Tension / Conflict, Economy / Trade, and Competition.
- **Map Controls** — Zoom in, zoom out, and reset buttons are positioned in the bottom-right corner of the map.
- **Detail Panel** — A right-sliding drawer that opens when a country is selected. It displays the selected country's summary, region, and tags. It is designed to dynamically fetch and render analytical data—such as macroeconomic indicators, trade relations, and market impact—through the `openDetail()` function.

## Usage Instructions

1. Open `index.html` in a web browser to verify the layout. Since it runs entirely on static HTML, CSS, and JavaScript, no separate build process is required.
2. Clicking an item in the country list on the left sidebar opens the detail panel. The `openDetail()` function currently contains example logic that accepts a name, region, and tags to populate the title and content.
3. For production use, modify the JavaScript to integrate your actual data sources. For example, you can fetch real-time geopolitical summaries, macroeconomic indicators, live news, and market-impact analyses, then render them into the `detail-content` area.

## Customization Examples

- **Layer Filters** — Keep the original items (All / Geopolitics / Resources / Industry / Risk), or adapt them to your own analysis categories, such as Macro, Finance, Policy, and Risk.
- **Geopolitical Bloc Filters** — The default items (All / Pro-US / Swing / CRINK) can be updated to blocs that better fit your framework, such as All / US / China / EU / Emerging Markets.
- **Country List** — Only the UI frame is provided. You can populate this list by fetching live data from a database or API while preserving the `openDetail()` click trigger.
- **Detail Panel** — The base template includes regional characteristics and a description area. This section can be componentized to display macroeconomic indicators (GDP growth, inflation, interest rates), major trade partners, geopolitical event timelines, and asset-price impact metrics. Modify the HTML and CSS as needed.

## Expansion Ideas

- **3D Globe & Relationship Visualization** — Implementing a WebGL-based 3D globe in the main area can visually represent multi-dimensional relationships between countries. The `deck.gl` library supports globe projection through `GlobeView`, and bilateral relationships (for example, Country A → Country B) can be rendered with `GreatCircleLayer` as connecting arcs. Curve color and thickness can encode relationship type, intensity, or directionality.
- **News Frequency-Based Sizing** — Countries with a high concentration of recent issues can be emphasized with larger map markers. With `deck.gl`'s `ScatterplotLayer`, you can calculate position (`getPosition`) and radius (`getRadius`) dynamically. Radius can be derived from a weighting function such as the square root of the number of recent news articles or Telegram messages. Adjusting `radiusScale` and increasing the weight of breaking developments creates stronger visual emphasis.
- **Data Collection Pipeline** — For real-time analysis, set up pipelines to periodically ingest news RSS feeds and Telegram chat data. Python's `feedparser` module can download and parse RSS, Atom, and JSON feeds with a single `parse` call. For Telegram, asynchronous libraries such as `Telethon` can stream channel messages, while API-based services such as Apify's Telegram Channel Scraper can automate extraction of messages, media, reactions, and member counts for sentiment and trend analysis.
- **Status Indicators & Update Cycles** — Use the space at the top of the sidebar or map to display data-pipeline status and last-updated timestamps. A loading spinner with a message such as “Fetching latest news...” followed by a completion timestamp and total record count can improve perceived reliability and recency.
- **Tab Interaction** — JavaScript-based state management can activate the currently static tabs. Different `deck.gl` layer configurations can be loaded for Map, Issue, and Country Info views, allowing geopolitical visualization, news feeds, and statistical dashboards to coexist within a single application.
- **Theming & Accessibility** — Keep the default dark theme, but define colors via CSS variables so users can switch themes if needed. Accessibility can be improved through keyboard navigation and screen-reader-friendly ARIA attributes.

## Caution

This code was reconstructed by referencing the layout and structural logic of the original site. The content and design have been reinterpreted to avoid directly reusing protected assets or expressive elements from the original site. Direct brand assets, specific color palettes, and proprietary icons from the original site were not used. When deploying to a live service, you should define and apply your own distinct color scheme, typography, text copy, and data sets.
