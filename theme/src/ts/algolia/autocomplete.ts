import { liteClient as algoliasearch, SearchClient } from "algoliasearch/lite";
import { autocomplete, getAlgoliaResults, getAlgoliaFacets } from "@algolia/autocomplete-js";
import aa from "search-insights";
import { createConsentGatedInsightsClient } from "./insights";
import { getTags, getTagsPlugin, setTags, Tag, symbolForTag, labelForTag, mapTagsToFilters, groupBy, formatCount, debounce, listenForEvents } from "./utils";

interface SearchResultHit {
    objectID: string;
    section: string;
    href: string;
    ancestors?: string[];
    h1?: string;
    title: string;
    date?: string;
}

// CSS selector of the element to convert into an autocomplete control.
const autocompleteContainer = "#search";

// Algolia index settings. It's expected these are set as data-* attributes on the
// `autocompleteContainer` element.
let appID: string;
let searchKey: string;
let indexName: string;

// URL of the icon sprite (a fingerprinted asset), used to render tab icons from the
// same Phosphor set as the main site nav. Set via data-sprite-url on the container.
let spriteUrl: string;

// Returns the inline SVG markup for a tab icon, referencing the shared sprite so the
// icon inherits the tab's text color (and thus dark mode) via `currentColor`.
function tabIcon(label: string): string {
    return `<svg class="ph-icon ph-icon--regular" fill="currentColor" aria-hidden="true" focusable="false"><use href="${spriteUrl}#${symbolForTag(label)}"></use></svg>`;
}

// The autocomplete search client.
let searchClient: SearchClient;

// The set of tags (or "facets"), that the autocomplete control should use for filtering. At least
// one facet is required and must be set as a comma-delimited list on the `autocompleteContainer`
// (e.g., data-facets="Docs,Registry").
let baseTags: Tag[];

// Finds the nearest scrollable ancestor of `el` (the element whose content actually scrolls),
// walking up the DOM tree rather than assuming a fixed class name, since the Autocomplete
// theme-classic package puts `overflow-y: auto` on `.aa-PanelLayout`, not `.aa-Panel` itself.
function findScrollContainer(el: HTMLElement): HTMLElement | null {
    let node: HTMLElement | null = el.parentElement;

    while (node) {
        const style = getComputedStyle(node);
        const overflowY = style.overflowY;
        const canScrollY = (overflowY === "auto" || overflowY === "scroll") && node.scrollHeight > node.clientHeight;

        if (canScrollY) {
            return node;
        }

        node = node.parentElement;
    }

    return null;
}

// Scrolls `item` into view within `container`, accounting for any absolutely positioned overlay
// elements (e.g., the pinned tab header and the "esc to close" footer) that visually cover part
// of the container's edges but aren't accounted for by the browser's native `scrollIntoView`,
// which only reasons about the container's geometric clipping rect.
function scrollItemClearOfOverlays(item: HTMLElement, container: HTMLElement, overlaySelectors: string[]) {
    const containerRect = container.getBoundingClientRect();

    // Start with the container's own (unobstructed) top and bottom, then narrow the visible band
    // for each overlay that actually overlaps the container vertically. Overlays are looked up
    // within the container's own panel (falling back to the whole document if no panel ancestor
    // exists), so overlays belonging to another autocomplete instance are never considered; the
    // vertical-overlap check below is what skips a header or footer from a different, currently
    // inactive source within this panel.
    let visibleTop = containerRect.top;
    let visibleBottom = containerRect.bottom;

    const overlayScope = container.closest<HTMLElement>(".aa-Panel") ?? document;

    for (const selector of overlaySelectors) {
        overlayScope.querySelectorAll<HTMLElement>(selector).forEach(overlay => {
            const overlayRect = overlay.getBoundingClientRect();

            // Skip overlays that don't overlap this container vertically.
            if (overlayRect.bottom <= containerRect.top || overlayRect.top >= containerRect.bottom) {
                return;
            }

            // An overlay pinned near the top of the container pushes the visible band down;
            // one pinned near the bottom pulls it up.
            const distanceFromTop = overlayRect.top - containerRect.top;
            const distanceFromBottom = containerRect.bottom - overlayRect.bottom;

            if (distanceFromTop <= distanceFromBottom) {
                visibleTop = Math.max(visibleTop, overlayRect.bottom);
            } else {
                visibleBottom = Math.min(visibleBottom, overlayRect.top);
            }
        });
    }

    const itemRect = item.getBoundingClientRect();
    let delta = 0;

    if (itemRect.top < visibleTop) {
        delta = itemRect.top - visibleTop;
    } else if (itemRect.bottom > visibleBottom) {
        delta = itemRect.bottom - visibleBottom;
    }

    if (delta !== 0) {
        // Scroll to an absolute position rather than a relative one. `onStateChange` fires on
        // every arrow keypress, so holding the key down can issue a new scroll request while the
        // previous smooth-scroll animation is still in flight; a relative `scrollBy` would measure
        // its delta from whatever intermediate position the animation happened to be at, which can
        // under-scroll and let the active item drift back under an overlay. An absolute `scrollTo`
        // is immune to that, the same way the native `scrollIntoView` it replaces always was.
        container.scrollTo({ top: container.scrollTop + delta, behavior: "smooth" });
    }
}

