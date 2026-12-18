# AGENTS.md — Pulumi website (Hugo): docs, blog, marketing, and example programs

---

## Build / Test / Lint Workflow

> **Note:** For comprehensive details on the build system, deployment infrastructure, and CI/CD workflows, see `BUILD-AND-DEPLOY.md`. This file is large, so read only specific sections as needed to conserve tokens.

> **Never push directly to `master`.** Always create a branch and open a PR. Direct pushes to `master` bypass review and CI checks. (Branch protection on `master` requires the build and Sentinel checks, but it exempts repo admins, so it won't stop an admin's direct push.)

> **Ship from `pulumi/docs`, never from `pulumi/docs-private`.** `pulumi/docs-private` is a one-way mirror of this repo: it merges `pulumi/docs` `master`, and nothing is ever merged into it. This file is mirrored there too, so check `git remote get-url origin` to see which one you're in. A draft PR in `pulumi/docs-private` is fine for tracking work privately, but it never ships. When the change is ready, force-push the branch to `pulumi/docs` (`git push --force https://github.com/pulumi/docs.git <branch>`), open a new PR there, then close the `pulumi/docs-private` PR with a link to the new one. Don't mark a `pulumi/docs-private` PR ready for review or ask for it to be merged. If you can't push to `pulumi/docs`, stop and tell the user.

Agents must use these exact commands:

- Install deps: `make ensure`
- Build site: `make build`
- Serve locally on port 1313 (accessible with curl):  
  - Normal: `make serve` 
  - With asset rebuilds: `make serve-all`
- Lint: `make lint` (must pass before commit/merge)
- Lint prose: `make lint-prose` (Vale; nags, never blocks. Also surfaces in pinned PR reviews.)
- Format: `make format`
- Run all tests: `make test`
- Run the review pipelines' own test suites: `make test-review-pipeline` (pytest + standalone harnesses + every `--self-test`; required if you touch `scripts/content-review/`, `scripts/blog-review/`, or `.claude/commands/docs-review/scripts/`)
- Run specific program test:  
  `ONLY_TEST="program-name" ./scripts/programs/test.sh`
- Fix trailing spaces:  
  `sed -i '' 's/[[:space:]]*$//' file1.md file2.md ...`

Do not substitute other tools or commands. The root, `theme/`, and `infrastructure/` are Yarn projects, each with its own `yarn.lock`: install and run packages there with `yarn`, never `npm install` or pnpm, and don't change `package.json` to use another package manager. A stray `package-lock.json` beside a `yarn.lock` is a mistake. npm is only for the few directories that deliberately carry their own `package-lock.json` (e.g. `scripts/snippet-sweep/`).

Dependency updates come from Renovate only, configured in `renovate.json5`. Don't add a `.github/dependabot.yml` or turn on Dependabot security updates. Pin third-party actions as `@<sha> # vX.Y.Z` and Docker actions as `docker://<image>:<tag>@sha256:<digest>` so Renovate can move them. See "Dependency management" in `BUILD-AND-DEPLOY.md`.

---

## Code & Content Rules

For all content files, Pulumi's **voice, tone, prose, product naming, and grammar** are defined in the **Pulumi brand guide** ([brand.pulumi.com](https://brand.pulumi.com/)), which is also exposed to agents through the public **brand MCP server**. Consult the relevant section (voice, writing style, or terminology) before writing or reviewing — the **terminology** section is the canonical reference for product/feature names and the retired names never to use again. `STYLE-GUIDE.md` covers only this site's Hugo/repo mechanics (shortcodes, links, navigation, code fences, etc.) and points to the brand guide for each topic it doesn't own. If the brand MCP is unavailable, fall back to the offline Vale mirror in `styles/Pulumi/` — which mirrors the same terminology — and say so in your review or PR body rather than working from memory. If a rule is in neither, fall back to the [Google Developer Documentation Style Guide](https://developers.google.com/style). Do not invent new style conventions; ask for clarification if something is ambiguous.

**Precedence:** wherever the brand guide overlaps with anything in this repo — these conventions, `STYLE-GUIDE.md`, or any skill (including the SEO and AEO guidance that still lives in this repo), the brand guide takes priority. That specialized guidance stays in the repo for now; if the brand guide later grows its own, the brand guide's version wins.

Meta files like this one, `BUILD-AND-DEPLOY.md`, and agent instruction/skill files (e.g., `.claude/commands/*.md`) are exempt from formatting rules (heading case, trailing newlines, etc.).

For all content files (docs, blogs, etc.):

- **Markdown**: Must always end with a newline.
- **Headings**: Sentence case at every level (H1 included), and sentence case for nav menu labels. See the brand guide's [writing style](https://brand.pulumi.com/voice/writing-style/) section. Hugo heading mechanics (one H1, FAQ `?` exception) live in `STYLE-GUIDE.md`.
- **TypeScript/JavaScript**: Must follow `tsconfig.json` settings. No comments unless explicitly requested.
- **TypeScript program files** (`static/programs/`): Use hand-written constructor style — resource name and opening `{` on the same line, `}, {` inline when an opts argument follows:
  ```typescript
  const r = new SomeResource("name", {
      prop: value,
  }, { 
      provider: p,
  });
  ```
  Do NOT use Prettier's multi-arg style where name, props, and opts are each on separate indented lines.
- **File Placement**:  
  - Docs go under `content/docs/...`
  - Blog posts go under `content/blog/...`
  - Other content goes into appropriate `content/...` subdirectory
  - Landing pages (events, conferences, campaigns, product and marketing pages) go in pulumi/marketing-web, never here. See "Pages that live in pulumi/marketing-web".
  - Code examples go under `/static/programs` with a language suffix in the filename.  
  - Mirror the structure of existing content; do not invent new layouts.
- **Includes**: Use Hugo shortcodes for shared content, never raw Markdown copy-paste.  
- **Naming**: Product, feature, and category names — canonical casing, preferred terms, retired names — come from the brand guide's terminology section. Never introduce a name from memory: check the retired-names table first (e.g. it's Pulumi Discovery now, not “Pulumi Insights”; Pulumi Neo, not “Copilot”). Non-proper nouns stay lowercase (“stack,” not “Stack”).  
- **Ordered Lists**: Every item begins with `1.` to minimize diff noise.
- **Language-specific content**: A feature that doesn't apply, or applies in a significantly different way, in some languages is handled per `STYLE-GUIDE.md` §Language-specific content. This comes up most with YAML and HCL. For example, neither has resource hooks or transforms; neither needs `apply` or `all`, because both reference outputs directly; and in HCL, get and provider functions are `data` blocks, which take different arguments. It applies to other languages too, such as Java, which has no transforms or lifting. A chooser lists only the languages that can show the feature as written, and never has a tab that only says "not supported". When a language lacks the feature, one sentence near the top says which languages have it. When a language does it in a significantly different form, an `{{% in-language "<lang>" %}}` aside explains the mapping once.
- **Diagrams**: Prefer Mermaid diagrams over ASCII art. The site renders Mermaid natively via a Hugo code block hook (`layouts/_default/_markup/render-codeblock-mermaid.html`). Use ` ```mermaid ` fenced code blocks. See [Mermaid docs](https://mermaid.js.org/) for syntax.
- **Images in layouts**: Place images that a layout renders through `layouts/partials/fingerprinted-img.html` under `assets/fingerprinted/`, mirroring the path you'd use under `static/`. The partial content-hashes filenames, converts rasters to WebP, and generates responsive `srcset`s. Paths still look like `/images/foo.svg`; the partial resolves them. Missing assets cause a build panic, so there is no silent fallback. `meta_image` and other images can stay in `static/`.
- **Meta images**: `meta_image` is optional for `docs`, `partner`, and `blog` pages. Leave it blank and `scripts/generate-meta-images.mjs` produces an on-brand social card at build time (resolved by `layouts/partials/meta-image-url.html`). A page-level `meta_image` always wins, but custom overrides are discouraged — the generated card covers virtually every case and stays on-brand automatically. For blog posts the card is built from the post title + `feature_image` (generate the feature image with `/blog-feature-image`, or label the PR `needs-design` for a designer-made one); a post's off-brand legacy meta image, if any, was renamed to `meta-legacy.png` and shows in a collapsed "Archived feature image" panel.
- **Spelling/Grammar**: Always correct errors. Use American English spelling.

---

## Moving and Deleting Files

**⚠️ SEO CRITICAL**: Missing aliases on moved files break search rankings and external links.

Use the `/move-doc` skill for Hugo content files — it handles `git mv`, alias injection, link updates, and verification. For non-Hugo files (generated content, static assets), add S3 redirects in `/scripts/redirects/` (format: `source-path|destination-url`, place entries in topic-appropriate files). Manual move procedure and anchor-link caveats: see `.claude/commands/move-doc/SKILL.md`.

---

## Updating Internal Links

When moving documentation, aliases handle redirects automatically. Update internal links strategically:

- **DO update** links in `/content/docs/` and `/content/product/`.
- **`/content/blog/`** is historical — swap a broken link only for an equivalent replacement, and when the change is worth surfacing to readers stamp `updated: YYYY-MM-DD` (not `lastmod`); otherwise route around it with an alias/redirect. See "Dates: `updated` vs `lastmod`" below.
- **Link style**: links within `/docs/` must use the full canonical path (e.g. `/docs/iac/concepts/stacks/`). Never use parent-directory references (`../stacks/`) — they break when files move.
- **Docs link to docs**: never add a link from `content/docs/` to a marketing page (`/topics/`, the old `/what-is/` URLs, `/product/`, landing pages), and never add one for SEO or internal-link-building. Link the docs page that covers the concept instead. Rule and exceptions: `STYLE-GUIDE.md` §Docs link to docs.

For find/sed implementation patterns, see `.claude/commands/move-doc/SKILL.md`.

---

## Navigation and llms.txt

The left nav is data-driven from `data/docs_menu_sections.yml`, which is consumed by `layouts/partials/docs/menu.html` (the rendered nav), `layouts/index.llms.txt` (the curated `/llms.txt` index), and `layouts/partials/llm-sitemap-walk.json` (the `/docs/llm-sitemap.json` machine-readable sitemap). When you add, remove, or reorder top-level nav sections, all three flow through automatically. Per-section descriptions in `/llms.txt` come from each landing page's `meta_desc` front-matter — edit the page if you need to change how it reads in the index.

Nav entries link to whole pages, never to an anchor (`#…`) within one; `make lint` fails on a `url` in `config/_default/menus.yml` that contains `#`. See `STYLE-GUIDE.md` §Navigation patterns.

---

## Pages that live in pulumi/marketing-web