// Scrolls the active search result item into view, keeping it clear of the pinned source header
// and footer that overlay the scrollable result list. Falls back to the browser's native
// `scrollIntoView` if a scroll container can't be found, so behavior never regresses if the
// Autocomplete control's DOM structure changes.
function scrollActiveItemIntoView(item: HTMLElement) {
    const container = findScrollContainer(item);

    if (!container) {
        item.scrollIntoView({ behavior: "smooth", block: "nearest" });
        return;
    }

    scrollItemClearOfOverlays(item, container, [".aa-SourceHeader", ".aa-SourceFooter"]);
}

// Initialize the autocomplete control.
function initAutocomplete(el: HTMLElement) {

    // Read the index settings from the container element.
    appID = el.getAttribute("data-app-id");
    searchKey = el.getAttribute("data-search-key");
    indexName = el.getAttribute("data-index");
    spriteUrl = el.getAttribute("data-sprite-url") || "";
    baseTags = el.getAttribute("data-facets").split(",").map(f => ({ label: f, facet: "section" }));

    if (!appID || !searchKey ||!indexName ||!baseTags) {
        console.error(`Autocomplete element found, but one or more require attributes were missing.`)
        return;
    }

    // Initialize the search client.
    searchClient = algoliasearch(appID, searchKey);

    // Returns an autocomplete "source" consisting of a list of facets (e.g, "Docs", "Registry") and
    // the number of results within that facet that match the query provided.
    // https://www.algolia.com/doc/ui-libraries/autocomplete/core-concepts/sources/
    function getFacetsSource(query, state, setContext) {
        return {
            sourceId: "sections",

            // https://www.algolia.com/doc/ui-libraries/autocomplete/core-concepts/sources/#param-getitems
            getItems: () => {

                // https://www.algolia.com/doc/ui-libraries/autocomplete/api-reference/autocomplete-js/getAlgoliaFacets/
                return getAlgoliaFacets({
                    searchClient,
                    queries: [
                        {
                            indexName,
                            facet: "section",
                            params: {
                                query,
                                filters: mapTagsToFilters(
                                    groupBy(baseTags, (tag: any) => tag.facet as string),
                                ),
                            },
                        },
                    ],

                    // Note that for this source, we deliberately drop the results on the floor (by
                    // returning an empty array) because we only care about the number of results
                    // per facet; we don't need the facets themselves because we already have them.
                    transformResponse({ facetHits }) {

                        // Save the item counts on the autocomplete context (its internal state).
                        setContext({
                            facetHits,
                        });

                        // Return an empty list.
                        return [];
                    }
                })
            },
            templates: {
                item: () => null,
            },
        };
    }

    // Returns an autocomplete source consisting of the list of actual search results.
    // https://www.algolia.com/doc/ui-libraries/autocomplete/api-reference/autocomplete-js/getAlgoliaResults/
    function getResultsSource(query, state, refresh) {
        return {
            sourceId: "results",
            getItems: ({ state }) => {
                return getAlgoliaResults({
                    searchClient,
                    queries: [
                        {
                            indexName,
                            query,
                            params: {
                                filters: mapTagsToFilters(
                                    groupBy(
                                        getTags(state), (tag: any) => tag.facet as string,
                                    ),
                                ),
                                // The existence of these params suggests that paging actually
                                // *does* work in autocomplete (since this is the autocomplete API).
                                // TODO: Make use of these, either with pagination or infinite scroll.
                                hitsPerPage: 50,
                                page: 0,
                            },
                        },
                    ],
                    // transformResponse is called for each set of results, allowing us to operate
                    // on the result set before it is returned.
                    transformResponse(results) {
                        // If on the blog page, return the results as is.
                        if (window.location.pathname.startsWith("/blog")) {
                            return results.hits;
                        }
                        // Enables us to deprioritize blog results. We down rank them since we do not
                        // want them competing with docs results in this portion of the site, but should
                        // be shown in results as it is helpful when there are no results returned from
                        // the other sections of the site.
                        return results.hits.map(set => {
                            // Sort results set and push blog results to the bottom.
                            return set.sort((a: SearchResultHit, b: SearchResultHit) => {
                                if (a.section === "Blog" && b.section !== "Blog") {
                                    return 1;
                                }
                                if (a.section !== "Blog" && b.section === "Blog") {
                                    return -1;
                                }
                                return 0;
                            });
                        });
                    },
                })
            },

            // Tells the autocomplete control which URL to use for navigation (specifically keyboard navigation).
            // https://www.algolia.com/doc/ui-libraries/autocomplete/core-concepts/sources/#param-getitemurl
            getItemUrl: ({ item }) => {
                // Resolve against the origin so relative hrefs work; an already-absolute
                // href (e.g. an off-site Dev Center link) is returned unchanged.
                const url = new URL(item.href, document.location.origin);
                return url.toString();
            },

            // Templates are the snippets of HTML to use for rendering the autocomplete panel's header,
            // item list, footer, and no-results view.
            // https://www.algolia.com/doc/ui-libraries/autocomplete/core-concepts/templates/
            templates: {
                header: ({ html, state }) => {
                    const facetHits = state.context.facetHits[0] as any[];
                    const allCount = facetHits.reduce((acc, f) => acc + f.count, 0);

                    // If only one facet was specified, return a single, non-interactive tab for "all results".
                    if (baseTags.length === 1) {
                        return html`
                            <ul class="header">
                                <li class="${ getTags(state).length === baseTags.length ? "active" : "" }">
                                    <button>
                                        <span class="tab-icon" dangerouslySetInnerHTML=${{ __html: tabIcon("all") }}></span>
                                        <span class="label">All</span>
                                        <span class="count count-${allCount}">
                                            ${ formatCount(allCount) }
                                        </span>
                                    </button>
                                </li>
                            </ul>
                        `;
                    }

                    // Otherwise, return a list of tabs -- one "all results" tab and then one tab per facet.
                    return html`
                        <ul class="header">
                            <li class="${ getTags(state).length === baseTags.length ? "active" : "" }">
                                <button
                                    onclick="${ event => {
                                        // When the "All results" tab is activated, reset the state
                                        // to use all facets, then reload results.
                                        event.stopPropagation();
                                        setTags(state, baseTags);
                                        refresh();
                                    }}">
                                    <span class="tab-icon" dangerouslySetInnerHTML=${{ __html: tabIcon("all") }}></span>
                                    <span class="label">All</span>
                                    <span class="count count-${allCount}">
                                        ${ formatCount(allCount) }
                                    </span>
                                </button>
                            </li>

                            ${ baseTags.map(tag => {

                                // Make a tab for each facet, including item counts. Disable tabs with zero results.
                                const facetHit = facetHits.find(f => f.label === tag.label);
                                const isActive = getTags(state).length === 1 && getTags(state)[0].label === tag.label;
                                const isDisabled = !facetHit || facetHit.count === 0;
                                const facetCount = facetHit ? facetHit.count : 0;

                                return html`
                                    <li class="${ isActive ? "active" : "" } ${ isDisabled ? "disabled" : ""}">
                                        <button disabled="${ isDisabled }"
                                            onclick="${ event => {
                                                // When a regular tab is activated, reset the state
                                                // to that facet and reload.
                                                event.stopPropagation();
                                                setTags(state, [ { label: tag.label, facet: "section" } ]);
                                                refresh();
                                            }}">
                                            <span class="tab-icon" dangerouslySetInnerHTML=${{ __html: tabIcon(tag.label) }}></span>
                                            <span class="label">${ labelForTag(tag.label) }</span>
                                            <span class="count count-${ facetCount }">${ formatCount(facetCount) }</span>
                                        </button>
                                    </li>`
                            })}
                        </ul>
                    `;
                },
                item: ({ state, item, components, html }) => {
                    return html`
                        <div class="result">
                            <a class="container" href="${ item.href }">
                                <div class="ancestors">${ ((item.ancestors || []) as string[]).join(" / ") }</div>
                                <div class="item">
                                    <div class="title">
                                        <span>
                                            <!-- When there's an h1 param present, use that; otherwise, use the title. -->
                                            ${ item.h1
                                                ? components.Highlight({ hit: item, attribute: "h1" })
                                                : components.Highlight({ hit: item, attribute: "title" })
                                            }
                                        </span>
                                        <span class="label ${ labelForTag(item.section).toLowerCase() } ${ getTags(state).length === 1 ? "hidden" : "" }">
                                            ${ labelForTag(item.section) }
                                        </span>
                                    </div>
                                    ${ item.date
                                        ? html`<div class="date">${ item.date }</div>`
                                        : "" }
                                    <div class="description">
                                        ${ item.description !== "" && components.Highlight({ hit: item, attribute: "description" }) }
                                    </div>
                                </div>
                            </a>
                        </div>
                    `;
                },
                footer: ({ html }) => {
                    return html`
                        <div>
                            <span><kbd>↑</kbd><kbd>↓</kbd> to navigate</span>
                            <span><kbd>↵</kbd> to open</span>
                            <span><kbd>esc</kbd> to close</span>
                        </div>
                    `;
                },
                noResults: ({ html, state }) => {
                    if (!state.query) {
                        return;
                    }

                    return html`
                        <p>We couldn't find any results for <mark>${ state.query }</mark>.</p>
                        <p>Try a more general term or use fewer keywords.</p>
                    `;
                },
            },
        };
    }

    // Start listening for keyboard events.
    const keyEventsState = listenForEvents();

    el.querySelector("[data-search-placeholder]")?.remove();

    // Activate the autocomplete control. See the Algolia docs for configuration details.
    // https://www.algolia.com/doc/ui-libraries/autocomplete/api-reference/autocomplete-js/autocomplete
    autocomplete({
        container: el,
        placeholder: "Search",

        // Whether to open the panel when the input gets focus (i.e., before a query is submitted).
        openOnFocus: false,

        // Whether to render the control as a modal dialog or drop-down. Empty string means modal.
        detachedMediaQuery: "",

        // The (zero-based) item that should be selected by default.
        defaultActiveItemId: 0,

        // Handler for any change that occurs on the state of the autocomplete control.
        onStateChange: ({ state, prevState, setCollections }) => {

            // When a query is "cleared out" by the user, reset the list of facets to "all" and drop
            // any existing results to start fresh.
            if (prevState.query !== "" && state.query === "") {
                setCollections([]);
                setTags(state, baseTags);
            }

            // When there's an active item, and an arrow key was just pressed, scroll the active
            // item into view.
            if (state.activeItemId >= 0) {
                const items = document.querySelectorAll(`.aa-Item`);

                if (items) {
                    const item = items.item(state.activeItemId);

                    if (item && keyEventsState.upDownPressed) {
                        scrollActiveItemIntoView(item as HTMLElement);
                    }
                }

                // Reset the arrow-key flag.
                keyEventsState.upDownPressed = false;
            }
        },

        // Returns the list of autocomplete sources to use for each query. Our control uses two
        // sources: one for obtaining query result counts by facet, another for obtaining actual
        // query results.
        getSources: ({ query, state, refresh, setContext }) => {
            const sources = [];

            sources.push(getFacetsSource(query, state, setContext))
            sources.push(getResultsSource(query, state, refresh));

            // Debounce requests to keep from sending too many queries to Algolia.
            return debounce(sources);
        },

        // Enable Algolia insights, gated on Performance consent (see ./insights.ts).
        // https://www.algolia.com/doc/guides/building-search-ui/events/js/
        insights: { insightsClient: createConsentGatedInsightsClient(aa) as typeof aa },

        // https://www.algolia.com/doc/ui-libraries/autocomplete/core-concepts/plugins/
        plugins: [
            getTagsPlugin(baseTags),
        ],
    });

    const modKey = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘" : "Ctrl";
    const trigger = el.querySelector(".aa-DetachedSearchButton");
    trigger?.setAttribute("aria-label", "Search");
    trigger?.insertAdjacentHTML(
        "beforeend",
        `<span class="aa-ShortcutHint" aria-hidden="true"><kbd>${modKey}</kbd><kbd>K</kbd></span>`,
    );
}

// Wait until the DOM is ready before looking for any autocomplete controls on the page.
window.addEventListener("DOMContentLoaded", () => {
    const el = document.querySelector(autocompleteContainer) as HTMLElement;
    if (el) {
        initAutocomplete(el);
    }
});