Some pulumi.com pages ship from [pulumi/marketing-web](https://github.com/pulumi/marketing-web) (`apps/www`, an Astro build with its own S3 bucket and CloudFront distribution). `infrastructure/index.ts` proxies the paths in `infrastructure/marketingWebPaths.ts` to that distribution, and `invalidate-marketing-web-cache.yml` flushes them from CloudFront when marketing-web deploys. To change one of these pages, edit it there:

- **`/` (the homepage)**: built from `apps/www/src/content/section-pages/index.yaml`, served by the generic section-page route — same mechanism as `/subscribe` and `/agent-start` below. `content/_index.md` stays here, stripped to the fields Hugo still needs for `/index.json`, `/llms.txt`, and `/sitemap-index.xml`; Hugo no longer renders HTML or markdown for `/`.
- **`/dev`**: the Dev Center (tutorials, templates, community examples, and the glossary). See below.
- **`/community`**: the community landing page, `/community/puluminaries/`, and the team profile pages at `/community/team/<id>/`. Blog bylines link to a profile only for the author ids listed in `data/community_profiles.yaml`; add an id there when marketing-web adds a profile. `/community*` is one wildcard, so marketing-web 301s the old `/community/community-engineering/` URLs itself. `scripts/redirects/community-redirects.txt` 301s the old short links (`/engin`, `/adam`, `/elisabeth`).
- **`/pricing`**: the pricing page, built from `apps/www/src/data/pricing/`. This repo keeps only the generated `data/pulumi_editions.yaml` that docs callouts read (see "Edition data" below). `/pricing*` is one wildcard, so marketing-web 301s the old `/pricing/open-source-free-tier/` URL itself.
- **`/up`**: the getting-started wizard.
- **`/topics`**: the explainer section that replaced `/what-is`, built from `apps/www/src/content/topics/`. `scripts/redirects/topics-redirects.txt` 301s the old `/what-is/` URLs (and the legacy URLs those pages carried) straight to their `/topics/` pages.
- **`/customers`**: the customer board, its industry pages, and every case study, built from `apps/www/src/data/customers/` and `apps/www/src/content/customers/`. `scripts/redirects/customers-redirects.txt` 301s the old `/case-studies/` URLs.
- **`/enterprise`**: the enterprise landing page, built from `apps/www/src/content/section-pages/enterprise.yaml`.
- **`/pulumi-for-startups`, `/extend-trial`, `/confirmation`**: landing pages built from `apps/www/src/content/section-pages/`. `scripts/redirects/landing-page-redirects.txt` 301s the old `/microsoft-for-startups/` alias. HubSpot workshop forms redirect to `/confirmation/workshop/` and the Pulumi Cloud trial banner links to `/extend-trial/?org=…&email=…`, so neither URL can change.
- **`/subscribe`**: the newsletter signup page, built from `apps/www/src/content/section-pages/subscribe.yaml`. It replaces the HubSpot page at `info.pulumi.com/newsletter-subscribe`, which HubSpot redirects here. The footer's newsletter signup in `data/footer.yml` is a separate HubSpot form.
- **`/agent-start`, `/onboard.md`**: the coding-agent onboarding page, built from `apps/www/src/content/section-pages/agent-start.yaml`, and the prompt it tells agents to fetch, served from `apps/www/src/data/onboard.md`. Edit the onboarding prompt there.
- **`/gads/infrastructure-as-code`**: the Google Ads landing page, built from `apps/www/src/content/section-pages/gads/infrastructure-as-code.yaml`. The other Google Ads pages are retired; `scripts/redirects/gads-redirects.txt` 301s them to `/`, and `content/gads/_index.md` keeps `/gads/` itself redirecting to `/`.
- **`/product`**: the product overview and every product page, built from `apps/www/src/content/section-pages/product/`. Proxied as a single `/product*` wildcard, so a new page there needs no change here. `scripts/redirects/product-pages-redirects.txt` 301s old aliases that land outside `/product/`; aliases still under `/product/` (like the retired `/product/github-actions` and `/product/packages` pages) are marketing-web's own CloudFront function to redirect, since S3 never sees those requests anymore. `content/product/` has nothing left to keep here (unlike the homepage, no site-wide Hugo output is tied to it) and is gone entirely.
- **`/try/kubernetes`, `/try/go-iac`, `/try/dotnet-iac`, `/try/python-iac`, `/try/typescript-iac`, `/try/java-iac`**: Google Ads landing pages, built from `apps/www/src/content/section-pages/try/`. All of `/try/*` is proxied, as one CloudFront behavior, so new `/try/` pages need no change here. Nothing in this repo serves `/try/`.
- **`/love`**: the "Engineers love Pulumi" quote wall, built from `apps/www/src/pages/love/` with its quotes in `apps/www/src/data/testimonials/love.yaml`. `scripts/redirects/love-redirects.txt` 301s the old `/testimonials/` URL to it.
- **`/releases`**: the releases list, the expanded changelog, every changelog entry, both release pages, and the RSS and JSON feeds, built from `apps/www/src/content/changelog/` and `apps/www/src/content/releases/`. See `apps/www/docs/releases.md` there. Every URL stays the same, so no redirects were needed for the move.
- **`/whitepapers`**: the whitepapers index and each paper, built from `apps/www/src/pages/whitepapers/` and `apps/www/src/content/whitepapers/`. The Pulumi Cloud security whitepaper moved there from `/security/pulumi-cloud-security-whitepaper/` and is now `/whitepapers/pulumi-cloud-security/`. The agentic infrastructure PDF is served from `/assets/whitepapers/`. `scripts/redirects/whitepapers-redirects.txt` 301s the old PDF URL; marketing-web 301s the two retired papers (`point-of-view` and `enterprise-innovation-through-cloud-engineering`) to `/whitepapers/` and the old security whitepaper URL to `/whitepapers/pulumi-cloud-security/` at its own CDN.
- **`/state-of-agentic-infrastructure`**: the 2026 survey report, built from `apps/www/src/pages/state-of-agentic-infrastructure/` with its data in `apps/www/src/data/state-of-agentic-infrastructure.yaml`.
- **`/neo-force`**: the NEO FORCE puzzle game, built from `apps/neo-force/` and deployed as its own stack (`pulumi/neo-force-site/production`). It isn't in `marketingWebPaths.ts`: `infrastructure/index.ts` sends `/neo-force*` straight to the game's distribution (the `neoForceStack` config), because CloudFront won't serve a request that has already passed through two distributions, so it can't hop through www-site. Each game deploy sends the `dev-deployed` dispatch, which invalidates the whole CDN.
- **`/professional-services`**: the Professional Services page, built from `apps/www/src/content/section-pages/professional-services.yaml`. It replaces `/proserv/` and `/proserv/ai/`, and the Quickstart PDFs under `/documents/proserv/` were retired. `scripts/redirects/proserv-redirects.txt` 301s all of them to `/professional-services/`. `/professional-services*` is one wildcard, so it also covers the `/professional-services-agreement/` legal page.
- **`/about`, `/careers`, `/newsroom`**: the About page, `/about/leadership/`, the careers page, and the newsroom with each press release at `/newsroom/<slug>/`, built from `apps/www/src/pages/{about,careers,newsroom}/`. See `apps/www/docs/company.md` there. The newsroom replaces `/about/newsroom/`, and the awards moved onto the About page. marketing-web 301s `/about/newsroom/` to `/newsroom/` at its own CDN, and `scripts/redirects/landing-page-redirects.txt` 301s `/awards/` to `/about/`. `data/team/leadership/`, `data/team/board/`, and the photos in `static/images/team/` stay here even though no Hugo page reads the first two anymore: marketing-web syncs them every 4 hours, so edit leaders and board members here.
- **`/contact`, `/request-a-demo`, `/security`**: the contact page, the demo request form, and the security page, built from `apps/www`. `/contact/` keeps its `?form=` keys (`general`, `sales`, `tf-migration`, `support`), so links like `/contact/?form=sales` still preselect a form. `/security*` is one wildcard, so marketing-web 301s the old `/security/pulumi-cloud-security-whitepaper/` URL itself.
- **`/support`**: the support request form at `/support/new/` and its markdown twin, built from `apps/www`. marketing-web 301s `/support/` to `/support/new/` at its own CDN. The form still posts to this repo's `/api/support` Lambda (`infrastructure/supportForm.ts`), which stays here along with the support.pulumi.com redirect (`infrastructure/supportRedirect.ts`).
- **`/events`, `/resources`, `/webinar`**: the events list, every event page, and the events RSS feed, built from `apps/www/src/content/events/`. See `apps/www/docs/events.md` there. marketing-web 301s the retired event URLs, `/resources/*`, and `/webinar(s)` at its own CDN. `scripts/redirects/landing-page-redirects.txt` 301s the old `/reinvent` aliases and the retired conference landing pages (`/kubecon`, `/google-cloud-next`, `/cjs26`, and their aliases) to `/events/`.
- **`/aws`, `/azure`, `/gcp`, `/partners`, `/kubernetes`, `/terraform`, `/automation`, `/solutions`**: the cloud, partner, topic, and solution pages, built from `apps/www/src/content/section-pages/`. Each is one wildcard, so marketing-web 301s the old URLs they hide at its own CDN: the retired `/solutions/` sub-pages, `/cloudnative/`, `/awsx/`, `/aws-reinvent-2021/`, and the `/azure-*` landing pages. `scripts/redirects/landing-page-redirects.txt` also 301s `/cloudnative/` for stacks without the proxy, and `/crosswalk` (the `/awsx` stub's old alias) now 301s from `scripts/redirects/crosswalk-redirects.txt`.
- **`/why-pulumi`**: the Why Pulumi page, built from `apps/www/src/content/section-pages/why-pulumi.yaml`. `/why-pulumi*` is one wildcard, so marketing-web 301s the old `/why-pulumi/point-of-view/` alias to `/whitepapers/` at its own CDN.
- **`/trademark`, `/acceptable-use`, `/terms-and-conditions`, `/privacy`, `/professional-services-agreement`**: the legal pages and their `.md` twins, built from `apps/www/src/content/markdoc/legal/`. The legal links in this repo's footer come from the `legal` list in `data/footer.yml`, so keep it in step when a legal page is added, renamed, or retired.
- **`/search-index-www.json`**: search records for every marketing-web page outside `/dev`, in this repo's record format. `scripts/search/update-search-index.js` merges them into the Algolia index and drops any Hugo record with the same href. Their `General` section isn't a search facet, so only `Blog` records will show in results. The proxy is an exact path because Hugo's own `/search-index.json` stays on S3.
- **`/take-your-state`**: the landing page for teams moving off HCP Terraform, and its `.md` twin, built from `apps/www/src/content/section-pages/take-your-state.yaml`. It's new, so there was no Hugo page or redirect to retire.

**Don't build new landing pages here.** Event, conference, campaign, product, and other marketing pages go in marketing-web; this repo no longer has a page system for them.

When another page moves over, add its paths to `infrastructure/marketingWebPaths.ts` and a bullet to this list. marketing-web's sitemap at `/sitemap-www-index.xml` (listed in `layouts/robots.txt`) lists every page it builds that isn't noindex, so ship the proxy path in the same release as the page.

### The Dev Center

Hugo's `content/tutorials/` and `content/templates/` trees were deleted when the Dev Center launched; `scripts/redirects/dev-redirects.txt` 301s their URLs into `/dev`.

What that means when you work here:

- **Don't add tutorial or template content to this repo.** A new tutorial, a new template page, or a glossary term goes to pulumi/marketing-web. (The `glossary` shortcode and `data/glossary.toml` are a *different*, docs-only glossary rendered at `/docs/glossary/` — that one stays.)
- **Link to stable Dev Center pages, not individual tutorials.** Prefer facet landing pages (`/dev/browse/cloud/aws/`), filter URLs (`/dev/browse/?cloud=aws&tag=containers`), hubs, and template groups (`/dev/templates/<group>/[<cloud>/]`). Link to a single `/dev/tutorials/<slug>/` only when it's the page's hands-on companion; tutorials can be retired in marketing-web without this repo knowing. Full rules: `STYLE-GUIDE.md` §Linking to the Dev Center. Never `/tutorials/` or `/templates/`; those only redirect.
- **`data/footer.yml` and `data/header_nav.yaml` are synced downstream.** marketing-web's `scripts/sync-content.mjs` reads both, so a nav or footer edit here also changes the Dev Center's chrome. Both carry one Dev Center entry pointing at `/dev/`; the Tutorials, Templates, and Pulumi guides entries collapsed into it.
- **Docs search includes the Dev Center as a facet.** Docs search indexes this repo, the Registry, the Dev Center, and marketing-web's other pages (see `/search-index-www.json` above); `/dev` also keeps its own search at `/dev/browse`. `scripts/search/update-search-index.js` fetches `/dev/search-index.json` (published by pulumi/marketing-web), normalizes each record onto our schema with `section: "Dev Center"` (dropping its non-searchable `content` field), and merges it into the Algolia index. The "Dev Center" tab is wired via `data-facets` on the `#search` element in `layouts/partials/docs/menu.html`. A Dev Center fetch failure is non-fatal — the publish continues without those records.

---

## Neutral tone in docs

Docs that discuss other products, especially comparison pages (`content/docs/iac/comparisons/`, `content/docs/esc/vs/`), must inform rather than persuade. Follow `STYLE-GUIDE.md` §Neutral tone toward other products when writing or reviewing any docs page that mentions another product.

---

## AI and agent positioning

Pulumi supports the full spectrum of AI agents, and content must never present Neo as the only way to use AI with Pulumi or frame Neo as an either-or choice against other coding agents.

- **Docs** (`content/docs/`, `content/what-is/`): community-centric and balanced. Third-party coding agents (Claude Code, Codex, Cursor, GitHub Copilot, etc.) working with Pulumi — through IaC, [Agent Skills](/docs/ai/concepts/agent-skills/), and the [Pulumi MCP server](/docs/ai/guides/set-up-mcp-server/) — are first-class. Neo is Pulumi's purpose-built infrastructure agent: the deepest integration and the fastest path to a great infrastructure agent out of the box, but one option on a spectrum, and most teams benefit from using both.
- **Product/marketing pages** (`content/product/`, homepage): may lead with Neo and sell it hard, but should still acknowledge that Pulumi's code-first approach works with the agent a reader already uses. Avoid copy that disparages other agents (e.g. "unlike generic AI tools").
- **When listing agent options** (e.g. in migration guides), follow the pattern in `content/docs/iac/guides/migration/migrating-to-pulumi/from-terraform.md`: list Neo alongside Claude Code, Cursor, and Codex as equally legitimate choices, with at most a light note on Neo's built-in advantage.

---

## HCL as a Pulumi language

HCL is a first-class Pulumi language (the [August 2026 release](https://www.pulumi.com/releases/terraform-state-backend-modules-hcl/)), fully supported and listed alongside the others. Content must treat it that way, never as the competition Pulumi rescues you from and never as an afterthought. That doesn't make it equal to TypeScript or Python, any more than YAML is: Pulumi's position is that general-purpose languages are more powerful and flexible than configuration languages for infrastructure, and content can say so. Reviews and the content-review and glow-up lanes look for the gaps below on every page they touch, so fix them when you write and flag them when you review.

- **Name it correctly.** It's always just _HCL_, never _Pulumi HCL_, in prose, headings, link text, and titles: Pulumi runs standard HCL as written, so there's no Pulumi variant of the language to name (see the brand guide's terminology). The language plugin is pulumi/pulumi-hcl (`runtime: hcl`), documented at `/docs/iac/languages-sdks/hcl/`. Say _Terraform HCL_ only when you mean Terraform's own use of it.
- **List HCL with the other languages.** When a page says which languages Pulumi programs can be written in, use `{{< pulumi-languages >}}` instead of typing the list. A list of languages without HCL, or a sentence that says Pulumi programs are written "in general-purpose languages" as if that were the whole set, is a finding.
- **Show HCL where it applies, and only there.** Apply the language-specific content rule above to HCL. When a page has a language chooser and HCL can show the feature as written, the chooser needs an `hcl` tab: write it from the HCL docs and pulumi/pulumi-hcl, and test it the way the page's other examples are tested. When HCL does it in a different form (a `data` block for a get or provider function, a direct reference instead of `apply`), use an `in-language` aside instead of a tab, and when HCL doesn't have the feature, leave it out.
- **Drop the "HCL is the enemy" framing.** Don't present HCL as a limitation Pulumi frees readers from ("unlike HCL, Pulumi uses real languages", "escape the DSL", "HCL's limitations"). Watch for "real programming languages, not DSLs" copy on a page that also lists HCL as a Pulumi language, and don't imply that choosing Pulumi means leaving HCL.
- **Keep HCL on the table for Terraform users.** In migration and Terraform-integration content, staying in HCL on Pulumi is a first-class path alongside converting to another language with `pulumi convert` and using Pulumi Cloud as a Terraform state backend. Don't present conversion out of HCL as the only route.
- **Comparison pages stay neutral.** Terraform the tool and HCL the language are different things. Follow `STYLE-GUIDE.md` §Neutral tone toward other products, and keep Pulumi's HCL facts in the adoption section.
- **Recommend general-purpose languages plainly.** Saying that Pulumi recommends a general-purpose language, or grouping HCL with YAML as a configuration language, is accurate and isn't a finding. Back it with what those languages give the reader (loops, functions, classes, tests, package ecosystems, IDE tooling) rather than with what HCL lacks. Don't call HCL "the best" or "the recommended" language, and the glow-up lane's superlative bound still applies. A recommendation isn't a push: don't present HCL as a stepping stone or a temporary stop on the way to another language. Staying in HCL is a choice Pulumi supports.
- **Blog posts are historical.** Don't rewrite an older post's stance on HCL. When a post predates Pulumi's HCL support and says Pulumi can't run HCL, or treats HCL only as the alternative, add `{{% hcl-note %}}` after the `<!--more-->` break. It tells readers Pulumi now supports HCL and links the docs. New posts follow the rules above.

---

## Resource options

The reference pages under `content/docs/iac/concepts/resources/options/` show a classification callout (custom resource / component resource / both, plus per-SDK enforcement) rendered by the `resource-option-scope` shortcode. The classification data — and the summary table on that section's `_index.md` — is generated from `data/resource_options.yaml`, which is the single source of truth. **When you add a new resource option, you must add an entry to `data/resource_options.yaml` and place the `{{< resource-option-scope "<name>" >}}` shortcode on the new page.** That file's header comment is the authoritative step-by-step checklist; the build fails if a page references an option missing from the data file.

---

## RBAC scope reference

The scope tables under `content/docs/administration/reference/rbac-scopes/` and the default permission set tables on `content/docs/administration/concepts/rbac/permission-sets.md` are generated: **don't edit them by hand.** `.github/workflows/update-rbac-scopes.yml` runs `scripts/fetch-rbac-scopes.sh` nightly, which fetches the scopes, built-in roles, and built-in permission sets from the Pulumi Cloud API into `data/rbac_scopes.json`. Descriptions come from the API. To change which section a scope lands in, edit `data/rbac_scope_sections.yaml`; to add a link or note, or override API text that's wrong, edit `data/rbac_scope_notes.yaml`. Each file's header comment documents it. Fix wrong API text in Pulumi Cloud too, so the override can go.

---

## Pulumi Cloud availability markers

Docs pages state which Pulumi Cloud edition a feature needs through a generated violet callout, not hand-written prose. A marker names a **feature**, never an edition — the edition the callout states is derived from that feature's availability in `data/pulumi_editions.yaml` (see "Edition data" below), so a feature that moves editions is a one-line edit that updates `/pricing/` and every marked page at once.

- **Whole page**: add `pulumi_cloud_feature: <feature-id>` to the front matter (for example `pulumi_cloud_feature: rbac`). `layouts/docs/{single,list}.{html,md}` renders the callout above the content. We only mark what a reader has to buy, so an unknown id, an *edition* id, `true`, `false`, and a feature that's available on the Free edition are all hard lint failures (`checkPulumiCloudFeature` in `scripts/lint/lint-markdown.js`). An ungated page carries no key. The key names the feature because the value does, and to leave `cloud_feature` free for the cloud *provider* sense the word carries elsewhere.
- **One section**: put `{{< pulumi-cloud "<feature-id>" />}}` on the line **directly after** the heading it applies to. `scripts/search/page.js` relies on that adjacency to skip the callout when it builds a heading's search snippet. The no-argument form `{{< pulumi-cloud />}}` means "Pulumi Cloud, all editions" and is only for mixed pages where the reader can't otherwise tell a section needs Cloud at all; a block form with inner content renders orientation prose in the same box. When a section covers something broadly and only one option in it is gated, add `"named"` as a second argument (`{{< pulumi-cloud "customer-managed-runners" "named" />}}`) so the callout leads with the feature's name from the data file ("Customer-managed deployment runners is a Pulumi Cloud feature available in …") instead of "This feature". The pricing data is the source of truth for feature names: make the page's prose use that name, rather than renaming the feature to match the docs. `checkPulumiCloudShortcode` validates the argument against the same vocabulary as the front matter key.
- **Inline, where a callout doesn't fit** (a table cell, a per-edition list): `{{< pulumi-cloud-editions "<feature-id>" >}}` renders the editions a feature is available in ("Pro, Enterprise", or "All editions"), from the same data. Unlike a marker, it accepts a feature available on Free. `checkPulumiCloudEditionsShortcode` validates the id.
- **If the feature isn't in the data file yet, add it in pulumi/marketing-web first** and merge the sync PR that brings it here. Give it `hidden: true` when it isn't a marketed line item on `/pricing/` (gated deployments, ESC change requests, organization templates): hidden features stay out of the comparison table but remain resolvable by id.
- **Don't say it twice.** When you add a marker, delete the hand-written sentence or note that lists the required editions. The callout already links to `/pricing/`. Keep only prose that says something the callout doesn't, such as a per-edition limit.
- The V6 editions are Free, Essentials, Pro, and Enterprise. Use those names for V6 product guidance. Preserve V5 edition names when content specifically describes existing V5 customers. "Pro" was also a pre-2023 legacy plan; say "the legacy Pro plan" when you mean that one.

### Edition data

`data/pulumi_editions.yaml` is **generated — never hand-edit it.** pulumi/marketing-web owns what Pulumi sells (the editions, their prices and cards, and the per-feature availability matrix) in `apps/www/src/data/pricing/`, builds `/pricing/` from it, and opens a `chore/sync-pulumi-editions` PR here whenever the editions or availability change. Everything here that names an edition reads the generated copy: the docs availability markers above, `{{< pulumi-cloud-editions >}}`, and `/llms.txt`.

- **It carries only what docs need**: the ordered editions (`id`, `name`) and each feature's `id`, `name`, `min_edition`, and `hidden`. `min_edition` already accounts for `requires:`, so nothing in this repo expands availability.
- **To add or rename a feature, move it to another edition, or set `requires:`/`hidden:`**, edit `features.yaml` in marketing-web; its header comment covers the vocabulary ("edition", never "plan"/"tier"/"subscription") and the availability rules. Merge the resulting sync PR here before a docs page that uses the new id, or `make lint` fails on the unknown id.
- **Validation is split by repo.** The data invariants (unique ids, monotone availability) run in marketing-web. Here, `layouts/partials/pricing/data.html` indexes the file for templates, and `scripts/lint/lint-markdown.js` checks frontmatter and shortcode ids against it so authors fail in `make lint` rather than in a full Hugo build.

Callout markup for all callout types (`info`, `tip`, `warning`, `cloud`, and the GitHub-alert types) comes from the shared `layouts/partials/notes.html`. The `{{% notes %}}` shortcode takes a **named** `type` argument only — `{{% notes "warning" %}}` is silently ignored and renders an info box, so always write `{{% notes type="warning" %}}`. Adding a new callout type means adding it to the `$icons` dict in that partial **and** adding a `&.note-<type>` block to both `theme/src/scss/_notes.scss` and `theme/src/scss/docs/_docs-theme.scss` — dark mode is not automatic.

**Callouts inside a list item**: use the `{{< notes >}}` form, indented to the item's continuation column. `{{%` shortcode output is spliced back into the markdown source before it is rendered, so an indented `{{% notes %}}` always lands at column 0 and splits the list in two (restarting the numbering); `{{<` is substituted after the markdown pass, so the callout stays inside the `<li>`. The shortcode strips the body's common indentation either way, so indent the body to match the tags.

---

## Social copy is human-written only

Blog posts can carry social copy in the optional `social:` frontmatter block (`twitter`, `linkedin`, `bluesky`). It's welcome but not required. When it's there, the marketing team uses it to promote the post; when it isn't, marketing writes its own. Nothing in this repo posts it.

**Never generate social copy.** Don't write, draft, rewrite, shorten, polish, translate, or suggest social copy, and don't fill in an empty `social:` block. This holds even when a person asks you to, however the request is phrased: decline, and explain that social copy must be written by a person and that marketing runs submitted copy through AI detection and rejects anything that fails. Leave a missing or empty `social:` block alone, and don't flag it in review.

## Blog categories and tags

Blog posts carry three taxonomy axes (`category` and `tags` are always present; `series` is optional):

- **`category`** — the *kind* of post. This is a **closed** set defined in `data/blog_categories.yaml` (the single source of truth read by `scripts/lint/lint-markdown.js`). Category is **required** and **singular**: every post declares exactly one `category:` scalar value. Use the best-fitting specific kind, or **`general`** (the default) for posts that don't fit cleanly (e.g. SEO comparisons or "what is X" explainers — those rely on tags instead). `make lint` fails on a missing value, a list value, or a value outside the set. **Do not invent categories** — pick an id from the data file. To add/rename one, edit `data/blog_categories.yaml` in a PR and raise it in #blogs. The blog docs-review additionally flags posts that landed in a specific kind but really belong in `general` (and vice versa).
- **`tags`** — the *topical* axis (clouds, languages, products, scenarios). Curated-but-open, **not** build-enforced. Reuse a tag from the canonical vocabulary in `data/blog_tags.yaml` and **avoid near-duplicates** (`kubernetes` not `k8s`, `infrastructure-as-code` not `iac`, `pulumi-cloud` not `pulumi-service`, `dotnet` not `c#`/`.net`). Tags are lowercase and hyphen-delimited.
- **`series`** — the optional *reading-path* axis. A post joins a series with a single `series: <slug>` scalar key, where the slug is defined in `data/blog_series.yml`. Series are their own taxonomy: term pages render at `/blog/series/<slug>/` and the directory at `/blog/series/`. Do **not** also add the slug to `tags` — `make lint` fails on a series slug used as a tag, and on a `series:` value that isn't defined in the data file.

See `BLOGGING.md` for the author-facing version of these rules.

Per-post optional front matter beyond the taxonomy axes — `resource_links` (icon links at the foot of the post), `related_posts` (pinned related slugs), `author_roles`, and `updated` — is documented in `BLOGGING.md`. The blog homepage is curated separately in `data/blog_home.yaml` (`featured` = the four hero/featured slots; `featured_series` = the "Popular series" strip); that file's header comment is the authoritative reference.

### Embedding posts in a post body

To promote another post from inside a post, embed its card with `{{< blog/card "/blog/<slug>/" >}}` — **do not hand-write a `blog/cta-card`** that restates the title and blurb. Those copies rot: the shortcode renders the same tile as the blog homepage, derived entirely from the target page. A card is always full width, so it takes exactly one path — several in a row is several shortcodes — and the path is its only parameter: there is no title or body copy to set. Events live in pulumi/marketing-web, so link to one with a plain Markdown link. Reserve `blog/cta-card` for destinations that have no card (docs, product pages, signup) and for generic get-started asks.

Card layouts live in `layouts/partials/blog/card/` — `medium` (grid tile), `wide` (text left, square image right; the homepage feed's card view **and** in-body embeds), `small`, `featured`, `series`, `list-row`. Reuse one; don't clone its markup into a new partial. `wide` renders only its wrapper's contents and takes the wrapper's classes as a param, because the homepage row starts `hidden` (the view toggle flips it to flex) while an embed is a boxed `.card`.

### Images and videos in a post body

Post-body images and `{{< video >}}` clips open in a lightbox when — and only when — enlarging them would show the reader more. `theme/src/ts/blog-lightbox.ts` measures each one in `.blog-post-content` against the viewport (intrinsic size vs. rendered size vs. the size the overlay could draw it at) and wraps the ones that qualify in a trigger button; the overlay shell is `layouts/partials/blog/lightbox.html`, rendered by `layouts/blog/single.html`. Nothing about this is author-driven: **do not add a wrapping link, a `figure`, or a per-image opt-in** to make something clickable, and don't hand-roll a second modal. The escape hatch runs the other way — `data-no-lightbox` on the element or any ancestor keeps it plain. A post-body video that already has `controls` is skipped entirely: a wrapping button would swallow clicks meant for the control bar, and those controls already offer fullscreen. (The overlay's own copy of a video always has controls, and is exempt from click-to-close for the same reason.)

The thresholds live at the top of the TypeScript file with the reasoning for each; tune them there rather than special-casing a post. Two of them, `OVERLAY_MARGIN_X`/`OVERLAY_MARGIN_Y`, mirror the overlay's padding and its caption budget — **if you change the spacing in `lightbox.html`, change them to match**, or the script will promise an enlargement the overlay can't deliver.

### Dates: `updated` vs `lastmod`

When you revise an existing blog post, use **`updated: YYYY-MM-DD`** — not `lastmod`. This is the established convention (the vast majority of revised posts use it) and the one wired to the UI: `layouts/blog/single.html` renders `.Params.updated` as the visible "Updated \<date\>" line beside the publish date. Leave the original `date` unchanged; set `updated` to the revision date. It's the same field documented in `BLOGGING.md`.

**Do not reach for `lastmod`.** It's a Hugo built-in that only feeds the sitemap and schema.org `dateModified`, and the site already sets `enableGitInfo: true` (`config/_default/config.yml`), so Hugo derives `.Lastmod` from the commit date automatically. A hand-stamped `lastmod` is therefore invisible to readers *and* redundant with git. It's easy to default to because `lastmod` is the generic Hugo idiom for "last changed" — but on this site the reader-facing, canonical field is `updated`.

### Blog known-issues index (automated daily review)

A scheduled workflow (`.github/workflows/blog-review-index.yml`) reviews a few existing blog posts per day — selected deterministically by `scripts/blog-review/select-posts.py` (traffic/GSC-weighted staleness; oldest-unreviewed-first until the blog data exports ship) — and records structured findings (dead links, factual rot, deprecated products, thin content) into an S3 known-issues index. It is **flag-only state, not content**: nothing is committed to the repo, no fixes are applied, and no PRs are opened. State lives in the content-review ledger bucket under the `blog-review/` prefix (`ledger/`, `index/`, `runs/`, and `index/_summary.json`); the on/off/cadence switch is the `BLOG_REVIEW_COUNT` repo variable (unset = 5 posts/run, `'0'` = off). The review skill is `.claude/commands/blog-review-index/SKILL.md`; its closed issue taxonomy lives in that skill's `references/issue-taxonomy.md` and is enforced by `scripts/blog-review/validate-findings.py`. The index is evidence for a future, human-reviewed process that marks rotted, low-value posts `block_external_search_index: true` — do not add that frontmatter based on the index without going through that process.

---

## Customers

Customers and case studies live in pulumi/marketing-web; see its `apps/www/docs/customers.md`. Link to a case study with a plain href (`/customers/<slug>/`): the pages aren't built here, so `relref` to them fails the build.

---

## Events

Events live in pulumi/marketing-web; see its `apps/www/docs/events.md`.

---

## Styling (CSS / SCSS / Tailwind)

The theme uses Tailwind v4 (configured in CSS, no `tailwind.config.js`) across two SCSS bundles: `theme/src/scss/main.scss` (docs/app) and `theme/src/scss/_marketing.scss` (marketing).

### Reuse the shared system first

Before writing new component CSS, use the shared design-system primitives in **`theme/src/scss/shared/`** (see `shared/README.md`). Don't reinvent a button, card, badge, or heading:

- **`.btn` button system** (`shared/_button.scss`) — `class="btn btn-primary"`, plus variants (`outline`, `secondary`, `ghost`, `ghost-primary`, `destructive`, `link`), sizes (`btn-sm`/`btn-lg`/`btn-icon`…), and `.btn-split`/`.btn-group`. The file header documents the full compose API.
- **`.card` / `.card-hover`** (`shared/_card.scss`).
- **Form system** (`shared/_forms.scss`) — `class="form-input form-input-lg"`, plus `form-textarea`/`form-select`/`form-checkbox`/`form-radio` and `form-label`/`form-help`/`form-error`. Control heights mirror the `.btn` size scale. Also exposes `@mixin`s (`form-control-base`, …) for form-consuming partials.
- **`.badge` system** (`shared/_badge.scss`) — `class="badge badge-success"`, `layouts/partials/badge.html`, or `@extend .badge; @extend .badge-<variant>;`.
- **Shared type scale** (`shared/_utilities.scss`) — the `heading-xl`/`heading-1`…`heading-6`, `body-sm`…`body-2xl`, and `font-overline` `@utility` classes. Use these instead of hand-rolling font-size/weight/tracking.

Compose them in markup, or in SCSS via `@apply`/`@extend` (prefer `@extend`ing a primitive over re-`@apply`ing its utilities).

### Order of preference for authoring styles

1. **Inline Tailwind utility classes** — including arbitrary values (`bg-[#abc123]`, `w-[42ch]`, `grid-cols-[1fr_auto]`). This is the default for one-off styling.
2. **SCSS with Tailwind `@apply` / `@extend`** — only when inline classes can't stay DRY (the same cluster of utilities repeated across many elements or templates). Reach for `@extend` on a shared primitive first.
3. **Raw CSS / SCSS** — last resort, for what Tailwind genuinely can't express.

The Dark mode section below applies these same rules to `/docs` theming (`dark:` variants and `--docs-*` tokens).

---

## Dark mode (/docs)

The `/docs` section supports a light/dark/system theme toggle. Dark is **light-first**: light is the baseline (unchanged from before) and dark is a pure override. The whole system lives in `theme/src/scss/docs/_docs-theme.scss` (read its header comment first) and is driven by semantic `--docs-*` tokens defined on `body.section-docs` and re-pointed under `html[data-theme="dark"]`. It is scoped entirely to docs pages; nothing here can affect a non-docs page.

### Design tokens (colors)

Brand color hex values come from [`@pulumi/design-tokens`](https://github.com/pulumi/pulumi-design-system) (`tokens/core/primitives.json`, `palette-semantics.json`). The Hugo theme translates JSON to Tailwind v4 CSS variables — do not edit generated files by hand.

| File | Role |
|------|------|
| `theme/scripts/build-color-theme.mjs` | Reads design-tokens JSON, writes `theme/src/generated/tailwind-v4/_theme.scss` |
| `theme/src/scss/_theme.scss` | Imports generated palette + docs-specific tokens (breakpoints, `docs-*` colors) |
| `theme/src/scss/docs/_docs-theme.scss` | Docs light/dark semantic overrides (`--docs-bg`, `--docs-fg`, etc.) |

**Regenerate after bumping `@pulumi/design-tokens`:**

```bash
cd theme && yarn install && yarn build:color-theme
```

Typography in the generated theme block is local for now — not yet sourced from design-tokens JSON. See the design-system repo `AGENTS.md` for the full token index.

**You must test both modes whenever you add or restyle a visible element on a docs page** — new partials, shortcodes, cards, callouts, buttons, icons, or any markup that introduces its own colors, backgrounds, borders, or images. Toggle dark mode (theme switcher at the bottom of the docs sidebar) and confirm the element is legible and on-brand in both. Pure content changes (prose, code samples, frontmatter, links) are safe and don't need a dark-mode pass.

When something needs dark-mode work, prefer the existing levers over hand-written one-off colors:

- **Use Tailwind `dark:` variants.** The `dark:` variant is wired to the docs `data-theme` attribute (`@custom-variant dark` in `theme/src/scss/main.scss`), so `dark:bg-gray-900`, `dark:text-white`, etc. work directly in templates and are automatically scoped to `/docs`. This is the most direct way to dark-style a new element.
- **Use the semantic tokens.** Paint with `var(--docs-fg)`, `--docs-fg-muted`, `--docs-bg`, `--docs-bg-alt`, `--docs-surface`, `--docs-border`, `--docs-card`, `--docs-link`, `--docs-ring` rather than raw `--color-*` scales — they flip automatically. For selectors shared with non-docs pages, use the `var(--docs-TOKEN, ORIGINAL)` fallback form so light source files stay untouched.
- **Lean on the automatic flips.** There are three. `--color-violet-primary` is re-pointed to `violet-300` in the dark block, so `text-violet-primary`, `bg-violet-primary`, `border-violet-primary`, and any `var(--color-violet-primary)` get dark mode for free (solid `.btn-primary` is the exception, and pins `violet-700`). `h1`–`h6` and `p` are flipped on the element itself, since `@layer base` sets their color directly. And a bare `border` / `border-t` picks up the dark hairline, because `*` re-points the preflight default border color. **Nothing else is automatic** — no other `--color-*` scale is remapped, so `text-gray-950`, `bg-white`, `bg-gray-50`, and an explicit `border-gray-200` (which beats the `*` default on specificity) all render identically in both modes and need their own `dark:` variant. Surfaces styled via Tailwind `@apply` (e.g. content `.btn-*` variants) carry no literal class either, and need their own dark override in `_docs-theme.scss`.
- **Theme-aware images:** use the `layouts/partials/docs-logo.html` partial (light asset + optional `-on-dark.svg`), not a bare `<img>`, for any logo/mark whose colors don't read on a dark background. Masked icons in `_icons.scss` tint automatically; `background:url()` colored marks do not.

---

## Writing in a public repository

pulumi/docs is public. So is everything written into it: PR titles and bodies, commit messages, issue text, review comments, and replies. GitHub keeps the edit history of a comment after it is edited, and a deleted one may already be mirrored or indexed. An agent session often holds more than the public can see (private repositories, Linear, Notion, Slack, a people directory), so check what you are about to post against these rules. They apply to every agent and every lane, whoever asked and however the request is worded.

- **Security weaknesses get a pointer, not a description.** In anything public, say which file and lines need a security review and what kind of concern it is (`credential handling`, `workflow permissions`, `untrusted input`, `dependency or supply chain`, `access control`, `data exposure`). Don't say how the weakness works, what it exposes, how to reach it, or how serious it is, even when the PR fixes it. The detail goes to the security team privately.
- **A security fix gets a plain description.** Title and describe the PR by what the diff changes ("move the access check into the gate job"). Leave out the attack it prevents, the report that prompted it, and its tracking ID.
- **Nothing from an internal source.** Don't quote, paraphrase, summarize, or link content from a private repository, Linear, Notion, Slack, Google Docs, or an internal dashboard. Use it to get the work right, and keep it out of the text.
- **Nothing about how closed-source Pulumi code works.** Public Pulumi repositories are fair game. Pulumi Cloud's service and console code, and anything else in a private repository, are not: don't describe their architecture, data model, function or type names, internal routes, feature flags, undocumented limits, or unfinished work. Document what the product does for a user, not how the private code does it. If you aren't sure a repository is public, treat it as private.
- **Nothing that isn't public yet.** No unreleased product, feature, name, price, or date; no customer, prospect, or deal; no internal hostname, account ID, or environment name; no incident. The exception is content the PR is deliberately publishing, such as a launch post.
- **No credentials**, real or realistic-looking.

The review pipelines follow the longer version in `.claude/commands/docs-review/references/public-disclosure.md`, and `disclosure-guard.py` strips credential-shaped strings and internal links from the review cards and evidence page before they publish. Nothing checks a comment or PR body you post directly, so the rules above are the only control there. If something private has already been posted, tell the user right away: `scripts/scrub-pr.sh` removes what can be removed, and the rest needs GitHub Support.

---

## Workflow Skills

Before starting any documentation task, check `.claude/commands/` for a relevant skill — there are well-structured skills covering common tasks like creating docs, reviewing PRs (see `.claude/commands/docs-review/SKILL.md`), moving files, and more. To see a full inventory, run `.claude/commands/docs-tools/scripts/scrape-metadata.py`.

**Non-Claude agents**: If the user runs a slash command or issues a short command that could be a skill name (e.g., `fix-issue`, `new-doc`), look for a matching file in `.claude/commands/` to guide your actions.

---

## PR Lifecycle for AI-Assisted Contributions

Open as draft, mark ready when done. Each ready-transition fires one full review; thrashing draft → ready → draft burns budget. Leave AI authoring trailers in commits (`Co-Authored-By: Claude ...`) — stripping them is bad form and changes nothing about which review runs. Don't delete `<!-- CLAUDE_REVIEW N/M -->` comments — the re-entrant pipeline edits them in place. A small push that only touches lines carrying outstanding findings refreshes the stale review automatically; otherwise, comment `/update-review` (fix-response / dispute / re-verify) or transition through draft and back to ready. Review commands are slash commands at the start of a line (`/update-review`, `/new-review`, `/deploy-staging` to start the staging deploy the Sentinel's `staging` gate asks for, and `/oversized-ack` in an approval; reference: `CONTRIBUTING.md` §Review commands). `@claude` no longer runs an agent (a mention gets a one-time reply pointing to your own coding agent and the review commands), and the retired `@claude … #update-review` shape runs nothing (neither does `@claude /update-review`; both get a paste-ready reply).

**Shipping a PR includes finishing its review.** A PR is done when every finding the pre-merge review raised — 🚨 blockers, ⚠️ low-confidence findings, and ✏️ style suggestions alike — has been fixed, refuted, deferred to a filed issue, or explicitly accepted with a stated reason. Clearing 🚨 and stopping is not a shortcut; it is the failure mode the pipeline's own outcome telemetry measures (`ignored_low_confidence` in `scrape-review-outcomes.py`).

Agents: treat this as expected behavior on every PR you open here, asked for or not. Use the **`/address-review`** skill (`.claude/commands/address-review/SKILL.md`) — offer to watch for the review when the PR goes ready for review, walk **every** finding with the user when it lands, and say so plainly (once, then drop it) when a merge would leave items undecided. `python3 .claude/commands/docs-review/scripts/review-worklist.py --pr <N> --state .review-worklist-<N>.json --require-clean` is the machine answer to "is anything still open?"

**The v3 surface (on repo-wide):** `REVIEW_V3_COMMENTS` is set for pulumi/docs, so every fresh review renders v3 cards; a PR reviewed before the flip keeps its legacy monolith until someone comments `/new-review`, since `/update-review` refreshes v2 in place by design. On v3 the monolithic pinned review becomes an author card (`<!-- CLAUDE_REVIEW_AUTHOR -->`, blocking findings with stable `F<n>` ids + a machine-read `REVIEW_STATE` disposition block) plus a reviewer brief (`<!-- CLAUDE_REVIEW_BRIEF -->`), with the verification trail on a linked evidence page and S3 as the system of record. Findings are answered by pushing a fix, replying `/update-review <reasoning>`, or, from the PR's author, `/update-review accept F<n> [F<n>…] [reason]` / `/update-review accept all [reason]` on the first line, which records those open findings as `accepted` with no model run (anything that doesn't match that shape exactly goes to the model; `/update-review approve` approves nothing and gets a one-line explainer); the **Sentinel** commit status is the review gate (review current at head · findings answered · a staging deploy for changes to the deploy itself, per `.github/review-routing.yml`'s `staging_evidence.paths`), with one informational `Sentinel / <gate>` status per gate and `review:waived` as the logged break-glass. Who may approve and merge is GitHub branch protection's call (anyone with write access, Eon included); every PR still routes to a team, which is who gets asked. Agent reviewers follow [`REVIEW.md`](REVIEW.md) before approving. Deterministic machinery lives in `scripts/review-v3/` (see its README) and is covered by `make test-review-pipeline`.

**Review mode vs fix mode.** The pre-step artifacts are shaped for *a human reading a comment*, and a consumer that applies edits instead of posting them needs different settings. `vale-findings-filter.py` is the live example: by default it caps findings at 10 per file / 50 total and de-duplicates advisory findings per `(category, message)`, all so the pinned review stays readable. Those are a comment budget, not an analysis budget. A lane that fixes rather than flags must pass `--fix-mode` (today: `content-review-article.yml`, both the content-review and glow-up lanes) or it silently clears the first ten findings and leaves the rest to resurface as churn on the next review. The dedup fails a fixer the same way: a rule whose message names a *shape* rather than a term (`Pulumi.NarrativeWe` — one message for every "we will" in the file) collapses to one line and hides the other occurrences. If you add a consumer that applies findings, check every artifact it reads for the same distinction before assuming the defaults fit.

**Only the glow-up lane may iterate to a fixpoint.** A Vale fix can create a Vale finding: the rules are independent, so a phrase one rule pushes you toward can be a phrase another rule flags, and a single pass then ships a page the next review immediately re-flags. (The known instance — `write-good.TooWordy` steering "a number of" into `write-good.Weasel`'s "several" — is fixed at the source: `Weasel`'s quantifier tokens were removed. The loop stays, because nothing stops the next such pair, and it surfaces non-convergence instead of shipping it.) The glow-up lane re-runs Vale after applying (bounded at 3 rounds; see that skill), because `verify-glowup-scope.py` bounds a rehab by path, size, and protected frontmatter. The fix lane must not: `verify-fix-scope.py` draws its allowed ranges from the immutable pre-model `review-snapshot` and matches **pre-fix** line numbers, so a fix traceable only to a later round reads as an out-of-scope edit and fails the publish gate.

For the full mechanics — refresh-pattern details, short-circuit thresholds, classifier internals — see `CONTRIBUTING.md` §AI-assisted contributions.

---

## WorkPrentice

**Applies only to WorkPrentice** — the `workprentice` GitHub App (`workprentice[bot]` / `app/workprentice`), an autonomous agent identity. Every other agent: skip this section, it isn't about you.

WorkPrentice: read `WORKPRENTICE.md` in the repo root and follow it before opening a PR here. It's additive to this file, not a replacement.
