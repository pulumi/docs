# Pulumi Docs: Build and Deployment Guide

This document provides comprehensive documentation of the entire build, test, deployment, and infrastructure system for the Pulumi documentation site.

## Table of Contents

1. [Overview](#overview)
2. [Architecture Overview](#architecture-overview)
3. [Local Development](#local-development)
4. [Build System](#build-system)
5. [GitHub Actions Workflows](#github-actions-workflows)
6. [Deployment Infrastructure](#deployment-infrastructure)
7. [Testing Strategy](#testing-strategy)
8. [Environment Management](#environment-management)
9. [Troubleshooting](#troubleshooting)
10. [Infrastructure Change Review](#infrastructure-change-review)
11. [Maintenance Tasks](#maintenance-tasks)
12. [Reference](#reference)

---

## Overview

### Purpose

This guide serves as the definitive reference for understanding and working with the Pulumi documentation site's build and deployment infrastructure. Whether you're a developer making changes, an operations engineer troubleshooting deployments, or a contributor adding content, this document will help you understand the complete lifecycle from source to production.

### Quick Reference

Common commands for daily development:

```bash
# Initial setup
make ensure                # Install all dependencies

# Local development
make serve                 # Start local server at http://localhost:1313
make serve-all            # Serve with asset rebuilding (webpack watch)

# Building
make build                # Full production build
make build-assets         # Build CSS/JS assets only

# Quality checks
make lint                 # Run linting checks
make format               # Format code with Prettier
make test                 # Run example program tests

# Cleanup
make clean                # Remove build artifacts and dependencies
```

### Key Concepts

- **Hugo**: Static site generator that transforms markdown content into HTML
- **Atomic Deployments**: Each deployment creates a new S3 bucket, enabling instant rollbacks
- **Bundle IDs**: Unique identifiers (git SHA or PR number) for cache busting assets
- **Ephemeral Buckets**: Temporary S3 buckets created for PR previews
- **CloudFront**: CDN that serves the production site globally
- **Pulumi ESC**: Environment, Secrets, and Config service for credential management
- **OIDC**: OpenID Connect authentication for AWS (no static credentials)

### Prerequisites

**Required Tools:**

- Node.js 24.x
- Hugo, extended edition (version pinned in `mise.toml`)
- Yarn 4 (committed under `.yarn/releases`; any Yarn on `PATH`, including the 1.22 that mise and the runners install, hands off to it)
- Go 1.26.x (for documentation generation)
- Python 3.12 (for testing workflows) and 3.13 (for SDK documentation generation)
- Pulumi CLI (for infrastructure deployments)

**Optional Tools:**

- AWS CLI (for debugging deployments)
- GitHub CLI (`gh`) (for PR operations)
- Docker (for dev container)

---

## Architecture Overview

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    Content Authors                               │
│                 (Markdown, Code Examples)                        │
└──────────────────────┬──────────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────────┐
│                   GitHub Repository                              │
│        (docs, blog, examples, static assets)                     │
└──────────────────────┬──────────────────────────────────────────┘
                       │
       ┌───────────────┴───────────────┐
       │                               │
       ▼                               ▼
┌──────────────┐              ┌──────────────┐
│  PR Build    │              │Master Build  │
│  (Testing)   │              │(Production)  │
└──────┬───────┘              └──────┬───────┘
       │                              │
       ▼                              ▼
┌──────────────────────────────────────────────────────────────┐
│                     Build Pipeline                            │
│  1. Asset Compilation (Webpack, Tailwind CSS)                │
│  2. Documentation Generation (TypeDoc, Sphinx, CLI)          │
│  3. Hugo Build (Markdown → HTML)                             │
│  4. CSS Minification (cssnano)                               │
│  5. Search Index Generation (Algolia)                        │
└──────────────────┬───────────────────────────────────────────┘
                   │
       ┌───────────┴────────────┐
       │                        │
       ▼                        ▼
┌──────────────┐        ┌──────────────┐
│  S3 Preview  │        │ S3 Production│
│    Bucket    │        │    Bucket    │
│(PR-specific) │        │ (versioned)  │
└──────────────┘        └──────┬───────┘
                               │
                               ▼
                       ┌───────────────┐
                       │  CloudFront   │
                       │  Distribution │
                       │ +Lambda@Edge  │
                       └───────┬───────┘
                               │
                               ▼
                       ┌───────────────┐
                       │  www.pulumi   │
                       │     .com      │
                       └───────────────┘
```

### Component Relationships

**Build System:**

- **Hugo**: Transforms content/ markdown into static HTML
- **Webpack**: Bundles TypeScript and CSS from theme/
- **TypeDoc**: Generates Node.js SDK documentation
- **Sphinx**: Generates Python SDK documentation
- **Pulumi CLI**: Generates CLI reference documentation

**Deployment Infrastructure:**

- **S3**: Origin buckets for static content
- **CloudFront**: Global CDN with caching
- **Lambda@Edge**: Request routing and redirects
- **Route53**: DNS management
- **Pulumi**: Infrastructure as Code for deployment

**CI/CD:**

- **GitHub Actions**: 63 workflows for build, test, review, deploy, and content upkeep
- **Pulumi ESC**: Secrets and environment management
- **OIDC**: Secure AWS authentication without static keys

### Data Flow

```
Source Files → Asset Compilation → Hugo Build → Optimization → S3 Sync → CloudFront → Users
     │              │                   │            │            │
     │              │                   │            │            └─ Cache invalidation
     │              │                   │            └─ CSS minification, search indexing
     │              │                   └─ HTML generation, shortcode processing
     │              └─ JS bundling, CSS compilation
     └─ Markdown, images, code examples
```

### Multi-Repository Integration

The docs site integrates with several other Pulumi repositories:

- **pulumi/registry**: Package registry UI (external repository, served via CloudFront origin routing at /registry path)
- **pulumi/answers**: AI answers feature (embedded at /answers)
- **pulumi/guides**: Interactive guides (embedded at /guides)

These are integrated via CloudFront origin routing and Pulumi stack references.

> **Note:** The registry is NOT part of the Hugo build. Only content/registry.md exists locally as a landing page. The actual registry application runs from a separate repository and is integrated via CloudFront origin routing.

---

## Local Development

### Environment Setup

#### Dev Container (Recommended)

The repository includes a dev container configuration with all required tools:

```bash
# Open in VS Code with Dev Containers extension
code .
# Select "Reopen in Container"
```

#### Manual Installation

**Install Required Tools:**

This project uses [mise](https://mise.jdx.dev/installing-mise.html) to manage tool versions for local development. Install mise first, then run the following to install all mise-managed tools (see `mise.toml`):

```bash
mise install

# Hugo: installed by `mise install` above. Without mise, install the extended
# edition of the version `scripts/hugo-version.sh` prints (pinned in mise.toml)
# from https://github.com/gohugoio/hugo/releases

# Pulumi CLI
curl -fsSL https://get.pulumi.com | sh

# Python 3.13+
# macOS:
brew install python@3.13
# Linux: Use your package manager
```

**Install Dependencies:**

```bash
make ensure
```

This will:

1. Run `clean.sh` to remove old artifacts
2. Install Node.js dependencies for root, theme, theme/stencil, and infrastructure
3. Build theme assets with webpack
4. Warn about expected TypeDoc peer dependency warnings (these are safe to ignore)

### Common Development Tasks

#### Starting the Local Server

```bash
# Basic dev server (fast, uses built assets)
make serve

# Dev server with asset rebuilding (watches for CSS/JS changes)
make serve-all

# Serve the built site (test production build locally)
make serve-static
```

The site will be available at <http://localhost:1313>.

> **Note:** The dev server uses `--buildDrafts` and `--buildFuture` flags, showing content not visible in production.

> **Note:** Hugo's dev server (`make serve`, `make serve-all`) only serves content from `content/` and `static/`. It does **not** serve `static-prebuilt/`, which is where the auto-generated SDK reference docs live. As a result, any link under `/docs/reference/pkg/{nodejs,python,dotnet,java}/...` will 404 in dev mode. To preview SDK reference pages locally, run `make build` (which copies `static-prebuilt/` into `public/` via `make copy_static_prebuilt`) and then `make serve-static`.

#### Building the Site

```bash
# Full production build
make build

# This runs:
# 1. make build-assets (webpack compilation)
# 2. build-site.sh (Hugo build + optimization)
```

Output directory: `public/`

#### Generating Documentation

In normal operation, SDK and CLI reference docs are regenerated automatically by the per-surface GitHub Actions workflows whenever an upstream source repo cuts a release. See the [Generating SDK and CLI documentation](README.md#generating-sdk-and-cli-documentation) section of the README for the full table of workflows and output paths.

To regenerate locally (e.g. when modifying a generator script):

```bash
# TypeScript SDK (pulumi package)
NOBUILD=true PKGS=pulumi ./scripts/run_typedoc.sh

# Python SDK — one package per invocation
PACKAGE=pulumi          ./scripts/generate_python_docs.sh
PACKAGE=pulumi_policy   ./scripts/generate_python_docs.sh
PACKAGE=pulumi_esc_sdk  ./scripts/generate_python_docs.sh
PACKAGE=pulumi_cloud_sdk ./scripts/generate_python_docs.sh

# Pulumi CLI reference (uses the currently-installed `pulumi` binary)
PULUMI_EXPERIMENTAL=true pulumi gen-markdown ./content/docs/iac/cli/commands
```

Generated docs go to `static-prebuilt/docs/reference/pkg/` (SDK) and `content/docs/{iac,esc}/cli/commands/` (CLI).

#### Linting and Formatting

```bash
# Run linting checks
make lint

# Auto-format code
make format

# Check for broken links
make check_links
```

#### Creating New Content

```bash
# New blog post
make new-blog-post

# New tutorial
make new-tutorial

# New example program
make new-example-program
```

### Directory Structure

```
./
├── content/              # All content (docs, blog, etc.)
│   ├── docs/            # Documentation
│   ├── blog/            # Blog posts
│   ├── registry.md      # Registry landing page (redirect)
│   └── ...
├── layouts/             # Hugo templates
├── data/                # YAML data files (menu sections, etc.)
├── theme/               # CSS/JS source code
│   ├── src/             # TypeScript and Sass source
│   ├── stencil/         # Web components
│   └── package.json     # Theme dependencies
├── assets/              # Compiled assets (generated)
│   ├── js/              # Compiled JavaScript
│   └── css/             # Compiled CSS
├── static/              # Static files (copied as-is)
├── static-prebuilt/     # Generated SDK documentation
│   └── docs/reference/pkg/
├── public/              # Final built site (generated)
├── scripts/             # Build and deployment scripts
├── infrastructure/      # Pulumi IaC for deployment
├── config/              # Hugo configuration
│   ├── _default/        # Base configuration
│   └── production/      # Production overrides
├── .github/workflows/   # GitHub Actions (63 workflows)
├── Makefile             # Build targets
└── BUILD-AND-DEPLOY.md  # This document
```

---

## Build System

### Makefile Targets

#### Core Build Targets

| Target | Description | Dependencies |
|--------|-------------|--------------|
| `default` / `all` | Runs complete build | banner, generate, build |
| `build` | Full site build | build-assets, build-site.sh |
| `build-assets` | Compile theme JS/CSS | yarn build in theme/ |
| `generate` | Generate SDK/CLI docs | TypeDoc, Sphinx, pulumi CLI |
| `serve` | Local dev server (port 1313) | serve.sh |
| `serve-all` | Dev server + asset watch | serve.sh + webpack watch |
| `serve-static` | Serve built public/ dir | http-server on port 8080 |

#### Setup & Cleanup

| Target | Description |
|--------|-------------|
| `ensure` | Install all dependencies |
| `clean` | Remove node_modules, public/, resources/ |
| `update-repos` | Sync external Pulumi repositories |

#### Testing & Validation

| Target | Description |
|--------|-------------|
| `lint` | Run markdown linting and Prettier checks |
| `format` | Auto-format with Prettier |
| `test` / `test-programs` | Run example program tests (preview mode) |
| `test-review-pipeline` | Run the review pipelines' own test suites (pytest + standalone harnesses + every `--self-test`) |
| `check_links` | Validate all links in production site |
| `check_search_urls` | Validate search index URLs |

#### CI/CD Targets

| Target | Description | Used By |
|--------|-------------|---------|
| `ci_push` | Production deployment workflow | build-and-deploy.yml |
| `ci_pull_request_build` | PR build, with no credentials | pull-request.yml |
| `ci_pull_request` | PR preview deploy, from the built `public/` | pull-request.yml |
| `ci_pull_request_closed` | Cleanup PR resources | pr-closed.yml |
| `ci_bucket_cleanup` | Remove old S3 buckets | bucket-cleanup.yml |
| `ci_update_search_index` | Update Algolia search | update-search-index.yml |

#### Content Creation

| Target | Description |
|--------|-------------|
| `new-blog-post` | Create new blog post |
| `new-tutorial` | Create new tutorial |
| `new-template` | Create new template |
| `new-example-program` | Create new example program |

### Build Scripts

All scripts are located in `scripts/`.

#### build-site.sh - Main Build Orchestrator

The primary build script that orchestrates the entire build process.

**What it does:**

1. Sets environment variables for bundle IDs:

   ```bash
   ASSET_BUNDLE_ID=${git-sha-short or pr-{num}-{sha}}
   CSS_BUNDLE_ID=${ASSET_BUNDLE_ID}
   ```

2. Exports asset paths for Hugo templates:

   ```bash
   REL_CSS_BUNDLE=/css/styles.${ASSET_BUNDLE_ID}.css
   REL_JS_BUNDLE=/js/bundle.min.${ASSET_BUNDLE_ID}.js
   ```

3. Copies prebuilt documentation:

   ```bash
   make copy_static_prebuilt
   ```

4. Runs Hugo build with optimization:

   ```bash
   hugo --minify --buildFuture --templateMetrics  # For preview/testing
   # Production omits --buildFuture
   ```

5. Generates search index data:

   ```bash
   node scripts/content/generate-docs-content.js
   ```

6. Minifies and optimizes CSS:

   ```bash
   yarn run minify-css
   ```

**Usage:**

```bash
# Production build
./scripts/build-site.sh

# Preview build (for PRs)
./scripts/build-site.sh preview
```

#### ensure.sh - Dependency Management

Installs and verifies all required dependencies.

**What it does:**

1. Checks for required tools:
   - Node.js 24.x
   - Hugo (the version pinned in `mise.toml`, read via `scripts/hugo-version.sh`)
   - Yarn 4

2. Installs dependencies for:
   - Root package.json
   - infrastructure/package.json
   - theme/package.json
   - theme/stencil/package.json

3. Warns about expected TypeDoc peer dependency conflicts (safe to ignore)

**Usage:**

```bash
make ensure
# or
./scripts/ensure.sh
```

#### serve.sh - Development Server

Starts the Hugo development server with live reload.

**What it does:**

1. Sets `ASSET_BUNDLE_ID` for development
2. Runs Hugo with:
   - `--renderToMemory`: No disk writes
   - `--buildDrafts`: Show draft content
   - `--buildFuture`: Show future-dated content (can be disabled with `BUILD_FUTURE=false`)
   - Fast render is **on by default**; set `DISABLE_FAST_RENDER=true` to pass `--disableFastRender` (re-renders the full site on every change — slower, but accurate for list pages, menus, and the search index)
3. Connects to tf2pulumi conversion service
4. Uses Hugo's default binding (localhost:1313)

**Usage:**

```bash
make serve
# or
./scripts/serve.sh
```

#### ci-push.sh - Production Deployment

Complete production deployment pipeline.

**Steps:**

1. Build site: `./scripts/build-site.sh`
2. Sync to S3: `./scripts/sync-and-test-bucket.sh update`
3. Generate search index
4. Wait for in-progress operations: `node await-in-progress.js` (records the time spent waiting in `.build-queue-wait-seconds`, which `scripts/ci-build-duration-alert.sh` subtracts so a queued run isn't reported as a slow build)
5. Pulumi infrastructure update: `./scripts/run-pulumi.sh`
6. Generate S3 redirects: `./scripts/make-s3-redirects.sh`

**Usage:**

```bash
make ci_push
# or
./scripts/ci-push.sh
```

#### ci-pull-request.sh - PR Preview Deployment

Publishes a PR preview from the site `make ci_pull_request_build` built into `public/`. It runs in pull-request.yml's `deploy` job, the only PR job that holds the AWS role and the Pulumi access token.

**Steps:**

1. Log in and select the stack: `./scripts/ci-login.sh`
1. Sync to the preview bucket: `./scripts/sync-and-test-bucket.sh preview` (browser tests skipped; the `test` job runs them)
1. Upload `public/search-index.json` to the bucket
1. Pulumi preview (non-destructive): `./scripts/run-pulumi.sh preview`
1. Generate S3 redirects

Lighthouse runs later, in the `test` job, through `scripts/ci-pull-request-lighthouse.sh`, which runs `scripts/run-lighthouse-pr.sh` with `LIGHTHOUSE_COMMENT_FILE` set so it writes the report instead of posting it.

**Usage:**

```bash
make ci_pull_request_build
make ci_pull_request
```

#### sync-and-test-bucket.sh - S3 Deployment & Validation

Creates S3 bucket, syncs content, and validates deployment.

**What it does:**

1. **Creates S3 bucket** with atomic naming:

   ```
   www-{environment}-pulumi-docs-origin-{build-id}
   ```

   For deploy-path builds (`update`; i.e. pushes to `master` and the scheduled/manual
   rebuilds in `build-and-deploy.yml`), `{build-id}` also carries a short per-run token, so
   two runs at the same commit -- most commonly a scheduled rebuild with no intervening
   push -- never compute the same bucket name. Without that, a name collision hits the
   swallowed `BucketAlreadyOwnedByYou` error a few lines down and the script proceeds to
   sync in place against a bucket that may already be serving the live site. PR preview
   builds (`preview`) intentionally keep the deterministic, non-uniquified name, since
   `build-site.sh` bakes it into the preview site's absolute `HUGO_BASEURL` at build time
   and the same PR needs to keep reusing that bucket across pushes. See `deploy_bucket_name()`
   and `build_identifier()` in `scripts/common.sh` for the exact logic.

2. **Configures bucket**:
   - Website hosting (index.html, 404.html)
   - Public access (ACL enabled)
   - CORS configuration

3. **Syncs content** using `s5cmd` for parallel uploads:

   ```bash
   s5cmd sync public/ s3://{bucket}/
   ```

   CI/CD workflows install `s5cmd` v2.3.0 for significantly faster S3 uploads compared to `aws s3 sync`.

4. **Validates deployment**:
   - Checks for at least 1000 index.html files
   - Verifies bucket accessibility

5. **Generates metadata**:

   ```json
   {
     "bucket": "bucket-name",
     "commit": "git-sha"
   }
   ```

6. **Translates Hugo redirects** to S3 format

**Usage:**

```bash
# Production update
./scripts/sync-and-test-bucket.sh update

# PR preview
./scripts/sync-and-test-bucket.sh preview
```

### Asset Pipeline

The asset pipeline transforms source files into optimized bundles for production.

#### Webpack Configuration

Location: `theme/webpack.config.js`

**Entry Points:**

```javascript
{
  bundle: './src/ts/main.ts',        // Main site JavaScript
  marketing: './src/ts/marketing.ts', // Marketing pages
  algolia: './src/ts/algolia-entry.ts', // Search (Algolia)
  'consent-manager': './src/ts/consent-manager/index.ts', // Cookie consent (vanilla TS)
  'header-nav': './src/ts/header-nav.ts', // Site header navigation
}
```

**Output:**

Entry bundles use content hashing for cache busting: `[name].[contenthash:8].js`.
Async chunks use a similar pattern: `chunk-[contenthash:8].js`.

```
static/js/bundle.<hash>.js
static/js/marketing.<hash>.js
static/js/algolia.<hash>.js
static/js/consent-manager.<hash>.js
static/js/header-nav.<hash>.js
static/js/chunk-<hash>.js
assets/css/bundle.css
assets/css/marketing.css
```

A manifest is written to `data/js_manifest.json` mapping entry names to hashed filenames so Hugo can emit the correct `<script>` tags.

**Loaders:**

- TypeScript: `ts-loader`
- Sass: `sass-loader` → `css-loader`
- PostCSS: @tailwindcss/postcss (Tailwind v4), Autoprefixer

**Plugins:**

- `MiniCssExtractPlugin`: Extract CSS to separate files
- `LimitChunkCountPlugin`: Keep each entry point as a single chunk
- `WebpackShellPluginNext`: Runs Stencil build before webpack
- Custom `JsManifestPlugin`: Writes `data/js_manifest.json` after each build

#### CSS Processing

Multi-stage CSS optimization pipeline:

1. **Tailwind CSS v4 Compilation**
   - Entry points: `theme/src/scss/main.scss` (docs) and `theme/src/scss/_marketing.scss` (marketing pages)
   - Uses `@import "tailwindcss"` (v4 CSS-first config) instead of `@tailwind` directives
   - Theme tokens (colors, fonts, breakpoints) defined via `@theme {}` blocks in CSS
   - Content sources specified via `@source` directives (replaces JS `content` array)
   - Responsive breakpoints use `@include screen-*` SCSS mixins (which emit `@media screen(...)`, replacing the removed `@screen` directive)
   - PostCSS plugin: `@tailwindcss/postcss` (replaces the old `tailwindcss` PostCSS plugin)

2. **PostCSS Processing**
   - Autoprefixer for browser compatibility
   - Custom PostCSS plugins

3. **Unused-class purging** is handled by Tailwind v4 itself via `@source`
   directives in `theme/src/scss/main.scss` and `_marketing.scss` — Tailwind only
   emits utilities it finds in the scanned files. PurgeCSS used to run as a
   second pass but was removed: it is incompatible with Tailwind v4's nested-CSS
   variant output (`.foo { &:hover { ... } }`) and silently dropped every
   `hover:`, `focus:`, `focus-visible:`, `space-y-*`, and `data-[...]`
   arbitrary-variant rule.

4. **CSSNano Minification** (Production Only, via `scripts/minify-css.js`)
   - Removes whitespace and comments
   - Optimizes declarations
   - Merges rules

**Script:** `scripts/minify-css.js`

**Output:**

```
public/css/bundle.{CSS_BUNDLE_ID}.css
public/css/marketing.{CSS_BUNDLE_ID}.css
```

#### JavaScript Bundling

**Dependencies:**

- jQuery (provided globally)
- Stencil web components (separate build)
- Custom TypeScript modules

**Output:**

```
public/js/bundle.min.{ASSET_BUNDLE_ID}.js
public/js/marketing.min.{ASSET_BUNDLE_ID}.js
```

#### Asset Bundle IDs

Assets are versioned with bundle IDs for cache busting:

**Format:**

- Production: `{git-sha-short}` (e.g., `a1b2c3d`)
- PR Preview: `pr-{number}-{git-sha-short}` (e.g., `pr-123-a1b2c3d`)

**Environment Variables:**

```bash
ASSET_BUNDLE_ID=a1b2c3d
CSS_BUNDLE_ID=a1b2c3d
REL_CSS_BUNDLE=/css/styles.a1b2c3d.css
REL_JS_BUNDLE=/js/bundle.min.a1b2c3d.js
```

**Hugo Integration:**

Templates access bundle paths via:

```go-html-template
{{ getenv "REL_CSS_BUNDLE" }}
{{ getenv "REL_JS_BUNDLE" }}
```

This ensures every deployment has unique asset URLs, preventing cache issues.

#### Icon Sprite Pipeline

The site uses a single fingerprinted SVG sprite for all UI icons (Phosphor, custom Figma-exported, and brand logos). The sprite and all per-icon source SVGs are **build artifacts** — they are generated by `make ensure` and are not committed to the repo.

**Generated, gitignored paths:**

```
assets/icons/phosphor/        # Synced from @phosphor-icons/core (regular, bold, fill, duotone)
assets/icons/brand/           # Synced from simple-icons + svglogos.dev fallbacks
assets/icons/sprite.svg       # Combined sprite, fingerprinted on Hugo publish
assets/icons/sprite-manifest.json
assets/icons/custom/_inbox/   # Staging dir for raw Figma exports (not the normalized output)
```

The normalized custom icons under `assets/icons/custom/*.svg` ARE committed (they are the canonical source for the custom set); only the `_inbox/` staging dir is ignored.

**Build steps** (run as part of `make ensure`, in this order):

1. `node scripts/sync-icons.js` — copies Phosphor weights into `assets/icons/phosphor/` and downloads brand logos into `assets/icons/brand/`.
2. `node scripts/normalize-custom-icons.js` — converts Figma exports under `assets/icons/custom/_inbox/<FolderName>/Format=Outline, Weight=<X>.svg` into normalized files under `assets/icons/custom/<slug>{,-bold,-duotone}.svg` (strips fixed dimensions, sets `fill="currentColor"`, preserves duotone opacity).
3. `node scripts/build-icon-sprite.js` — tokenizes `layouts/`, `content/`, `data/`, and `archetypes/` to determine which icons are referenced, then writes a single `assets/icons/sprite.svg` containing the matching `<symbol>` elements plus `assets/icons/sprite-manifest.json`. Symbol IDs follow a fixed scheme: `p-{name}-{weight}` (Phosphor), `c-{name}-{weight}` (custom), `b-{name}` (brand).

Templates render icons through the `icon.html` partial, which emits `<svg><use href="/icons/sprite.<hash>.svg#<id>"/></svg>`.

**Reviewer notes:**

- If you see `assets/icons/phosphor/`, `assets/icons/brand/`, `assets/icons/sprite.svg`, or `assets/icons/sprite-manifest.json` in a diff, something is wrong — these are gitignored. Re-run `make ensure` locally to regenerate.
- A missing icon at runtime usually means `build-icon-sprite.js` didn't see the icon name in the source tree. Check that the name is referenced literally (the tokenizer doesn't follow variables).

**Adding a new icon:**

- *Phosphor or brand icon already in the source libraries*: just reference it in a template/partial via `{{ partial "icon.html" (dict "name" "<name>") }}` (or `"brand/<name>"`) and re-run `make ensure`. The sprite builder will pick it up.
- *New brand logo not in `simple-icons`*: add an entry to the `BRAND_ICONS` allowlist in `scripts/sync-icons.js` with a `svglogosUrl` fallback.
- *New custom (Figma) icon*: drop the Figma-exported folder into `assets/icons/custom/_inbox/<FolderName>/`, add a `FolderName → slug` entry to `ICON_MAP` in `scripts/normalize-custom-icons.js`, and run `make ensure`. Commit the resulting normalized files under `assets/icons/custom/`.

### Hugo Build Process

#### Configuration Files

**Base Configuration:** `config/_default/config.yml`

Key settings:

```yaml
baseURL: https://www.pulumi.com/
timeout: 300000ms  # 300 seconds
enableGitInfo: true
enableRobotsTXT: true

markup:
  goldmark:
    renderer:
      unsafe: true  # Allow HTML in markdown
```

**Production Overrides:** `config/production/config.yml`

```yaml
baseURL: https://www.pulumi.com/
```

#### Environment-Specific Builds

**Development:**

```bash
hugo server --buildDrafts --buildFuture --renderToMemory
```

**Production:**

```bash
hugo --minify --templateMetrics  # Note: --buildFuture is omitted in production
```

**Preview (PRs):**

```bash
hugo --minify --buildFuture --baseURL={preview-url}
```

#### Template Execution

Hugo processes 46+ content directories:

- `/content/docs/` → Documentation
- `/content/blog/` → Blog posts

> **Note:** content/registry.md is a single landing page file, not a content directory. The full registry application is served from the separate pulumi/registry repository via CloudFront origin routing. The homepage (`/`), `/dev` (tutorials, templates, community examples, glossary), `/customers` (the customer board and case studies), `/product` (the product overview and every remaining product page), and the `/enterprise`, `/pulumi-for-startups`, `/extend-trial`, `/confirmation`, and `/gads/infrastructure-as-code` landing pages, the `/try/` Google Ads landing pages, the `/subscribe` newsletter page, the `/agent-start` page and its `/onboard.md` prompt, the `/love` quote wall (the old `/testimonials/` URL redirects there), `/releases` (the releases list, changelog, and RSS/JSON feeds), `/whitepapers` (the whitepapers index and each paper, including the Pulumi Cloud security whitepaper), the `/state-of-agentic-infrastructure` survey report, the `/neo-force` game, the `/professional-services` page (the old `/proserv/` URLs redirect there), the `/about`, `/careers`, and `/newsroom` company pages (the old `/about/newsroom/` and `/awards/` URLs redirect there), the `/contact`, `/request-a-demo`, and `/security` pages, the `/support/new/` support request form (it still posts to this repo's `/api/support` Lambda), the `/aws`, `/azure`, `/gcp`, `/partners`, `/kubernetes`, `/terraform`, `/automation`, and `/solutions` pages (the old `/cloudnative/` and retired `/solutions/` sub-page URLs redirect there), the `/why-pulumi` page, and the `/trademark`, `/acceptable-use`, `/terms-and-conditions`, `/privacy`, and `/professional-services-agreement` legal pages are served the same way, from pulumi/marketing-web. The two product pages with no marketing-web equivalent, `/product/github-actions` and `/product/packages`, were retired outright: marketing-web's CloudFront function 301s them to the docs guide and the registry that cover the same ground.

Templates are in `/layouts/` with various shortcodes for:

- Code examples
- Videos and images
- API references
- UI components

Many shortcodes have paired `.html` and `.markdown.md` versions — the HTML version renders for web browsers, and the markdown version produces clean markdown for content negotiation output.

**Navigation menu:** The docs left-nav menu sections are data-driven via `data/docs_menu_sections.yml`. The menu partial (`layouts/partials/docs/menu.html`) iterates over this data file rather than using hardcoded section names. The LLM sitemap JSON (`layouts/partials/llm-sitemap-walk.json`) also uses this data to generate a hierarchical navigation index.

#### Content Generation

Hugo generates:

- HTML pages from markdown
- RSS feeds
- Sitemap.xml
- robots.txt
- Meta-refresh redirect pages (from aliases)
- Markdown output (`.md`) for `/docs/` pages, the homepage, `/what-is/`, and `/product/` (for content negotiation)
- LLM sitemap JSON (`llmsitemap`) — hierarchical JSON index of docs navigation, served at `/docs/llm-sitemap.json`
- LLM index (`llms`) — curated text overview at `/llms.txt` for AI agents

**Markdown output format:** Hugo generates clean markdown versions of documentation pages alongside HTML. These are served via CloudFront content negotiation when clients send `Accept: text/markdown`. The conversion is handled by an 8-phase pipeline in `layouts/partials/docs/markdown-pipeline.md` that converts rendered HTML back to markdown (Chroma → fenced code blocks, HTML tags → markdown syntax, choosable options → chooser comment blocks, etc.).

The same negotiation covers the marketing front door: the homepage, `/what-is/`, and `/product/` emit `index.md` artifacts (enabled via `outputs`/`cascade` front matter), served by a second viewer-request CloudFront Function on the default cache behavior (`marketing-markdown-negotiation` in `infrastructure/cloudfrontFunctions.ts`). That function rewrites only an allowlist of prefixes — a rewrite on a path with no `.md` artifact would 404, so extending coverage to a new section means BOTH enabling the `markdown` output for that section AND adding its prefix to the function. Pages with a frontmatter `sections:` array render markdown via `layouts/partials/markdown/sections.md`, a type-agnostic walker over the sections' textual fields.

**Layout files:**

- `layouts/docs/single.md` — Markdown output for single pages
- `layouts/docs/list.md` — Markdown output for list pages
- `layouts/index.md` — Markdown output for the homepage
- `layouts/_default/single.md`, `layouts/_default/list.md` — generic markdown fallbacks for markdown-enabled sections whose pages use bespoke layouts
- `layouts/docs/list.llmsitemap.json` — Hierarchical JSON sitemap
- `layouts/index.llms.txt` — Curated text overview at `/llms.txt`

**Output formats** are defined in `config/_default/config.yml` under `outputFormats` and `outputs`.

#### Context7 Discoverability Files

[Context7](https://context7.com/) indexes our content for AI coding assistants. Each indexed surface has its own `context7.json` pointing at the corresponding Context7 project. Three copies live in this repo — each served at a different URL because Context7 looks for the file at a specific path per indexed site:

- `context7.json` (repo root) — served on GitHub at `github.com/pulumi/docs/blob/master/context7.json`. Indexes this repository itself.
- `static/context7.json` — published at `https://www.pulumi.com/context7.json`. Points Context7 at the `llms.txt` project that covers the marketing site and `/llms.txt` index.
- `static/docs/context7.json` — published at `https://www.pulumi.com/docs/context7.json`. Points Context7 at the docs-site project (`context7.com/websites/pulumi`).

All three share the same public key and are safe to commit. If the key or project URLs need to rotate, update all three together. Current maintainer for all Context7 onboarding: `csoper@pulumi.com`.

#### Minification

With `--minify` flag, Hugo minifies:

- HTML (remove whitespace, comments)
- CSS (via external process)
- JS (via external process)
- JSON
- XML (sitemap, RSS)

### Generated Documentation

The docs site includes auto-generated API reference documentation from multiple sources.

#### TypeDoc - Node.js API Documentation

**Script:** `scripts/run_typedoc.sh`

**Packages Generated:**

1. **pulumi** - Core Pulumi SDK
   - Source: pulumi/pulumi repository
   - Output: `static-prebuilt/docs/reference/pkg/nodejs/pulumi/`

2. **policy** - Pulumi Policy SDK
   - Source: pulumi/pulumi-policy repository
   - Output: `static-prebuilt/docs/reference/pkg/nodejs/pulumi/policy/`

3. **esc-sdk** - ESC SDK
   - Source: pulumi/esc-sdk repository
   - Output: `static-prebuilt/docs/reference/pkg/nodejs/pulumi/esc-sdk/`

4. **cloud-sdk** - Pulumi Cloud SDK
   - Source: pulumi/pulumi-cloud-sdk repository (`nodejs/`)
   - Output: `static-prebuilt/docs/reference/pkg/nodejs/pulumi/cloud-sdk/`

**Configuration:**

- TypeDoc version: 0.28.15
- Plugin: `typedoc-plugin-script-inject` for custom scripting
- Format: HTML

**Usage:**

```bash
# Generate the pulumi TypeScript SDK docs (this is what the workflow runs)
NOBUILD=true PKGS=pulumi ./scripts/run_typedoc.sh
```

Or trigger the workflow directly:

```bash
gh workflow run pulumi-sdk-typescript-docs.yml --repo pulumi/docs --ref master -f version=<pulumi-version>
```

#### Sphinx - Python API Documentation

**Script:** `scripts/generate_python_docs.sh`

**Packages Generated (one per invocation, via `PACKAGE` env var):**

- `pulumi` (Pulumi SDK)
- `pulumi_policy` (Pulumi Policy SDK)
- `pulumi_esc_sdk` (Pulumi ESC SDK)
- `pulumi_cloud_sdk` (Pulumi Cloud SDK)

Each package is built by a dedicated workflow that calls this script with the appropriate `PACKAGE` value. `pulumi_terraform` was previously built here but moved to the Pulumi Registry; see `scripts/redirects/pulumi-terraform-python-redirects.txt`.

**Configuration:**

- Sphinx theme: ReadTheDocs
- Format: dirhtml
- Output: `static-prebuilt/docs/reference/pkg/python/<PACKAGE>/`

**Usage:**

```bash
PACKAGE=pulumi          ./scripts/generate_python_docs.sh
PACKAGE=pulumi_policy   ./scripts/generate_python_docs.sh
PACKAGE=pulumi_esc_sdk  ./scripts/generate_python_docs.sh
PACKAGE=pulumi_cloud_sdk ./scripts/generate_python_docs.sh
```

Or trigger a workflow:

```bash
gh workflow run pulumi-sdk-python-docs.yml         --repo pulumi/docs --ref master -f version=<version>
gh workflow run pulumi-policy-sdk-python-docs.yml  --repo pulumi/docs --ref master -f version=<version>
gh workflow run pulumi-esc-sdk-python-docs.yml     --repo pulumi/docs --ref master -f version=<version>
gh workflow run pulumi-cloud-sdk-python-docs.yml   --repo pulumi/docs --ref master -f version=<version>
```

#### Pulumi CLI - Command Reference

**Command:** `pulumi gen-markdown`

Generates markdown documentation for all Pulumi CLI commands.

**Output:** `content/docs/iac/cli/commands/`

**Format:**

```
pulumi.md
pulumi-cancel.md
pulumi-config.md
pulumi-destroy.md
...
```

**Automation:**

Updated automatically via `pulumi-cli.yml` workflow when new CLI versions are released.

---

## GitHub Actions Workflows

The repository has 63 workflows in `.github/workflows/`. They fall into five families, plus two that only run on downstream mirrors such as `pulumi/docs-private`. This section describes each family, then lists every workflow, schedule, and switch. When this section and a workflow file disagree, the workflow file wins. Most workflows carry a detailed header comment explaining why they're built the way they are, so read that before changing one.

```mermaid
flowchart LR
  A1(["`Push to master`"])
  A2(["`PR opened or pushed`"])
  A3(["`PR comment or review`"])
  A4(["`Cron schedule`"])
  A5(["`Upstream repo releases`"])
  F1["`Ship (8)`"]
  F2["`PR checks and preview (10)`"]
  F3["`AI review and merge gate (11)`"]
  F4["`Content upkeep (10)`"]
  F5["`Generated reference docs (22)`"]
  O1[("`www.pulumi.com`")]
  O2[("`www.pulumi-test.io`")]
  O3[("`PR preview bucket`")]
  O5[("`PR labels, cards, Sentinel check`")]
  O4[("`Bot-authored PRs`")]
  O7[("`S3 ledgers and indexes`")]
  A1 --> F1
  A2 --> F2
  A2 --> F3
  A3 --> F3
  A4 --> F1
  A4 --> F4
  A4 --> F5
  A5 --> F5
  F1 --> O1
  F1 --> O2
  F2 --> O3
  F2 --> O2
  F3 --> O5
  F4 --> O4
  F4 --> O7
  F5 --> O4
```

Rounded boxes are triggers, rectangles are workflow families, and cylinders are what they change. Bot-authored PRs then re-enter as ordinary PRs and go through the same checks.

### Shared conventions

These apply across nearly every workflow. Follow them when you add or change one.

- **Secrets come from Pulumi ESC.** Workflows call `pulumi/esc-action@v3` with OIDC against the `github-secrets/pulumi-docs` environment (the `ESC_ACTION_*` env block at the bottom of each file). That yields `PULUMI_ACCESS_TOKEN`, `PULUMI_BOT_TOKEN`, `ALGOLIA_APP_ADMIN_KEY`, `SLACK_WEBHOOK_URL`, `SLACK_ACCESS_TOKEN`, and a few others. The one exception is `ANTHROPIC_API_KEY`, which the AI workflows read from repository secrets.
- **AWS uses OIDC.** `aws-actions/configure-aws-credentials` assumes the `ContinuousDelivery` role in the production (`388588623842`) or testing (`571684982431`) account. There are no static AWS keys. Stack names and the CDN URN come from the `production` and `testing` GitHub environments.
- **Push with `PULUMI_BOT_TOKEN` when downstream workflows must fire.** GitHub doesn't start workflows for events created with `GITHUB_TOKEN`. A merge, push, or PR made with it never triggers `build-and-deploy.yml`, the review pipeline, or anything else.
- **Model work runs unprivileged.** Any job that runs a model over untrusted content (PR diffs, fetched URLs, reviewed pages) holds no push token, AWS credentials, or production environment. A separate deterministic job validates the model's output and holds the credentials. See [Content upkeep automation](#content-upkeep-automation).
- **`pull_request_target` never checks out PR code.** Workflows on that trigger (`review-sentinel.yml`, `auto-approve-for-auto-merge.yml`) pin their checkout to the default branch and read the PR through the API as data. Author-controlled values reach shell steps through `env:`, never through `${{ }}` inside `run:`.
- **Switches are repository variables, and unset has to be handled explicitly.** An unset variable is null, and GitHub coerces a null-versus-string comparison to numbers (null and `'0'` both become 0), so a bare `vars.X != '0'` is *false* when `X` is unset: a switch meant to default on silently defaults off. Default-on switches compare `format('{0}', vars.X) != '0'`; default-off switches compare `vars.X == '1'`. See [Repository variables](#repository-variables).
- **Crons run on odd minutes.** GitHub silently drops scheduled runs under load, most often on the hour. See [Schedule](#schedule).
- **Failures go to Slack.** Most workflows end with a `notify` job that posts to `#docs-ops` (`#docs-ops-test` for the testing deploy) on failure.

### Life of a pull request

```mermaid
flowchart TD
  A["`Author opens PR`"] --> P["`pull-request.yml: unit tests, lint, build, preview bucket, Cypress`"]
  A --> X["`Path-filtered checks: example programs, review pipeline, support form, versioned docs`"]
  A --> DR{"`Draft?`"}
  DR -->|yes, until marked ready| WAIT["`No AI review yet`"]
  DR -->|no| T["`claude-triage.yml: labels, prose check, team request`"]
  WAIT -.->|ready_for_review| T
  T -->|workflow_run| R["`claude-code-review.yml: full review, cards pinned`"]
  A --> I{"`Touches infra paths?`"}
  I -->|yes| SD["`staging-deploy-auto.yml: deploy head to pulumi-test.io`"]
  SD --> SS["`staging-status.yml: commit status and Sentinel poke`"]
  R --> S["`review-sentinel.yml: the merge gate`"]
  SS --> S
  S --> H["`Approval from the routed team`"]
  H --> M["`Squash-merge to master`"]
  M --> BD["`build-and-deploy.yml to www.pulumi.com`"]
  M --> TD["`testing-build-and-deploy.yml to www.pulumi-test.io`"]
  M --> PC["`pr-closed.yml deletes preview buckets`"]
  BD -->|workflow_run, success| HC["`post-deployment-health-check.yml`"]
```

Pushes to an open PR rebuild the preview, mark the pinned review `review:stale`, and re-score the Sentinel.

### Production deployment

#### build-and-deploy.yml

**Purpose:** Build the site and publish it to production (<www.pulumi.com>).

**Triggers:**

- Push to `master`
- Scheduled: 11:17, 12:43, and 20:23 UTC (7:17 AM, 8:43 AM, and 4:23 PM Eastern during daylight saving time). The rebuilds publish future-dated content. The 12:43 run is a fallback in case GitHub drops the 11:17 one.
- Manual: `workflow_dispatch`, with an optional `allow_out_of_order_publish` input (see below). A `guard` job runs first and fails the run unless the dispatched ref's commit is already on `master`, so an unmerged branch can't reach the `production` environment. Dispatching at an older ref that's on `master` (the rollback below) still works. The guard only covers refs that carry it: a dispatch runs the workflow file from the dispatched ref, so a branch cut before the guard existed doesn't have it. The `production` environment has no deployment-branch rule to fall back on, and can't take a master-only one, because PR workflows such as `claude-code-review.yml` use that environment for their secrets.

**Environment:** Production (AWS account `388588623842`)

**Jobs:**

1. **buildSite**: checks out full history (blobless, so Hugo's `enableGitInfo` can read each file's last commit date), sets up Node 24, Go 1.26, Hugo (via `.github/actions/setup-hugo`), s5cmd, Vale, and the Pulumi CLI, restores the meta-image and Hugo resource caches, then runs `make ci_push`. Afterwards it alerts Slack if a successful build ran longer than 20 minutes (`scripts/ci-build-duration-alert.sh`, which subtracts time spent queued) and archives Cypress videos and `origin-bucket-metadata.json`.
1. **notify**: posts to `#docs-ops` on failure.

`make ci_push` runs `make ensure` and then `scripts/ci-push.sh`:

```mermaid
flowchart TD
  EN["`make ensure: clean, deps, icon sprite, OpenAPI spec, theme assets`"] --> BS["`build-site.sh: meta images, Hugo production build, SDK version selectors, docs JSON, CSS purge`"]
  BS --> SY["`sync-and-test-bucket.sh update: new bucket for this run, s5cmd sync, Cypress smoke tests, metadata file`"]
  SY --> RD["`make-s3-redirects.sh: write 301 objects into the new bucket`"]
  RD --> SI["`generate-search-index.sh updates Algolia`"]
  SI --> AW["`await-in-progress.js waits for earlier runs, up to 45 minutes`"]
  AW --> RP["`run-pulumi.sh update on www-production`"]
  RP --> OR{"`check-publish-ordering.js: has a newer run already published?`"}
  OR -->|yes| STOP["`Refuse to publish`"]
  OR -->|no| UP["`pulumi up points CloudFront at the new bucket; the site is live`"]
```

Key points:

- **A deploy never modifies the live bucket.** `sync-and-test-bucket.sh` creates a new origin bucket for every run (`deploy_bucket_name()` in `scripts/common.sh` adds a per-run token, so two runs at the same commit don't collide). `infrastructure/index.ts` reads the bucket name from `origin-bucket-metadata.json`, so `pulumi up` on `www-production` *is* the publish step.
- **Two guards keep deploys in order.** `scripts/await-in-progress.js` waits for runs with a lower run ID but gives up after 45 minutes. `scripts/check-publish-ordering.js`, called from `run-pulumi.sh` immediately before `pulumi up`, refuses to point the live origin at an older run's bucket. Set `allow_out_of_order_publish` on a manual run only if you're deliberately rolling back and another run may publish first. A revert-and-push doesn't need it.
- **Stack lock conflicts are retried.** `run-pulumi.sh` retries only `[409] Conflict: Another update is currently in progress`, up to five attempts (about 7.5 minutes). Any other failure fails fast.
- **Caches are keyed on the Hugo version.** The `hugo-resources-*` key is derived from `hugo version`, so upgrading Hugo invalidates it automatically. The version pin itself lives in one place, `mise.toml`: every workflow installs Hugo through the `.github/actions/setup-hugo` composite action and `scripts/ensure.sh` checks against it, both via `scripts/hugo-version.sh`, which fails loudly on a missing or unparseable pin (an empty version would make `peaceiris/actions-hugo` install the latest Hugo). To upgrade, change the two Hugo lines in `mise.toml` and the Hugo feature in `.devcontainer/devcontainer.json`; `make lint` runs `scripts/hugo-version.sh --check`, which fails if those disagree or a workflow pins Hugo on its own.

**Typical duration:** 8-12 minutes

#### testing-build-and-deploy.yml

**Purpose:** Deploy to the testing environment (<www.pulumi-test.io>).

**Triggers:** Push to `master`; manual `workflow_dispatch`. `staging-deploy-auto.yml` also dispatches it at an infra PR's head branch to produce Sentinel staging evidence. See [Sentinel merge gate](#sentinel-merge-gate-and-staging-evidence).

**Environment:** Testing (AWS account `571684982431`). Same pipeline as production, built with `--buildFuture` against the testing stack. Failures go to `#docs-ops-test`.

**Holding staging:** to keep pulumi-test.io on your PR's branch while you test a deploy change, add the `staging:hold` label to the PR. Don't disable this workflow: a dispatch that lands within a second or two of re-enabling it creates a run with no jobs that nobody can cancel or delete, and every later deploy waits on it (GitHub Support ticket 5086521). While any open PR carries the label:

- master pushes skip the deploy (the workflow's `hold` job; the run still completes),
- `staging-deploy.sh` refuses to deploy any other PR's branch, so `/deploy-staging` and the auto lane say who holds staging instead of overwriting it,
- `staging-hold.yml` posts a reminder to `#docs-ops` every day at 15:07 UTC.

`staging-hold.yml` also leaves a one-time comment on every same-repo PR that changes the deploy (the PRs that need staging evidence), pointing its author at the label. Your own PR's staging deploys still work. Remove the label, or merge or close the PR, to release the hold; `staging-hold.yml` then redeploys `master` to testing (a merged PR's own push does that instead). While a hold is on, `post-deployment-health-check.yml` skips the master runs that built nothing. Like the other hold checks, the release fails open: if it can't read the remaining holds, it redeploys `master` anyway. A PR whose deploy was refused during the hold needs `/deploy-staging` again afterward. The logic is in `scripts/review-v3/staging-hold.py`.

#### post-deployment-health-check.yml

**Purpose:** Smoke-test the live site after a successful deploy.

**Triggers:** `workflow_run` when `Build and deploy` or `Build and deploy testing` completes successfully; manual `workflow_dispatch`.

Checks key pages for HTTP 200 with a real body (a 200 that serves the 404 page counts as a failure), checks redirects, and checks the `/`, `/dev`, `/topics`, `/customers`, `/product`, `/enterprise`, `/pulumi-for-startups`, `/extend-trial`, `/confirmation`, `/gads/infrastructure-as-code`, the `/try/` Google Ads pages, `/subscribe`, `/agent-start`, `/onboard.md`, `/love`, `/releases`, `/whitepapers`, `/state-of-agentic-infrastructure`, `/neo-force`, `/professional-services`, `/about`, `/careers`, `/newsroom`, `/contact`, `/request-a-demo`, `/security`, `/support`, `/aws`, `/azure`, `/gcp`, `/partners`, `/kubernetes`, `/terraform`, `/automation`, `/solutions`, `/why-pulumi`, `/trademark`, `/acceptable-use`, `/terms-and-conditions`, `/privacy`, and `/professional-services-agreement` proxy hops to pulumi/marketing-web, and that `/testimonials/` redirects to `/love/`, `/cloudnative/` to `/kubernetes/`, `/awards/` to `/about/`, `/support/` to `/support/new/`, the old security whitepaper, a retired whitepaper, and the old whitepaper PDF redirect into `/whitepapers/` and `/assets/whitepapers/`, `/proserv/` redirects to `/professional-services/`, `/ai` redirects to `/product/agents/`, and `/deployments/` redirects to `/product/delivery/`. Posts to `#docs-ops` or `#docs-ops-test` on failure. See [Post-Deployment Health Checks](#post-deployment-health-checks).

#### update-search-index.yml

**Purpose:** Refresh the Algolia search index.

**Triggers:** Hourly; manual `workflow_dispatch`.

Runs `make ci_update_search_index`, which indexes this repo's content and merges in Registry, Dev Center, and marketing-web records (`/dev/search-index.json` and `/search-index-www.json`, both published by pulumi/marketing-web). A Hugo record whose href is also in `/search-index-www.json` is dropped. A Dev Center or marketing-web fetch failure is non-fatal. See [Search Index Management](#search-index-management).

#### invalidate-marketing-web-cache.yml

**Purpose:** Flush the pages pulumi/marketing-web serves (the homepage at `/`, the Dev Center at `/dev`, `/community`, `/pricing`, the `/up` getting-started wizard, `/topics`, `/customers`, `/product`, `/enterprise`, `/pulumi-for-startups`, `/extend-trial`, `/confirmation`, `/gads/infrastructure-as-code`, the `/try/` Google Ads pages, `/subscribe`, `/agent-start`, `/onboard.md`, `/love`, `/releases`, `/whitepapers`, `/state-of-agentic-infrastructure`, the `/neo-force` game, `/professional-services`, `/about`, `/careers`, `/newsroom`, `/contact`, `/request-a-demo`, `/security`, `/support`, `/aws`, `/azure`, `/gcp`, `/partners`, `/kubernetes`, `/terraform`, `/automation`, `/solutions`, `/why-pulumi`, `/trademark`, `/acceptable-use`, `/terms-and-conditions`, `/privacy`, `/professional-services-agreement`, and the `/search-index-www.json` search records) from CloudFront when it deploys.

**Triggers:** `repository_dispatch` (`dev-deployed`) from pulumi/marketing-web; manual `workflow_dispatch`.

Invalidates `/*`, as every docs deploy does, using the same delivery role as `build-and-deploy.yml`. `/*` counts as a single wildcard against CloudFront's limit of 15 in progress per distribution, which a list of the paths in `infrastructure/marketingWebPaths.ts` would exceed. Dispatch paths in `client_payload.paths` are ignored. A concurrency group collapses a burst of deploys into one in-flight invalidation.

#### bucket-cleanup.yml and bucket-cleanup-testing.yml

**Purpose:** Delete old origin buckets.

**Triggers:** Daily at 15:00 UTC. The testing variant also accepts `workflow_dispatch`.

Both run `make ci_bucket_cleanup` (`scripts/ci-bucket-cleanup.sh`). Push, scheduled, and manual deploy buckets share one retention window: the live bucket plus the 10 before it are kept (`buckets_to_retain` in `scripts/list-recent-buckets.sh`), which is what makes a quick rollback possible. The testing variant also removes PR preview buckets that `pr-closed.yml` missed.

### Pull request workflows

#### pull-request.yml

**Purpose:** Build and validate each PR and publish a preview.

**Triggers:** Pull requests targeting `master`, `denny-hill`, or `release/**`. A concurrency group cancels older runs when a newer commit is pushed to the same PR.

**Environment:** Testing (AWS account `571684982431`)

**Fork PRs:** the workflow's jobs only run when the head branch is in `pulumi/docs`, so fork PRs get no build from this workflow.

**Jobs:** split by what each one holds, so the PR's dependencies never run next to a credential.

1. **build** (references no secrets, no AWS role, no `id-token`): `make test-unit`, then `make ci_pull_request_build`, which runs `make ensure` and `make lint`, builds the site with `build-site.sh preview`, and writes `public/search-index.json`. Yarn installs run with no install scripts (`scripts/ci-disable-install-scripts.sh` sets `DOCS_INSTALL_MODE=skip-build`, so `scripts/ensure.sh` installs with `--mode=skip-build`); `scripts/ensure.sh` runs the one project script the build needs. The built site goes to the next job as a `site` artifact.
1. **deploy** (ESC, the testing AWS role): unpacks the site outside the checkout, refusing anything but regular files and directories, installs root and `infrastructure/` dependencies with scripts off and no dependency cache, then runs `make ci_pull_request` (`scripts/ci-pull-request.sh`): sync to the preview bucket, upload the search index, `run-pulumi.sh preview`, and the S3 redirects.
1. **test** (references no secrets): Cypress against the preview URL, then Lighthouse when the PR touches layouts, theme, assets, static CSS/JS/images, or config (`scripts/ci-pull-request-lighthouse.sh`).
1. **lighthouse-comment** (ESC, no checkout): posts the Lighthouse report as a PR comment, using only the bot token. It runs no PR code. It posts the report only if its first line is the report heading and it's at most 20000 bytes; that bounds the text but doesn't sanitize it. It isn't part of the required check.
1. **buildSite**: named `Install deps and build site`, the check branch protection requires. It fails unless every job above succeeded, since a skipped job would otherwise read as passing.

```mermaid
flowchart TD
  subgraph build["`build: no credentials`"]
    U["`make test-unit`"] --> C["`make ensure (scripts off), make lint`"]
    C --> B["`build-site.sh preview: baseURL is the bucket's S3 website`"]
    B --> SI["`scripts/search/main.js writes search-index.json`"]
  end
  subgraph deploy["`deploy: ESC and the testing AWS role`"]
    S["`sync-and-test-bucket.sh preview: bucket www-testing-pulumi-docs-origin-pr-N-sha, PR comment with the preview URL`"]
    S --> SU["`upload search-index.json`"]
    SU --> PV["`run-pulumi.sh preview: shows the infra diff, applies nothing`"]
    PV --> RD["`make-s3-redirects.sh`"]
  end
  subgraph test["`test: no credentials`"]
    CY["`Cypress against the preview`"] --> LH{"`layouts, theme, assets, static CSS/JS/images, or config changed?`"}
    LH -->|yes| L["`Lighthouse audit, report uploaded`"]
  end
  SI --> S
  RD --> CY
  L --> PC["`lighthouse-comment: posts the report as pulumi-bot`"]
```

Slack is alerted if a successful PR build and deploy runs longer than 15 minutes, and on failure for `release/*` branches and pulumi-bot PRs.

**Preview lifecycle:** each commit gets its own bucket, named for the PR number and head SHA. `pr-closed.yml` removes them all when the PR closes, and `bucket-cleanup-testing.yml` sweeps any leftovers daily.

#### pr-closed.yml

**Purpose:** Clean up PR preview resources.

**Triggers:** Pull request closed (merged or abandoned), same-repo branches only.

Runs `make ci_pull_request_closed`, which deletes every bucket matching `*-pr-{PR_NUMBER}-*` and posts a comment that the previews were removed.

#### scheduled-test.yml

**Purpose:** Test the example programs in `static/programs/`.

**Triggers:** Daily at 08:00 UTC; pull requests to `master`; manual `workflow_dispatch`.

**Platform:** GitHub-hosted runner (ubuntu-latest), with [jlumbroso/free-disk-space](https://github.com/jlumbroso/free-disk-space) to reclaim disk space before tests run (`tool-cache: false`, `dotnet: false` to preserve caches later setup steps use).

**Setup:** Go, Node.js, Python, .NET, and Java runtimes, Hugo (the `mise.toml` pin), the latest Pulumi CLI, and a Kubernetes KinD cluster. AWS credentials from static access-key secrets that assume a CI role (the role ARN comes from ESC), GCP via workload identity federation, and Azure credentials from ESC.

**Scope:** On PRs, the job first asks the API which files changed and only tests programs the PR touched. Content-only PRs finish in seconds, but the job still reports so the required check name exists. The nightly run tests all ~425 programs across TypeScript, Python, Go, .NET, Java, and YAML on AWS, GCP, Azure, and Kubernetes. Dependabot PRs are skipped because they can't reach ESC.

**Notification:** Slack alert for scheduled failures only.

**Typical duration:** about 3 hours nightly (4-hour timeout); minutes on PRs.

To reproduce a failure locally: `ONLY_TEST="program-name" ./scripts/programs/test.sh`.

#### Path-filtered checks

| Workflow | Runs when a PR touches | What it does |
|----------|------------------------|--------------|
| `review-pipeline-tests.yml` | `scripts/content-review/`, `scripts/blog-review/`, `scripts/review-v3/`, `.claude/commands/docs-review/scripts/`, `.github/review-routing.yml`, and a few related paths | `make test-review-pipeline` |
| `support-form-tests.yml` | `infrastructure/**` (except `versioned-docs/`), the theme's TypeScript test suites | Compiles and runs the support API, theme client, pricing API, and infrastructure test suites |
| `versioned-docs-check.yml` | `infrastructure/versioned-docs/**` | Typechecks the versioned-docs Pulumi program |

If you add a script to a review pipeline outside the paths above, add its path to `review-pipeline-tests.yml`.

#### Dependabot and bot PRs

- **label-dependabot.yml** (Dependabot PRs; manual `workflow_dispatch`): labels each PR from Dependabot's signed commit metadata (flagging Lambda@Edge risk and bulk updates). When the `DEPS_AUTO_MERGE` variable is `'true'` and no risk flag applies, it approves the PR and arms auto-merge with `PULUMI_BOT_TOKEN`, so the merge still triggers a deploy. See [Dependency management](#dependency-management).
- **auto-approve-for-auto-merge.yml** (`pull_request_target`, running the default branch's copy): approves a pulumi-bot PR only when it is a generated update as `.github/review-routing.yml` defines one (`not_governed.generated_updates`): labeled `automation/merge` by pulumi-bot, on a generator's branch, changing only the files that generator writes, with every push made by the generators' accounts while that generator's workflow was running. The approval is pinned to the commit that was checked, and a later push or label change that fails the check dismisses it. The Sentinel uses the same check to decide the PR needs no review. This is what lets the generated-docs PRs described below merge themselves. It approves nothing else. A new generator needs a lane in that file, and because the workflow runs on `pull_request_target`, the repository's Actions event policy has to allow it.

### Pre-merge review pipeline

A chain of workflows labels each PR, runs a Claude review with heavy deterministic pre-computation, and publishes the result as pinned PR comments. The model job never posts; a separate job does. For the author-facing mechanics (how to answer findings, refresh a review, and read the cards), see `CONTRIBUTING.md` §AI-assisted contributions and `scripts/review-v3/README.md`. The review logic lives in `.claude/commands/docs-review/` and `scripts/review-v3/`.

```mermaid
flowchart TD
  O["`PR opened non-draft, or ready_for_review`"] --> TR["`claude-triage.yml: domain labels, skip labels, Haiku and Vale prose check, request the routed team`"]
  TR -->|workflow_run| C1
  subgraph MAIN["`claude-code-review.yml`"]
    direction TB
    C1["`Resolve PR context: skip drafts, trivial PRs, most bot authors`"]
    C2["`Deterministic pre-steps: Vale, URL prefetch, frontmatter, Hugo build, added internal links`"]
    C3["`Claim extraction and verification, readthrough pass`"]
    C4["`Compose draft; the model edits it`"]
    C5["`Validate and normalize`"]
    C1 --> C2 --> C3 --> C4 --> C5
  end
  C5 --> PUB["`publish job, no model: evidence to S3, author card and reviewer brief`"]
  PUB --> SEN["`Re-evaluate the Sentinel`"]
  PUB --> RED["`redispatch job: if the head moved, review again`"]
```

| Workflow | Trigger | Purpose |
|----------|---------|---------|
| `claude-triage.yml` | PR opened (non-draft) or ready for review | Applies `domain:*` and skip labels (`review:trivial`, `review:frontmatter-only`), runs a Haiku and Vale prose check, and requests the review team that `.github/review-routing.yml` routes the PR to. With `REVIEW_V3_ROUTING=1` it also runs a label-only pass on every push. Skips pulumi-bot and Dependabot PRs except `content-review/*` branches. |
| `claude-code-review.yml` | `workflow_run` after triage; PR `synchronize`; `workflow_dispatch` | The full review. On a push, `mark-stale` flips the label to `review:stale`, and `auto-refresh` dispatches `claude-update.yml` when `auto-refresh-gate.py` proves the push only touched lines carrying blocking findings. |
| `claude-update.yml` | `/update-review` comment; auto-refresh dispatch | Refreshes the pinned review in place. A cheap `gate` job rejects quoted or self-authored commands before the worker's concurrency group, so a declined comment can't cancel a live refresh. |
| `claude-new.yml` | `/new-review` comment | Deletes the pinned review and re-dispatches `claude-code-review.yml` with `force=true`. For corrupted or deleted reviews. |
| `claude.yml` | `@claude` in an issue or PR | Ad-hoc help from `claude-code-action` in tag mode. Stands down when the same comment runs `/update-review` or `/new-review`. |
| `review-command-redirect.yml` | A comment in the retired `@claude … #update-review` / `#new-review` shape | Replies with the same request rewritten as a slash command. Runs nothing else. |
| `review-label-reconcile.yml` | Every 2 hours at :23 | Repairs `review:*` labels when a push fired no events (pushes with `GITHUB_TOKEN` or by the Copilot agent) and clears `review:in-progress` left by a run that died. |
| `review-sla-sweep.yml` | Every 2 hours at :53, when `REVIEW_V3_SLA=1` | Reviewer-wait SLA escalations and author-staleness warnings and closes, per the `sla:` and `author_staleness:` blocks in `review-routing.yml`. |
| `stale-pr-sweep.yml` | Daily at 14:41, when `STALE_PR_SWEEP=1` | Closes any open PR, drafts included, after 30 days without activity (90 with the `review:long-running` label), with a heads-up comment a week before, per the `stale_prs:` block in `review-routing.yml`. Runs as pulumi-bot so its closes fire `pr-closed.yml`. |
| `weekly-digest.yml` | Mondays 14:00 UTC | Posts two Slack messages to `#docs-ops`: the PR review queue and the issue backlog. |

The workflows that run review commands or answer `@claude` all check that the commenter has write access. The [review commands](CONTRIBUTING.md#review-commands) are slash commands at the start of a line, judged by `command-gate.py`; `@claude` is only the general assistant. The `review:*` labels follow this state machine:

```mermaid
stateDiagram-v2
  state "review:triaging" as tri
  state "review:in-progress" as inp
  state "review:no-blockers" as nb
  state "review:outstanding-issues" as oi
  state "review:error" as err
  state "review:stale" as st
  [*] --> tri: triage starts
  tri --> inp: main review starts
  inp --> nb: no blocking findings
  inp --> oi: blocking findings
  inp --> err: workflow failed
  nb --> st: push
  oi --> st: push
  st --> inp: update-review or auto-refresh
  err --> inp: new-review
```

### Sentinel merge gate and staging evidence

`review-sentinel.yml` publishes one required commit status, **Sentinel**, that answers whether a PR's review and evidence gates are green, plus one informational status per gate (`Sentinel / review`, `Sentinel / findings`, `Sentinel / staging`) so the merge box says which gate is red. Who can approve and merge is branch protection's call, not the Sentinel's. The evaluator, `scripts/review-v3/sentinel.py`, is deterministic (no model, no AWS) and reads PR state only through the GitHub API. It's a status rather than a check run because GitHub files an API-created check run into the oldest Actions check suite on the commit, and when a later run of the same workflow supersedes that suite, the check disappears from the merge box ("Expected — Waiting for status to be reported"). A status doesn't belong to a suite.

```mermaid
flowchart LR
  EV["`Push, label change, approval or dismissal, review lanes finishing, staging status`"] --> SE["`sentinel.py`"]
  SE --> R["`review: review ran at head`"]
  SE --> F["`findings: every finding answered`"]
  SE --> S["`staging: staging deploy at head (infra PRs)`"]
```

- **Triggers:** `pull_request_target` (open, ready, push, reopen, label changes), `pull_request_review` (submitted and dismissed), `workflow_run` after either review lane, and `workflow_dispatch`.
- **Rollout switch:** `REVIEW_V3_SENTINEL` unset means the job doesn't run; `'report'` always passes, with the would-be verdict in the status description; `'1'` enforces. Branch protection on `master` requires the Sentinel status for everyone but repo admins, so unset (or a disabled `review-sentinel.yml`) holds every PR: stand the gate down with `'report'`.
- **Security invariant:** `pull_request_target` carries secrets and a write token even for fork PRs. The workflow is safe only because it never checks out or runs PR code, and `test_sentinel.py` enforces that. Don't add a head checkout.
- **No concurrency group, on purpose:** a cancelled run shows as a failing check. Overlapping runs are cheap, and `scripts/review-v3/publish_guard.py` drops a verdict if the head moved or a newer run already published.
- **Break-glass:** the `review:waived` label, which is logged and clears every gate, `staging` included. Only a member of a team in `review-routing.yml`'s `teams:` can apply one that counts, and the Sentinel checks that with the org-scoped token, so an outage of that token refuses the waive. The workflow fetches that token only for a PR carrying `review:waived`; no gate reads it.
- **When the Sentinel never reports:** re-run it from **Actions › Sentinel › Run workflow** with the PR number. If it still can't conclude, a repo admin can merge past it; branch protection exempts admins.

`staging` needs a successful pulumi-test.io deploy at the PR's current head:

- **staging-deploy-auto.yml** (pull request events): runs `route-pr.py` from the default branch. If it reports `staging_evidence_required`, it dispatches `testing-build-and-deploy.yml` at the PR's head branch. Same-repo PRs only. It never checks out PR code and never fails a PR. If the dispatch itself fails (for example, the testing workflow is disabled), it writes `staging/pulumi-test-io` = error with the reason, which shows in the merge box and on the Sentinel's `staging` row. To retry, re-run the failed deploy, or comment `/deploy-staging` on the PR (write access required; `staging-deploy-command.yml`). Don't dispatch the workflow by hand: "Build and deploy testing" sits next to the production "Build and deploy" in the Actions sidebar, and the comment can only reach staging.
- **staging-status.yml** (every 10 minutes; `workflow_run` after the testing deploy; manual): writes the terminal `staging/pulumi-test-io` commit status and pokes the Sentinel. The schedule is the trigger that actually fires: runs dispatched with `GITHUB_TOKEN` never produce `workflow_run` events, so the listener almost never fires for staging deploys.

### Content upkeep automation

Scheduled jobs that review content nobody is currently editing.

```mermaid
flowchart TD
  LED[("`S3 content-review ledger`")] --> DISP["`review-existing-content.yml, weekdays: picks articles by importance and staleness`"]
  DISP -->|one dispatch per article| RV
  subgraph W["`content-review-article.yml`"]
    direction TB
    RV["`review job: model, no credentials, emits a patch`"] --> PB["`publish job: no model, holds credentials, runs publish-gate.py`"]
  end
  PB --> LED
  PB --> BPR["`Bot PR, then the normal review pipeline`"]
  BR["`blog-review-index.yml, weekdays`"] --> BIDX[("`S3 blog known-issues index (flag-only)`")]
  CL["`check-links.yml, daily`"] --> FBL["`Claude runs the fix-broken-links skill`"] --> LPR["`Bot PR`"]
```

- **review-existing-content.yml / content-review-article.yml**: Daily (workdays, 14:00 UTC) existing-content review. Deterministic selection fans out one per-article worker per page. Three lanes, each with its own count variable: `fix` (`CONTENT_REVIEW_COUNT`, unset = 3/run) reviews an editable page and opens a PR for what it fixed — with its **first slot reserved** for the oldest page no review has ever completed on (`NEVER_REVIEWED_RESERVE`, fix lane only, disabled at count 1), because `importance x staleness` alone never reaches the cold end of the corpus; `glowup` (`GLOWUP_COUNT`, unset = 1/run) rehabs one page from its banked findings backlog — and, because a page can carry a banked *count* with nothing behind it (no findings record and no review PR to scrape), it also dispatches up to one **fix-lane repair** per run (`GLOWUP_REPAIRS_PER_RUN`) for such a page, since a fix review needs no ledger and writes the findings record a later glow-up needs; `report` (`REPORT_REVIEW_COUNT`, **unset = off**) fact-checks a page a generator owns — it runs the claim pipeline, writes the page's claims to the S3 claims index, and changes nothing. The report lane has no model step at all (nothing to fix, no PR body to write) and its verdict is written by the workflow; contradictions it finds are reported to #docs-ops with a prefilled upstream issue, since no PR here could fix them. Which lane a page belongs to comes from `editable` / `reviewable` in `strategic-tiers.yaml` (pulumi/docs#20996 — before that split, "a generator owns this file" also meant "never look at it", hiding 30% of `content/docs/` from the fact-check entirely). Fix PRs open ready (draft only on lint failure) and go through the normal triage, review, and Sentinel chain. Deterministic-class fixes (links, Vale-named fixes, frontmatter) arm auto-merge, which still needs a human approval; judgment-class fixes open un-armed.
- **blog-review-index.yml**: Daily (workdays, 14:30 UTC) blog known-issues indexing — deterministic selection (`scripts/blog-review/select-posts.py`), one unprivileged model review per post (matrix), one deterministic record job. FLAG-ONLY: findings land in S3 (`blog-review/` prefix in the content-review ledger bucket: `ledger/`, `index/`, `runs/`, `index/_summary.json`); no content edits, no PRs. On/off/cadence via the `BLOG_REVIEW_COUNT` repo variable (unset = 5/run, `'0'` = off). The index is evidence for a future noindex decision process (`block_external_search_index: true` on rotted, low-value posts).
- **check-links.yml**: Daily at 15:00 UTC; manual. Runs `make check_links` against the production site, merges real-404 server-log hits from the reader-signals export into `.broken-links.json` (`scripts/link-checker/merge-404-signal.py`; a no-op until the export exists), then runs `claude-code-action` with the `fix-broken-links` skill in a `fix` job that has a read-only token and no cloud credentials. That job hands its commits, PR description, and issue list to a `publish` job as a git bundle. `publish` checks the bundle with `scripts/publish-agent-branch.sh` (allowed paths only; no symlinks, submodules, code or tool config, or `---js` front matter), pushes one pulumi-bot commit, opens the PR, and files the issues. The PR link is posted to `#docs-ops`.
- **check-lighthouse.yml**: Daily at 15:00 UTC; manual. Lighthouse performance, accessibility, best-practices, and SEO scores for the homepage, product, pricing, get-started, concepts, and Registry pages. Slack alert on failure.
- **check-search-urls.yml**: Manual only. Runs `make check_search_urls` to verify URLs in the Algolia index resolve.
- **brand-style-sync.yml**: Mondays at 14:20 UTC; manual. Checks the offline Vale mirror (`styles/Pulumi/`) against the brand guide, per `styles/Pulumi/BRAND-SYNC.yaml`, and opens a PR only when it has drifted (a clean run opens nothing). The model job has a read-only token; a separate `publish` job checks its commits with `scripts/publish-agent-branch.sh` (only `styles/Pulumi/`) and pushes and opens the PR as pulumi-bot. `BRAND_SYNC_ENABLED='0'` turns it off. See `.claude/commands/brand-vale-sync/SKILL.md`.
- **auto-label-issues.yml**: New and reopened issues. One Haiku call classifies the issue; if it's confident, it sets the issue Type and `area/*` labels and removes `needs-triage`. It never touches priority, impact, resolution, or PR-pipeline labels.

**Content-review worker privilege model (`content-review-article.yml`):** the per-article worker is split into two jobs with opposite privilege profiles, because the review model consumes artifacts derived from fetched external URLs (a prompt-injection surface):

- The `review` job runs the model **unprivileged**: read-scoped default token, `persist-credentials: false` on checkout, no `environment: production`, no ESC or AWS credentials, and a preflight step that fails the job if credentials are detected in the model's environment. The model edits the working tree only and hands its changes to the next job as a patch in a run artifact.
- The `publish` job is **deterministic only** (no model) and holds the production credentials (pulumi-bot token, AWS role for the S3 ledger). Before pushing anything it runs `scripts/content-review/publish-gate.py`, which enforces the verdict schema, the diff scope (a fix may touch only the reviewed article plus shared render-time sources; a retirement only `content/`, `scripts/redirects/`, and the docs menu data), and the `no_retire` veto from the selection queue. The branch name is derived from the queue slug, never chosen by the model.

This mirrors the pre-merge review's posture (`claude-code-review.yml` runs its model with no push credentials); the accepted residual risk in the review job is the Anthropic API key the model inherently runs on.

### Generated reference docs

Other repos notify this one with `repository_dispatch` when they release, and nightly jobs pull data from Pulumi Cloud APIs. Each generator regenerates only its own slice of the site and opens a PR that merges itself.

```mermaid
flowchart LR
  PP["`pulumi/pulumi release`"] -->|pulumi-cli| DISP["`pulumi-cli.yml dispatcher`"]
  DISP --> G1["`pulumi-cli-docs`"]
  DISP --> G2["`pulumi-sdk-typescript-docs`"]
  DISP --> G3["`pulumi-sdk-python-docs`"]
  DISP --> G4["`package-schema-docs`"]
  PD["`pulumi/pulumi dev build`"] -->|pulumi-cli-dev-version| G5["`pulumi-cli-dev-version`"]
  DN["`.NET SDK release`"] -->|pulumi-dotnet-sdk| G6["`pulumi-sdk-dotnet-docs and package-schema-docs-dotnet`"]
  JV["`Java SDK release`"] -->|pulumi-java-sdk| G7["`pulumi-sdk-java-docs and package-schema-docs-java`"]
  ES["`pulumi/esc release`"] -->|esc-cli| G8["`esc-cli`"]
  AG["`Workflow agent release`"] -->|customer-managed-workflow-agent| G9["`customer-managed-workflow-agent-cli`"]
```

Every generator except `scheduled-upgrade-programs.yml` follows the same pattern:

1. A `pull-request` job creates a branch and PR as pulumi-bot, labels it `automation/merge`, and arms auto-merge with `gh pr merge --auto --squash`.
1. A build job runs `make ensure` and the generator, then commits to the PR branch.
1. `auto-approve-for-auto-merge.yml` approves the PR once it matches the generator's lane in `.github/review-routing.yml` (branch, changed files, pushes, and the label).
1. Once required checks pass, GitHub squash-merges it and `build-and-deploy.yml` ships it.
1. A `notify` job posts to `#docs-ops` if the generator fails.

All pushes use `PULUMI_BOT_TOKEN`; a `GITHUB_TOKEN` push would never trigger the PR's checks or the deploy.

| Workflow | Trigger | Produces |
|----------|---------|----------|
| `pulumi-cli.yml` | `repository_dispatch: pulumi-cli` | Nothing itself. Dispatches the four workflows below with the release version. |
| `pulumi-cli-docs.yml` | Dispatched by `pulumi-cli.yml`; manual | CLI command reference (`pulumi gen-markdown`) |
| `pulumi-sdk-typescript-docs.yml` | Dispatched by `pulumi-cli.yml`; manual | TypeDoc reference for `@pulumi/pulumi`, plus a versioned snapshot |
| `pulumi-sdk-python-docs.yml` | Dispatched by `pulumi-cli.yml`; manual | Sphinx reference for the Python SDK |
| `package-schema-docs.yml` | Dispatched by `pulumi-cli.yml`; manual | Package schema core reference and the Go, Node.js, and Python language extensions |
| `pulumi-sdk-dotnet-docs.yml`, `package-schema-docs-dotnet.yml` | `repository_dispatch: pulumi-dotnet-sdk`; manual | .NET SDK reference and the .NET schema extension |
| `pulumi-sdk-java-docs.yml`, `package-schema-docs-java.yml` | `repository_dispatch: pulumi-java-sdk`; manual | Java SDK reference and the Java schema extension |
| `pulumi-esc-sdk-{dotnet,python,typescript}-docs.yml` | Manual | ESC SDK references |
| `pulumi-cloud-sdk-{dotnet,java,python,typescript}-docs.yml` | Manual | Pulumi Cloud SDK references. `version` is the package version (e.g. `2026.10.9`); the workflow resolves the matching `v<YYYY-MM-DD>--<HHMM>` release tag itself |
| `pulumi-policy-sdk-{python,typescript}-docs.yml` | Manual | Policy SDK references |
| `pulumi-cli-dev-version.yml` | `repository_dispatch: pulumi-cli-dev-version`; manual | `static/latest-dev-version` |
| `esc-cli.yml` | `repository_dispatch: esc-cli`; manual | `static/esc/latest-version`, which `pulumi/esc-action` v1 and v2 read at runtime to pick an ESC version |
| `customer-managed-workflow-agent-cli.yml` | `repository_dispatch: customer-managed-workflow-agent`; manual | Customer-managed workflow agent CLI docs |
| `update-openapi-lastmod.yml` | Daily 06:45 UTC; manual | `data/openapi_lastmod.json`, advanced only for OpenAPI tags whose content changed |
| `esc-update-schemas.yml` | Daily 07:00 UTC; manual | ESC schemas (`scripts/fetch-esc-schemas.sh`) |
| `update-audit-log-events.yml` | Daily 07:15 UTC; manual | Audit log event reference (`scripts/fetch-audit-log-events.sh`) |
| `update-policy-packs.yml` | Daily 07:30 UTC; manual | Pre-built policy pack data from the Pulumi Cloud API (`scripts/fetch-policy-packs.js`) |
| `scheduled-upgrade-programs.yml` | Manual only | Example program dependency upgrades (see below) |

#### scheduled-upgrade-programs.yml

**Status:** ⚠️ Effectively disabled. Despite its name, it has no schedule (see issue #17321).

**Purpose:** Keep example program dependencies up to date by upgrading Go module dependencies, running tests, and opening a PR on the `examples/upgrade` branch.

**Note:** The workflow consistently fails because testing 385+ example programs exhausts the runner's ~14 GB of disk. It can still be dispatched manually, but will likely fail without changes.

### Mirror-only workflows

Two workflows are gated on `github.repository != 'pulumi/docs'` and only do anything on downstream mirrors such as `pulumi/docs-private`. On pulumi/docs their scheduled runs are skipped.

#### scheduled-upstream-sync.yaml

**Purpose:** Sync the mirror's `master` from pulumi/docs.

**Triggers:** Every 15 minutes; manual `workflow_dispatch`.

**Jobs:** Check out the mirror's `master` with `PULUMI_BOT_TOKEN`, then run `aormsby/Fork-Sync-With-Upstream-action@v3.4`, which `git pull --no-edit`s pulumi/docs `master` and pushes the result. A `notify` job posts to `#docs-ops` on failure, so a merge conflict fails the job and lands there.

**Which token pushes:** The workflow passes `target_repo_token: ${{ secrets.GITHUB_TOKEN }}`, and the action rewrites `origin` to use it, but checkout's persisted `PULUMI_BOT_TOKEN` auth header still rides on every git request, so the push goes out as `pulumi-bot`. That means pushes to the mirror's `master` *do* start push-triggered workflows there (the push runs on docs-private show `pulumi-bot` as the actor). Today that's harmless only because the two push-triggered workflows, `build-and-deploy.yml` and `testing-build-and-deploy.yml`, are disabled on the mirror.

**It merges, it doesn't mirror.** The mirror's `master` carries a few workflow-plumbing commits of its own (six PRs merged into it between May 2024 and September 2025), so it can never fast-forward. Every sync that finds new upstream commits adds a `Merge branch 'master' of https://github.com/pulumi/docs` commit authored by "GH Action - Upstream Sync"; there are thousands of them. Content flows one way: nothing in docs-private writes back to pulumi/docs, and by convention nobody merges content PRs into the mirror's `master`. As of 2026-10-07 the mirror's `master` tree was identical to the upstream commit it last merged.

#### warm-build-cache.yml

**Purpose:** Populate the Hugo image cache and meta-image cache from the default branch on downstream mirrors.

**Triggers:** Every 6 hours at :23; manual `workflow_dispatch`.

**Jobs:** Check out `master`, restore the `meta-images-*` and `hugo-resources-*` caches, run `make ensure` + `make build`, and let `actions/cache` save the result. No deploy, no cloud credentials.

**Why It Matters:** GitHub scopes `actions/cache` so a branch can only restore entries written by itself or by the default branch. On the mirrors, `build-and-deploy.yml` and `testing-build-and-deploy.yml` are disabled (along with others; see [What runs on the mirrors](#what-runs-on-the-mirrors)), so nothing ever wrote a cache from `master` and every PR build there started cold (Hugo re-encoding ~2,700 images, ~19-24 minutes per run versus ~7 warm on pulumi/docs). This job is the missing default-branch writer. `pulumi/docs` doesn't need it because its master deploys already save the same caches on every push.

#### What runs on the mirrors

The mirror carries every workflow file pulumi/docs has, so the repository gate above is the exception, not the rule. As of 2026-10-07 on docs-private:

- **Disabled** (`disabled_manually` in the Actions API), 17 workflows: `bucket-cleanup`, `bucket-cleanup-testing`, `build-and-deploy`, `check-lighthouse`, `check-links`, `check-search-urls`, `esc-cli`, `esc-update-schemas`, `pr-closed`, `pulumi-cli`, `pulumi-cli-dev-version`, `scheduled-test`, `scheduled-upgrade-programs`, `testing-build-and-deploy`, `update-audit-log-events`, `update-openapi-lastmod`, `update-search-index`.
- **Active and doing work on a schedule:** `review-label-reconcile`, `blog-review-index`, `review-existing-content` (which dispatches `content-review-article`), `update-policy-packs`, and `warm-build-cache`. The content-review lane opens `pulumi-bot` "Content review: …" PRs against the mirror's `master` that never merge (for example docs-private #300, #302, #307, and #314).
- **Active but skipped by their own gates:** `weekly-digest`, `brand-style-sync`, `stale-pr-sweep`, and `self-hosted-feature-parity` (gated to pulumi/docs), and `review-sla-sweep`, `staging-status`, and `content-review-glowup-autofix` (gated on `REVIEW_V3_SLA`, `REVIEW_V3_SENTINEL`, and `GLOWUP_AUTOFIX`, which aren't set there). Their runs fire and every job is skipped.

### Launch branches

Coordinated launches stage content in docs-private so it can be reviewed and previewed before it's public:

1. Create a dated launch branch in docs-private named `release/<date>-<topic>` (for example `release/2025-09-15-docs`, `release/2025-11-policy`, or `release/05-19-content`). `pull-request.yml` triggers on `release/**`, so PRs into the branch get the normal PR build and preview. Older launch branches (`06/12-content`, `9/18-content`, `5/6-release`) predate the `release/**` pattern and needed their own trigger entries.
1. Merge the launch's content PRs into that branch, not into the mirror's `master`. 49 of the 59 PRs ever merged in docs-private went into launch branches like these; the rest were workflow plumbing into `master` or stacked feature branches.
1. At launch, push the branch to pulumi/docs and merge it to `master` with a release PR, which deploys it like any other merge. Examples: pulumi/docs #15978 (`release/2025-09-15-docs`), #16465 (`release/2025-11-policy`), #19169 (`release/05-19-content`), and #19215 (`release/05-20-content`).

### Repository variables

These repository variables turn automation on, off, or up and down without a code change. Check their current values under **Settings > Secrets and variables > Actions > Variables**.

| Variable | Controls | When unset |
|----------|----------|------------|
| `CONTENT_REVIEW_COUNT` | Existing-content fix lane, articles per run | 3; `'0'` turns the whole dispatcher off |
| `GLOWUP_COUNT` | Glow-up lane, articles per run | 1 |
| `REPORT_REVIEW_COUNT` | Report-only lane for generated pages | Off |
| `BLOG_REVIEW_COUNT` | Blog posts indexed per run | 5; `'0'` off |
| `BRAND_SYNC_ENABLED` | Weekly Vale mirror drift check | On; `'0'` off |
| `REVIEW_V3_COMMENTS` | v3 author card and reviewer brief instead of the single legacy review comment | Legacy (it's set repo-wide) |
| `REVIEW_V3_ROUTING` | Triage label-only pass on every push | Off; `'1'` on |
| `REVIEW_V3_SENTINEL` | Sentinel check | Doesn't run, which holds every PR for non-admins because `master` requires the status; `'report'` is a neutral preview; `'1'` enforces |
| `REVIEW_V3_SLA` | Reviewer SLA escalations and author-staleness closes | Off; `'1'` on |
| `STALE_PR_SWEEP` | Heads-ups and closes for PRs with no activity in 30 days (90 with `review:long-running`) | Off; `'1'` on |
| `DEPS_AUTO_MERGE` | Dependabot auto-approve and auto-merge | Off; `'true'` on |

Scheduled review lanes also run a `holiday-check` job and skip company holidays.

### Schedule

All cron expressions are UTC. Eastern times shift by an hour when daylight saving time ends. Keep new jobs on odd minutes and away from 15:00 UTC, where four jobs already start.

| Time (UTC) | Workflow | Days |
|------------|----------|------|
| Every 10 min (:07, :17, …) | `staging-status.yml` | Daily |
| Every 15 min | `scheduled-upstream-sync.yaml` (mirrors only) | Daily |
| Hourly (:00) | `update-search-index.yml` | Daily |
| Every 2 h at :23 | `review-label-reconcile.yml` | Daily |
| Every 2 h at :53 | `review-sla-sweep.yml` (when `REVIEW_V3_SLA=1`) | Daily |
| Every 6 h at :23 | `warm-build-cache.yml` (mirrors only) | Daily |
| 06:45 | `update-openapi-lastmod.yml` | Daily |
| 07:00 | `esc-update-schemas.yml` | Daily |
| 07:15 | `update-audit-log-events.yml` | Daily |
| 07:30 | `update-policy-packs.yml` | Daily |
| 08:00 | `scheduled-test.yml` (about 3 hours) | Daily |
| 11:17, 12:43, 20:23 | `build-and-deploy.yml` | Daily |
| 14:00 | `review-existing-content.yml` | Weekdays |
| 14:00 | `weekly-digest.yml` | Mondays |
| 14:20 | `brand-style-sync.yml` | Mondays |
| 14:30 | `blog-review-index.yml` | Weekdays |
| 14:41 | `stale-pr-sweep.yml` (when `STALE_PR_SWEEP=1`) | Daily |
| 15:00 | `bucket-cleanup.yml`, `bucket-cleanup-testing.yml`, `check-links.yml`, `check-lighthouse.yml` | Daily |
| 15:07 | `staging-hold.yml` (posts only while a hold is open) | Daily |

### Workflow inventory

Every workflow in `.github/workflows/`, grouped by family.

| Workflow | Family | Trigger | Purpose |
|----------|--------|---------|---------|
| `build-and-deploy.yml` | Ship | Push to master, 3× daily, manual | Production deploy |
| `testing-build-and-deploy.yml` | Ship | Push to master, manual | Testing deploy; staging evidence for infra PRs |
| `staging-hold.yml` | Ship | PR events, daily | Tells deploy PRs about `staging:hold`; announces and releases holds; daily `#docs-ops` reminder |
| `post-deployment-health-check.yml` | Ship | After a successful deploy, manual | Live-site smoke checks |
| `update-search-index.yml` | Ship | Hourly, manual | Refresh Algolia |
| `invalidate-marketing-web-cache.yml` | Ship | `repository_dispatch`, manual | Flush the CloudFront cache (`/*`) after a marketing-web deploy |
| `bucket-cleanup.yml` | Ship | Daily | Delete old production buckets |
| `bucket-cleanup-testing.yml` | Ship | Daily, manual | Delete old testing and preview buckets |
| `pull-request.yml` | PR checks | Pull request | Lint, test, preview build and deploy |
| `pr-closed.yml` | PR checks | PR closed | Delete preview buckets |
| `scheduled-test.yml` | PR checks | Pull request, daily, manual | Example program tests |
| `review-pipeline-tests.yml` | PR checks | Pull request (paths) | Review pipeline test suites |
| `support-form-tests.yml` | PR checks | Pull request (paths) | Support form, pricing API, and infra tests |
| `versioned-docs-check.yml` | PR checks | Pull request (paths) | Typecheck the versioned-docs program |
| `staging-deploy-auto.yml` | PR checks | Pull request | Staging deploy for infra PRs |
| `staging-status.yml` | PR checks | Every 10 min, after testing deploy, manual | Staging commit status and Sentinel poke |
| `label-dependabot.yml` | PR checks | Pull request, manual | Dependabot labels and auto-merge |
| `auto-approve-for-auto-merge.yml` | PR checks | Pull request (target) | Approve pulumi-bot's generated updates |
| `claude-triage.yml` | AI review | Pull request | Labels, prose check, team request |
| `claude-code-review.yml` | AI review | After triage, PR push, manual | Full pre-merge review |
| `claude-update.yml` | AI review | `/update-review`, auto-refresh | Refresh the pinned review |
| `claude-new.yml` | AI review | `/new-review` | Regenerate the pinned review |
| `claude.yml` | AI review | `@claude` | Ad-hoc help |
| `review-command-redirect.yml` | AI review | Comment in a retired `@claude #…-review` shape | Reply with the slash-command form |
| `review-sentinel.yml` | AI review | `pull_request_target`, reviews, after review lanes, manual | Merge gate check |
| `review-label-reconcile.yml` | AI review | Every 2 h, manual | Repair `review:*` labels |
| `review-sla-sweep.yml` | AI review | Every 2 h, manual | Review SLAs and stale PRs |
| `stale-pr-sweep.yml` | AI review | Daily, manual | Close PRs with no activity in 30 days (90 with `review:long-running`) |
| `weekly-digest.yml` | AI review | Mondays, manual | Slack digests |
| `review-existing-content.yml` | Content upkeep | Weekdays, manual | Content review dispatcher |
| `content-review-article.yml` | Content upkeep | Dispatched | Review one article |
| `blog-review-index.yml` | Content upkeep | Weekdays, manual | Blog known-issues index |
| `check-links.yml` | Content upkeep | Daily, manual | Broken links and fix PR |
| `check-lighthouse.yml` | Content upkeep | Daily, manual | Lighthouse scores |
| `check-search-urls.yml` | Content upkeep | Manual | Validate search index URLs |
| `brand-style-sync.yml` | Content upkeep | Mondays, manual | Vale mirror drift check |
| `auto-label-issues.yml` | Content upkeep | Issue opened | Issue Type and area labels |
| `pulumi-cli.yml` | Generated docs | `repository_dispatch` | Release dispatcher |
| `pulumi-cli-docs.yml` | Generated docs | Dispatched, manual | CLI reference |
| `pulumi-sdk-typescript-docs.yml` | Generated docs | Dispatched, manual | TypeScript SDK reference |
| `pulumi-sdk-python-docs.yml` | Generated docs | Dispatched, manual | Python SDK reference |
| `pulumi-sdk-dotnet-docs.yml` | Generated docs | `repository_dispatch`, manual | .NET SDK reference |
| `pulumi-sdk-java-docs.yml` | Generated docs | `repository_dispatch`, manual | Java SDK reference |
| `package-schema-docs.yml` | Generated docs | Dispatched, manual | Package schema reference |
| `package-schema-docs-dotnet.yml` | Generated docs | `repository_dispatch`, manual | .NET schema extension |
| `package-schema-docs-java.yml` | Generated docs | `repository_dispatch`, manual | Java schema extension |
| `pulumi-esc-sdk-dotnet-docs.yml` | Generated docs | Manual | ESC .NET SDK reference |
| `pulumi-esc-sdk-python-docs.yml` | Generated docs | Manual | ESC Python SDK reference |
| `pulumi-esc-sdk-typescript-docs.yml` | Generated docs | Manual | ESC TypeScript SDK reference |
| `pulumi-cloud-sdk-dotnet-docs.yml` | Generated docs | Manual | Pulumi Cloud .NET SDK reference |
| `pulumi-cloud-sdk-java-docs.yml` | Generated docs | Manual | Pulumi Cloud Java SDK reference |
| `pulumi-cloud-sdk-python-docs.yml` | Generated docs | Manual | Pulumi Cloud Python SDK reference |
| `pulumi-cloud-sdk-typescript-docs.yml` | Generated docs | Manual | Pulumi Cloud TypeScript SDK reference |
| `pulumi-policy-sdk-python-docs.yml` | Generated docs | Manual | Policy Python SDK reference |
| `pulumi-policy-sdk-typescript-docs.yml` | Generated docs | Manual | Policy TypeScript SDK reference |
| `pulumi-cli-dev-version.yml` | Generated docs | `repository_dispatch`, manual | CLI dev version pointer |
| `esc-cli.yml` | Generated docs | `repository_dispatch`, manual | ESC latest-version pointer |
| `customer-managed-workflow-agent-cli.yml` | Generated docs | `repository_dispatch`, manual | Workflow agent CLI docs |
| `update-openapi-lastmod.yml` | Generated docs | Daily, manual | OpenAPI lastmod ledger |
| `esc-update-schemas.yml` | Generated docs | Daily, manual | ESC schemas |
| `update-audit-log-events.yml` | Generated docs | Daily, manual | Audit log events |
| `update-policy-packs.yml` | Generated docs | Daily, manual | Policy pack data |
| `scheduled-upgrade-programs.yml` | Generated docs | Manual | Example dependency upgrades (disabled) |
| `scheduled-upstream-sync.yaml` | Mirror only | Every 15 min, manual | Sync mirror from pulumi/docs |
| `warm-build-cache.yml` | Mirror only | Every 6 h, manual | Seed build caches on mirrors |

---

## Deployment Infrastructure

All deployment infrastructure is managed as code using Pulumi (TypeScript). Infrastructure code is in `infrastructure/`.

### Infrastructure as Code

**Primary File:** `infrastructure/index.ts`

**Pulumi Stack Configuration:**

- **Production:** `Pulumi.www-production.yaml`
- **Testing:** `Pulumi.www-testing.yaml`

**Stack References:**

The docs infrastructure integrates with other Pulumi projects via stack references:

```typescript
const registryStack = new pulumi.StackReference('pulumi/registry/production');
const answersStack = new pulumi.StackReference('pulumi/answers/production');
const guidesStack = new pulumi.StackReference('pulumi/guides/production');
```

These provide outputs like domain names, ALB ARNs, and distribution IDs for integration.

#### How stack references work for origins

The docs CloudFront distribution uses StackReferences to dynamically configure origins from external stacks:

- **Registry**: Reads `cloudFrontDomain` from `pulumi/registry/{environment}`
- **Guides**: Reads `cloudFrontDomain` from `pulumi/guides/{environment}`
- **Answers**: Reads `cloudFrontDomain` from `pulumi/answers/{environment}`

**When external stacks are updated:**

1. External stack (for example, registry) deploys → creates new CloudFront distribution with new domain
2. Docs infrastructure automatically reads the updated output via StackReference on next deployment
3. Docs CloudFront distribution origins are updated with the new domain
4. CloudFront changes propagate globally (typically within several minutes)

**Important:** StackReferences always read the latest outputs from referenced stacks. No manual refresh is needed.

### AWS Resources

#### S3 Buckets

**Origin Bucket (Ephemeral):**

Created for each deployment with atomic naming:

```
www-{environment}-pulumi-docs-origin-{identifier}
```

Examples:

- Production push/schedule/manual (deploy path, includes a per-run uniquifier so same-commit
  reruns never collide): `www-production-pulumi-docs-origin-push-a1b2c3d4-k3f9j2`,
  `www-production-pulumi-docs-origin-schedule-a1b2c3d4-k3f9j2`,
  `www-production-pulumi-docs-origin-dispatch-a1b2c3d4-k3f9j2`. The event segment is a short
  alias from `deploy_event_alias()` in `scripts/common.sh` (`workflow_dispatch` → `dispatch`),
  so the name always fits S3's 63-character limit without trimming anything.
- Testing PR preview (deterministic, no uniquifier -- see `sync-and-test-bucket.sh`):
  `www-testing-pulumi-docs-origin-pr-123-abc1234`

**Configuration:**

- Website hosting enabled (index.html, 404.html)
- Public read access via ACL
- Object ownership: BucketOwnerPreferred
- Versioning: Disabled (ephemeral buckets)
- Lifecycle: Manual cleanup via bucket-cleanup workflows

**Bucket metadata (`origin-bucket-metadata.json`):**

At the end of `sync-and-test-bucket.sh`, `render_origin_bucket_metadata()` (in
`scripts/common.sh`) writes this document to the project root and uploads a copy into the
bucket it just built, where it is served as `/metadata.json`:

```json
{
  "timestamp": 1758400000000,
  "commit": "a1b2c3d4e5f6...",
  "runId": 35266996109,
  "runAttempt": 1,
  "bucket": "www-production-pulumi-docs-origin-push-a1b2c3d4-k3f9j2",
  "url": "http://www-production-pulumi-docs-origin-....s3-website.us-west-2.amazonaws.com"
}
```

`runId` and `runAttempt` are the GitHub Actions run that produced the bucket, as JSON
numbers, or `null` for a build that didn't come from CI (a laptop or dev-stack deploy).
Consumers:

- `infrastructure/index.ts` reads `.bucket` and makes it the CloudFront origin. This is
  the publish: `pulumi up` swings the live origin to whatever this file names.
- `scripts/check-publish-ordering.js` reads `.runId`, `.commit`, and `.timestamp` from
  both this file and the live bucket's uploaded copy (see below).
- `scripts/list-recent-buckets.sh` reads `.bucket`, `.url`, `.commit`, and `.timestamp`
  when deciding which buckets are safe to delete.

**Publish-ordering guard:**

Because `pulumi up` publishes whatever the local metadata file names, and because
`scripts/await-in-progress.js` serializes deploys only probabilistically (it waits on
runs with a lower run id, and gives up after 45 minutes), an older run can reach
`pulumi up` after a newer run has already published and flip the live origin backwards.
Nothing about that is visible: the run reports green, and
`post-deployment-health-check.yml` checks that the site is up, never which commit it is
serving.

`scripts/check-publish-ordering.js` runs immediately before `pulumi up` in
`scripts/run-pulumi.sh` and refuses that publish. It compares the incoming build's
`runId` against the `runId` in the metadata of the bucket the stack currently names as
its origin (`pulumi stack output originS3BucketName`, then an S3 read of that bucket's
`metadata.json`). Run ids are assigned by GitHub and strictly increasing, so the
comparison needs no clock and no git history.

| Stack | Behavior |
| --- | --- |
| `www-production` | Aborts the deploy (exit 1) |
| `www-testing` | Logs a `::warning::` and continues |
| Dev stacks, `staging`, PR previews | Skipped |

Testing is warn-only because its deploys are deliberately unordered — `staging-deploy.sh`
dispatches `testing-build-and-deploy.yml` at PR branch refs, and the next merge to master
resets `pulumi-test.io` by design.

Everything the check can't determine — a first deploy, a cleaned-up live bucket,
unreadable or run-id-less metadata — resolves to "allow, and say so." The one thing it
will not do is guess: if it can't tell which stack it's about to publish to, it exits 2
rather than skip, because a skipped check reads exactly like a passing one.

**Overriding it for a deliberate rollback:** the ordinary rollback (`git revert` and
push) needs nothing — a revert is a new commit in a newer run. To re-publish an *older*
build as-is, dispatch a *new* "Build and deploy" run via `workflow_dispatch` at that
ref (its commit has to be on `master`, or the `guard` job refuses it): a new run has a newer run id, so it publishes normally. Re-running the old run
won't work, because a re-run keeps its old run id. Check the **Publish even if a newer
deploy already published** input only if another run may publish while yours waits
its turn. From a laptop, set `ALLOW_OUT_OF_ORDER_PUBLISH=true`. Pinning
`originBucketNameOverride` also bypasses the check, since the metadata file isn't what
gets published in that case.

**Uploads Bucket (Persistent):**

Stores user-uploaded assets and large files.

**Bundles Bucket (Temporary):**

Stores CSS/JS bundles during deployment.

**Fallback Bucket (Optional):**

Direct S3 website serving (not used in production).

**Logs Bucket:**

Stores CloudFront access logs.

Name: `{website-domain}-website-logs`
Format: Parquet
Delivery: CloudWatch Logs infrastructure v2

#### CloudFront Distribution

**Purpose:** Global CDN serving the production site

**Domain Aliases:**

- Production: <www.pulumi.com>
- Testing: <www.pulumi-test.io>

**SSL/TLS:**

- ACM Certificate (us-east-1)
- ARN from Pulumi config
- SNI-only (no dedicated IP)
- Minimum protocol: TLSv1.2_2021

**Origins:**

1. **Main Origin** - S3 website bucket
   - Path: /
   - Origin ID: S3-{bucket-name}
   - Custom origin (website endpoint, not S3 endpoint)

2. **Uploads Origin** - Uploads bucket
   - Path: /uploads
   - Origin ID: uploads-bucket

3. **Registry Origin** - From pulumi/registry stack
   - Path: /registry
   - ALB from stack reference

4. **Answers Origin** - From pulumi/answers stack
   - Path: /answers
   - ALB from stack reference

5. **Guides Origin** - From pulumi/guides stack
   - Path: /guides
   - ALB from stack reference

**Cache Behaviors:**

| Path Pattern | Origin | TTL | Notes |
|--------------|--------|-----|-------|
| Default | S3 Main | 10 min | General content |
| /css/*.css | S3 Main | 1 year | Versioned assets |
| /js/*.js | S3 Main | 1 year | Versioned assets |
| /registry/* | Registry | 30 minutes | Dynamic content, origin-proxied |
| /guides/* | Guides | 30 minutes | Dynamic content, origin-proxied |
| Paths in `infrastructure/marketingWebPaths.ts` (every path listed there) | pulumi/marketing-web | 30 minutes | Origin-proxied; cache key includes Accept for the origin's markdown negotiation |
| /neo-force* | pulumi/marketing-web's NEO FORCE stack (`neoForceStack`) | 30 minutes | Origin-proxied straight to the game's distribution, not through www-site |
| /docs/* | S3 Main | 10 min | Content negotiation for Accept: text/markdown |
| /docs/reference/pkg/dotnet/* | S3 Main | 10 min | CloudFront Function lowercases URI (viewer-request); Lambda@Edge handles redirects (origin-request) |
| /ai* | S3 Main | 1 week | /ai 301s to /product/agents/, /ai/* returns 410 Gone, anything else passes through (Lambda@Edge) |
| /uploads/* | Uploads | 1 hour | User uploads (legacy forwardedValues for CORS) |
| /*/rss.xml | S3 Main | 10 min | Syndication feeds (legacy forwardedValues for CORS) |
| /fonts/* | S3 Main | 1 year | Web fonts |
| /icons/* | S3 Main | 1 hour | Icons |
| /logos/* | S3 Main | 1 hour (browser: 30 minutes) | Logos, including brand logos |
| /fingerprinted/* | S3 Main | 1 year (immutable) | Content-hashed assets |
| /metadata.json | S3 Main | 0 (no cache) | Build metadata |

**Compression:** Enabled (gzip, brotli)

**Origin Shield:** Enabled on the docs (S3 main) origin in `us-west-2` to improve cache hit ratio and reduce origin load. Registry and guides origins have their own CloudFront distributions and should configure Origin Shield in their respective repos.

**Price Class:** All (global distribution)

**Custom Error Responses:**

- 404 → 404.html

**Geo Restrictions:** None

#### WAF WebACL

**Purpose:** Rate limiting to protect CloudFront from bot/scraper abuse

**Toggle:** `enableWaf` stack config (boolean, default `false`)

**Rate limit:** `wafRateLimit` stack config (integer, default `500`). Maximum requests per 5-minute window per IP before WAF blocks the IP. Must be at least 100 (AWS minimum).

**Region:** us-east-1 (required for CloudFront-scoped WebACLs)

**CloudWatch metrics:**

- `cdn-waf` - overall WebACL metrics
- `cdn-waf-rate-limit` - rate-based rule metrics

**Stack export:** `wafWebAclArn` - ARN of the WAF WebACL (undefined when WAF is disabled)

#### Gauge AI traffic export

**Purpose:** Sends the CDN access logs to Gauge, which reports the pages that AI agents request.

**Toggle:** `enableGaugeExport` stack config (boolean, default `false`). Requires `cdnLogDeliverySourceName`, and the `gaugeEndpointUrl` and `gaugeBearerSecret` secret config values. Gauge shows both values under Settings > Integrations > AI Traffic (manual).

**Flow:** CloudFront standard logging (v2) writes JSON records to a CloudWatch log group. A subscription filter invokes a Lambda function, which maps each record onto the Gauge schema and sends the batch to Gauge. Gauge has no CloudFront integration, and CloudFront cannot rename log fields, so the function does the mapping.

**Data sent:** Timestamp, host, path, status, bytes, user agent, and country. Query strings and client IP addresses are not sent.

**Region:** us-east-1 (required for CloudFront log delivery)

**Code:** `infrastructure/gaugeExport.ts` and `infrastructure/gauge-export/`. Run the tests with `yarn --cwd infrastructure test-gauge-export`.

#### Lambda@Edge Functions

**1. Edge Redirects**

**Event Type:** origin-request

**Purpose:** Handle cross-origin redirects at the edge

**Use Cases:**

- Redirect legacy URLs
- Handle cross-repository navigation
- Apply custom routing logic

**Configuration:**

```typescript
const edgeRedirects = new aws.lambda.Function("edge-redirects", {
    runtime: "nodejs22.x",
    handler: "index.handler",
    role: edgeRole.arn,
    code: new pulumi.asset.AssetArchive({
        "index.js": new pulumi.asset.StringAsset(redirectCode)
    })
});
```

**2. AI Redirect and Gone**

**Event Type:** origin-request

**Purpose:** Redirect `/ai` to `/product/agents/` (301) and return 410 Gone for `/ai/*` subpaths

**Applied To:** `/ai` and `/ai/*` paths

**Why:** The /ai page has been replaced by /product/agents/; subpaths are permanently removed

#### CloudFront Functions

**dotnet-lowercase-uri**

**Event Type:** viewer-request

**Purpose:** Normalize incoming URIs for `.NET SDK` docs by lowercasing the path, so that requests with mixed-case paths (e.g., `/docs/reference/pkg/dotnet/Pulumi.Automation/`) resolve to the lowercase S3 keys.

**Applied To:** `/docs/reference/pkg/dotnet/*` (ordered cache behavior)

**Why:** DocFX generates PascalCase filenames by default. The build post-processing step (`scripts/run_docfx.sh`) lowercases all output filenames and internal hrefs. The CloudFront Function ensures that any externally-linked URLs with the original casing still resolve correctly, without maintaining mixed-case files in S3.

**Execution order:** CloudFront Functions run at viewer-request before Lambda@Edge origin-request functions. The URI is lowercased before `dotnetSDKRedirect` in the Lambda@Edge redirect handler evaluates it, which is why that function's regex uses lowercase patterns.

#### Route53 DNS

**Hosted Zone:** From config (<www.pulumi.com> or <www.pulumi-test.io>)

**A Record:**

```typescript
new aws.route53.Record("root-record", {
    zoneId: hostedZoneId,
    name: websiteDomain,
    type: "A",
    aliases: [{
        name: distribution.domainName,
        zoneId: distribution.hostedZoneId,
        evaluateTargetHealth: false
    }]
});
```

**AAAA Record:** IPv6 alias (same as A record)

### Atomic Deployment Process

The atomic deployment strategy ensures zero-downtime deployments with instant rollback capability.

**How It Works:**

1. **Build Phase**

   ```bash
   ./scripts/build-site.sh
   ```

   - Compile assets
   - Generate HTML
   - Optimize CSS
   - Create search index

2. **Create New Bucket**

   ```bash
   ./scripts/sync-and-test-bucket.sh update
   ```

   - Generate unique bucket name with commit SHA
   - Create S3 bucket
   - Configure website hosting
   - Enable public access

3. **Sync Content**

   ```bash
   aws s3 sync public/ s3://{bucket}/ --delete
   ```

   - Upload all files
   - Set content types
   - Apply cache headers

4. **Validate Deployment**

   ```bash
   # Check file count
   aws s3 ls s3://{bucket}/ --recursive | grep index.html | wc -l
   # Must meet minimum threshold (verify specific value in sync-and-test-bucket.sh)
   ```

5. **Run Tests**

   ```bash
   ./scripts/run-browser-tests.sh
   ```

   - Cypress smoke tests
   - Verify critical pages

6. **Update Infrastructure**

   ```bash
   ./scripts/run-pulumi.sh
   ```

   - Checks publish ordering first (`scripts/check-publish-ordering.js`) and aborts on
     production if a newer run has already published — see "Publish-ordering guard"
     under Origin Bucket, above
   - Pulumi reads `origin-bucket-metadata.json`
   - Updates CloudFront origin to new bucket
   - Applies infrastructure changes

7. **Apply Redirects**

   ```bash
   ./scripts/make-s3-redirects.sh
   ```

   - Generate S3 redirect rules
   - Apply to bucket

8. **Clean Up Old Buckets** (Automated)
   - Scheduled cleanup workflow removes buckets older than retention period
   - Keeps recent buckets for potential rollback

**Benefits:**

- **Zero Downtime:** CloudFront continues serving old bucket until new one is ready
- **Instant Rollback:** Revert CloudFront origin to previous bucket (< 1 minute)
- **Validation:** Test new deployment before switching traffic
- **Immutable Deployments:** Each deployment is a complete snapshot
- **Debugging:** Old buckets remain available for comparison

**Rollback Procedures:**

Choose the appropriate method based on the situation:

**Method 1: Git Revert (Primary - Recommended)**

Use this when the issue is caused by recent code/content/configuration changes (most common scenario).

**Prerequisites:** GitHub write access

**Steps:**

```bash
# Find the problematic commit
git log --oneline -10

# Revert it
git revert {commit-sha}

# Push to master
git push origin master
```

The push automatically triggers build and deployment of the reverted code (~10-15 minutes).

**When to use:** Bad code changes, configuration errors, content issues
**Pros:** Simple, automatic, preserves git history, minimal access needed
**Cons:** Takes full build time (~10-15 min)

---

**Method 2: Pin to Previous Bucket (For Infrastructure Issues)**

Use this for faster rollback when the problem isn't in code (e.g., infrastructure issue, broken integration).

**Prerequisites:** Access to Pulumi Cloud (pulumi/docs organization)

**Steps:**

1. Find the previous bucket name:
   - Check GitHub Actions → Previous successful run → Artifacts → `origin-bucket-metadata.json`
   - Bucket format: `www-production-pulumi-docs-origin-{git-sha}`

2. Update Pulumi stack config:
   - Open <https://app.pulumi.com/pulumi/docs/www-production>
   - Go to Settings → Configuration
   - Set `originBucketNameOverride` to the previous bucket name
   - Save

3. Trigger deployment:
   - Go to GitHub → Actions → "Build and deploy" workflow
   - Click "Run workflow" → Select master branch → Run

CloudFront switches origins within 1-2 minutes (no rebuild required).

**When to use:** Infrastructure issues, external service problems, need fast rollback
**Pros:** Very fast (~1-2 min), no rebuild needed
**Cons:** Requires Pulumi Cloud access, doesn't fix code issues

**Note on the publish-ordering guard:** neither Method 1 nor Method 2 is affected by it.
A revert is a new commit in a newer run, and a pinned `originBucketNameOverride` bypasses
the check outright. The only rollback it stops is re-publishing an *older* build as-is —
re-running an earlier "Build and deploy" run. Dispatch a new run at the older ref
instead; it publishes normally because it's the newer run. Check the **Publish even if
a newer deploy already published** input only if another run may publish while yours
waits (or, from a laptop, set `ALLOW_OUT_OF_ORDER_PUBLISH=true`). The failure message
says all of this too, so you don't have to remember it.

**Important:** After the issue is resolved, clear the override to resume normal deployments:

```yaml
# In Pulumi Cloud console, set:
originBucketNameOverride: ""
```

---

**Method 3: Local Pulumi Execution (Advanced)**

For team members with complete local development environment.

**Prerequisites:**

- Pulumi CLI installed
- `PULUMI_ACCESS_TOKEN` environment variable set
- AWS CLI configured with SSO/OIDC
- Repository cloned locally

**Steps:**

```bash
# From repository root
cd infrastructure

# Select the production stack
pulumi stack select www-production

# List available buckets
aws s3 ls | grep pulumi-docs-origin | sort

# Pin to previous bucket
pulumi config set originBucketNameOverride {previous-bucket-name}

# Deploy (updates CloudFront only, no rebuild)
pulumi up

# Later: Clear override to resume normal deployments
pulumi config set originBucketNameOverride ""
pulumi up
```

**Rollback Time:** 1-2 minutes for CloudFront origin switch

### Redirect Management

The docs site uses three complementary redirect strategies.

#### 1. Hugo Aliases (Preferred for Doc Pages)

**When to Use:** Moving or renaming Hugo content files

**How It Works:**

Add `aliases` to frontmatter:

```yaml
---
title: New Page Title
aliases:
- /old/path/to/page/
- /another/old/path/
---
```

Hugo generates meta-refresh HTML pages at old paths:

```html
<!DOCTYPE html>
<html>
<head>
  <meta http-equiv="refresh" content="0; url=/new/path/">
  <meta name="robots" content="noindex">
</head>
</html>
```

**Verification:**

Use scripts in `scripts/alias-verification/`:

```bash
# After moving files
cd scripts/alias-verification
npm install
node verify-aliases.js
```

**Pros:**

- Automatic (Hugo handles it)
- Preserves SEO (meta-refresh + robots tag)
- No infrastructure changes needed

**Cons:**

- Not true 301 redirects (but search engines understand meta-refresh)
- Requires page to exist in Hugo content

#### 2. S3 Bucket Redirects (for Generated Content)

**When to Use:** Redirecting non-Hugo content (generated docs, CLI references)

**How It Works:**

Add redirect rules to text files in `scripts/redirects/`:

```
# scripts/redirects/neo-redirects.txt
source-path|destination-url
docs/old/path/index.html|/docs/new/path/
```

**Format:** `source-path|destination-url`

**Script:** `scripts/make-s3-redirects.sh`

**Process:**

1. Read redirect files from `scripts/redirects/*.txt`
2. Convert to S3 redirect rules
3. Apply to S3 bucket via website configuration

**S3 Redirect Rule:**

```xml
<RoutingRule>
  <Condition>
    <KeyPrefixEquals>docs/old/path/index.html</KeyPrefixEquals>
  </Condition>
  <Redirect>
    <HostName>www.pulumi.com</HostName>
    <ReplaceKeyWith>docs/new/path/</ReplaceKeyWith>
    <HttpRedirectCode>301</HttpRedirectCode>
  </Redirect>
</RoutingRule>
```

**Pros:**

- True 301 redirects
- Works for any path
- No Hugo involvement

**Cons:**

- Must be manually added to redirect files
- Deployed per bucket (atomic deployment limitation)

#### 3. Lambda@Edge Redirects (for Cross-Origin)

**When to Use:** Redirecting between different origins (docs → registry, etc.)

**How It Works:**

Lambda function intercepts requests at CloudFront edge:

```javascript
exports.handler = async (event) => {
    const request = event.Records[0].cf.request;
    const uri = request.uri;

    // Redirect /ai or /ai/ to /product/agents/.
    if (uri === '/ai' || uri === '/ai/') {
        return {
            status: '301',
            statusDescription: 'Moved Permanently',
            headers: {
                location: [{ key: 'Location', value: '/product/agents/' }],
                'cache-control': [{ key: 'Cache-Control', value: 'max-age=604800' }],
            },
        };
    }

    // All other /ai/* subpaths return 410 Gone.
    return {
        status: '410',
        statusDescription: 'Gone',
        headers: {
            'cache-control': [{ key: 'Cache-Control', value: 'max-age=604800' }],
            'content-type': [{ key: 'Content-Type', value: 'text/plain' }],
        },
    };
};
```

**Deployment:** Managed in `infrastructure/index.ts`

**Pros:**

- Works across origins
- True 301 redirects
- Lowest latency (executes at edge)

**Cons:**

- Requires code deploy
- More complex to maintain

#### Redirect Strategy Decision Tree

```
Is the file managed by Hugo?
├─ Yes → Use Hugo aliases
└─ No → Is it same origin?
    ├─ Yes → Use S3 redirects
    └─ No → Use Lambda@Edge
```

### Security Headers

Production CloudFront distribution applies security headers via response headers policy:

**Headers Applied:**

- `Strict-Transport-Security: max-age=31536000; includeSubDomains`
- `X-Frame-Options: DENY`
- `Content-Security-Policy: frame-ancestors 'self' *.learnworlds.com academy.pulumi.com`
- `X-XSS-Protection: 1; mode=block`
- `X-Content-Type-Options: nosniff`
- `Referrer-Policy: strict-origin-when-cross-origin`

### Content negotiation (markdown)

A CloudFront Function (`markdown-negotiation`) enables content negotiation for documentation pages:

- **Trigger:** Viewer-request stage on `/docs/*` paths
- **Behavior:** When a request includes `Accept: text/markdown`, the function rewrites the URI from `/docs/path/index.html` to `/docs/path/index.md`
- **Cache:** The rewritten URI becomes the cache key, so HTML and markdown responses are cached separately
- **Response headers:** A `DocsResponseHeadersPolicy` adds `Vary: Accept` to docs responses, ensuring caches distinguish between HTML and markdown requests
- **TTL:** Docs paths use a 5-minute default TTL

**Infrastructure:** `infrastructure/cloudfrontFunctions.ts`

### Environment-Specific Configuration

#### Production (<www.pulumi.com>)

**File:** `Pulumi.www-production.yaml`

```yaml
config:
  aws:region: us-west-2
  www.pulumi.com:addSecurityHeaders: "true"
  www.pulumi.com:doEdgeRedirects: "true"
  www.pulumi.com:websiteDomain: www.pulumi.com
  www.pulumi.com:websiteLogsBucketName: www-prod.pulumi.com-website-logs
  www.pulumi.com:hostedZone: www.pulumi.com
  www.pulumi.com:registryStack: pulumi/registry/production
  www.pulumi.com:guidesStack: pulumi/guides/production
  www.pulumi.com:answersStack: pulumi/answers/production
  www.pulumi.com:cdnLogDeliverySourceName: CreatedByCloudFront-E3PRSXO1BZJEEY
  www.pulumi.com:enableWaf: "true"
  www.pulumi.com:wafRateLimit: "500"
  www.pulumi.com:enableDataWarehouseAccess: "true"
  www.pulumi.com:certificateArn: arn:aws:acm:us-east-1:388588623842:certificate/...
```

#### Testing (<www.pulumi-test.io>)

**File:** `Pulumi.www-testing.yaml`

```yaml
config:
  aws:region: us-west-2
  www.pulumi.com:addSecurityHeaders: "true"
  www.pulumi.com:doEdgeRedirects: "true"
  www.pulumi.com:websiteDomain: www.pulumi-test.io
  www.pulumi.com:websiteLogsBucketName: pulumi-test-io-website-logs
  www.pulumi.com:hostedZone: www.pulumi-test.io
  www.pulumi.com:registryStack: pulumi/registry/testing
  www.pulumi.com:guidesStack: pulumi/guides/testing
  www.pulumi.com:answersStack: pulumi/answers/testing
  www.pulumi.com:certificateArn: arn:aws:acm:us-east-1:571684982431:certificate/...
```

---

## Testing Strategy

The repository employs multiple testing strategies to ensure quality and reliability.

### Linting and Formatting

#### Markdown Linting

**Tool:** Custom markdown linter

**Configuration:** Cascading configuration using `.markdownlint-base.json` at the root and optional `.markdownlint.json` files in subdirectories.

**Rules Enforced:**

- Heading levels increment by one
- No trailing spaces
- Proper list formatting
- Code block language specification
- No bare URLs (must use markdown links)

**Usage:**

```bash
make lint
```

**Script:** `scripts/lint/lint-markdown.js`

#### Markdown output linting

**Tool:** markdownlint-cli2

The markdown output files (generated by the markdown output format) are linted separately from source markdown.

**Configuration:** `.markdownlint-cli2-markdown-output.jsonc`

**Pipeline:**

1. `scripts/join-markdown-lines.js` — Joins soft-wrapped paragraph lines into single lines while preserving code blocks, frontmatter, and block-level elements
1. `markdownlint-cli2 --fix` — Auto-fix common issues
1. `markdownlint-cli2` — Validate (fail on remaining issues)

**Usage:**

```bash
make lint-markdown
```

#### Code Formatting

**Tool:** Prettier

**Scope:**

- Markdown files
- JavaScript/TypeScript
- JSON files
- YAML files

**Usage:**

```bash
# Check formatting
make lint

# Auto-fix
make format
```

**Configuration:** `.prettierrc.json`

**Ignore rules:** `.prettierignore`, unioned with `.gitignore`. `make lint`,
`make format`, and `make ensure` invoke prettier through `scripts/prettier.sh`,
which concatenates the two lists into a temporary root-level ignore file and
passes it as `--ignore-path`. Prettier does not read `.gitignore` on its own,
and `--ignore-path` takes a single file on v2.x, so without this every runtime
artifact needs an entry in both lists -- and a missed one turns an untracked
scratch file into a `make lint` failure. **A new generated or scratch file only
needs a `.gitignore` entry.**

**Version:** Prettier v2.8.8

**Why v2.x Instead of v3.x:**

We intentionally use Prettier v2.x instead of the newer v3.x due to significant performance regressions:

- **Prettier v2.x performance:** ~4 seconds for full repository lint
- **Prettier v3.x performance:** ~28 seconds for full repository lint (6x slower)
- **Root cause:** Prettier v3.x performs 45% more filesystem operations for config resolution, checking 33 .editorconfig files across node_modules directories

**Impact on Workflows:**

- **Local commits:** Fast (1-2 seconds) thanks to `lint-staged` checking only changed files
- **CI full lint:** Fast (~16 seconds total) thanks to v2.x performance
- **Git hooks:** Pre-commit hooks run `lint-staged` instead of full `make lint` for speed

**When to Upgrade:**

We will consider upgrading to Prettier v3.x when:

1. The Prettier team addresses the config resolution performance issues
2. Full repository linting with v3.x approaches v2.x performance (<10 seconds)
3. Benefits of v3.x features outweigh the performance cost

See [Prettier's CLI Performance Deep Dive](https://prettier.io/blog/2023/11/30/cli-deep-dive) for details on the performance characteristics.

#### Trailing Space Removal

Remove trailing spaces from files:

```bash
sed -i '' 's/[[:space:]]*$//' file1.md file2.md
```

### Browser Testing

#### Cypress Tests

**Location:** `cypress/integration/`

**Tests:**

- Smoke tests on deployed sites
- Critical path verification (homepage, docs, registry)
- Form submissions
- Search functionality
- Navigation menus

**Execution:**

```bash
# Local
npx cypress open

# CI
./scripts/run-browser-tests.sh
```

**CI Integration:**

Runs automatically in:

- `pull-request.yml` (PR builds)
- `build-and-deploy.yml` (production deployments)

**Artifacts:**

Video recordings archived in GitHub Actions artifacts on failure.

**Typical Duration:** 3-5 minutes

### Post-Deployment Health Checks

After Pulumi updates complete, automated health checks validate the deployed site using curl-based tests.

**Workflow:** `.github/workflows/post-deployment-health-check.yml`

**Implementation:** Inline bash script using curl (no external dependencies or repository checkout required)

**What it checks:**

- Core pages (homepage, docs, registry)
- SDK documentation endpoints (Node.js, Python, .NET, Java)
- High-traffic documentation pages
- Section landing pages (blog, what-is, case studies, tutorials, templates, events, community)
- Crawler endpoints (robots.txt, sitemap.xml)
- Lambda@Edge redirect functionality
- Soft 404s: a page that returns HTTP 200 but whose body is actually the site's 404 page is treated as a failure, not a pass
- Multi-POP vantage points: a small set of canary paths (`/`, `/docs/`, `/registry/`) is also checked directly against several distinct CloudFront edge locations (resolved via DNS-over-HTTPS with EDNS Client Subnet hints), not just the single edge the GitHub Actions runner happens to hit. Each result logs its `x-amz-cf-pop` so a partial, edge-scoped failure is visible and attributable to a specific POP, not just a single pass/fail signal. A failing vantage point is retried once before it is counted as a failure. If fewer than two distinct edge IPs can be resolved, this pass is skipped with a warning rather than failing the build on a third-party DNS dependency it does not control

**When it runs:**

- Automatically after `build-and-deploy.yml` or `testing-build-and-deploy.yml` completes successfully
- Can be manually triggered via GitHub Actions UI
- Can be scheduled (add `schedule` trigger to workflow)

**On failure:**

- Dedicated Slack notification sent to #docs-ops (production) or #docs-ops-test (testing)
- Notification includes deployment info, commit SHA, and link to logs
- Health check workflow marked as failed in GitHub Actions
- Deployment workflow remains marked as successful (separation of concerns)

### Local testing

```bash
# Test individual endpoint
curl -s -o /dev/null -w "%{http_code}\n" -L https://www.pulumi.com/docs

# Test redirect
curl -s -o /dev/null -w "%{http_code}|%{redirect_url}\n" https://www.pulumi.com/docs/intro/cloud-providers/aws/
```

### Adding new checks

Edit `.github/workflows/post-deployment-health-check.yml` and add calls to:

- `check_endpoint` function for page availability checks (expects 200 status and a body that is not the site's 404 page)
- `check_redirect` function for Lambda@Edge redirect tests (expects 301 with location match)
- `CANARY_PATHS` array in the multi-POP pass for additional paths to check across CloudFront edge locations (in addition to the single-vantage `check_endpoint` calls)

### Example Program Testing

**Purpose:** Validate that all code examples are functional

**Programs Tested:** ~425 programs in `/static/programs/`

**Languages:**

- TypeScript
- Python
- Go
- C# (.NET)
- Java
- YAML

**Cloud Providers:**

- AWS
- Google Cloud
- Azure
- Kubernetes
- Digital Ocean

**Test Script:** `scripts/programs/test.sh`

**Process:**

1. For each program directory:
   - Install dependencies
   - Run `pulumi preview` (verify no errors)
   - Check output for expected resources

2. Multi-cloud authentication:
   - AWS via OIDC
   - GCP via workload identity
   - Azure via service principal

**Usage:**

```bash
# Test all programs
make test

# Test specific program
ONLY_TEST="aws-s3-bucket-typescript" ./scripts/programs/test.sh
```

**CI Execution:**

- **scheduled-test.yml**: Daily at 8 AM UTC (full test suite)
- **pull-request.yml**: On PRs (quick validation with limited scope)

**Typical Duration (based on historical runs):** 2-2.5 hours (scheduled runs with full test suite), 3-5 minutes (PR runs with limited scope)

> **Note:** The repository contains ~425 program directories.

### Link Checking

**Purpose:** Prevent broken links in documentation

**Script:** `scripts/link-checker/check-links.sh`

**Process:**

1. Crawl production site (<www.pulumi.com>)
2. Check all links (internal and external)
3. Report:
   - 404 Not Found
   - Timeout
   - Invalid SSL

**Types of Links Checked:**

- Internal documentation links
- External reference links
- Images and assets
- Anchors (# fragments)

**Usage:**

```bash
make check_links
```

**CI Execution:** Daily at 3 PM UTC via `check-links.yml`. In CI the results
are enriched with real-404 server-log hits from the reader-signals export
(`scripts/link-checker/merge-404-signal.py`) before triage, so the highest
reader-impact breakage is fixed first.

**Output:** Report posted to Slack

### Search Validation

**Purpose:** Ensure search index integrity

**Script:** `scripts/search/check-urls.sh`

**Process:**

1. Query Algolia search index
2. Extract all indexed URLs
3. Verify each URL is accessible (HTTP 200)
4. Report broken URLs

**Why It Matters:** Prevents search results from linking to 404 pages, which hurts user experience and SEO.

**Usage:**

```bash
make check_search_urls
```

**CI Execution:** Daily at 3 PM UTC via `check-search-urls.yml`

### Performance Monitoring

**Tool:** Lighthouse CI

**Pages Monitored:**

- Homepage (<www.pulumi.com>)
- Product page (/product/)
- Pricing (/pricing/)
- Get started wizard (/up/)
- Documentation concepts (/docs/intro/concepts/resources/)
- Registry (/registry/)
- Registry package (/registry/packages/aws/api-docs/s3/bucket/)

**Metrics:**

- **Performance:** Page load speed, time to interactive
- **Accessibility:** WCAG compliance, ARIA labels
- **Best Practices:** HTTPS, console errors, security
- **SEO:** Meta tags, structured data, indexability

**Thresholds:**

Configurable in Lighthouse CI configuration. Typical thresholds:

- Performance: > 90
- Accessibility: > 95
- Best Practices: > 95
- SEO: > 95

**Usage:**

```bash
# Local
npm install -g @lhci/cli
lhci autorun
```

**CI Execution:** Daily at 3 PM UTC via `check-lighthouse.yml`

**Output:** Lighthouse reports with scores and recommendations

---

## Environment Management

The Pulumi docs infrastructure operates across multiple environments for different purposes.

### Production Environment

**Domain:** <www.pulumi.com>

**AWS Account:** 388588623842

**Region:** us-west-2

**Pulumi Stack:** `www-production`

**CloudFront Distribution:** E3PRSXO1BZJEEY

**Deployment Triggers:**

- Push to `master` branch
- Scheduled: Daily at 6 AM Eastern (7 AM during DST), noon Pacific (1 PM during DST)
- Manual via workflow_dispatch

**S3 Bucket Pattern:**

```
www-production-pulumi-docs-origin-{git-sha}
```

**Search Index:** Production Algolia index (appId: OCCYMHQD)

**Logs:** CloudWatch Logs, S3 logs bucket

**Access:**

- Developers: Via Pulumi organization
- CI/CD: Via OIDC role `arn:aws:iam::388588623842:role/ContinuousDelivery`

### Testing Environment

**Domain:** <www.pulumi-test.io>

**AWS Account:** 571684982431

**Region:** us-west-2

**Pulumi Stack:** `www-testing`

**Purpose:**

- Validate infrastructure changes before production
- Parallel testing environment
- PR preview deployments

**Deployment Triggers:**

- Push to `master` branch
- Manual via workflow_dispatch

**S3 Bucket Pattern:**

```
www-testing-pulumi-docs-origin-{identifier}
```

**Differences from Production:**

- Separate AWS account
- Separate CloudFront distribution
- Separate search indices
- Less restrictive security policies (for testing)
- Slack alerts go to `docs-ops` channel (same as production)

### PR Preview Environments

**Purpose:** Per-PR preview sites for reviewing changes

**AWS Account:** 571684982431 (Testing)

**URL Pattern:**

```
http://www-testing-pulumi-docs-origin-pr-{PR_NUMBER}-{SHA}.s3-website.us-west-2.amazonaws.com
```

**Lifecycle:**

1. **Created:** On first PR commit
2. **Updated:** On subsequent commits
3. **Deleted:** When PR is closed

**Characteristics:**

- Direct S3 website hosting (no CloudFront)
- Ephemeral (deleted after PR closes)
- No custom domain
- Limited search indexing

**Bucket Naming:**

```
www-testing-pulumi-docs-origin-pr-123-abc1234
```

**Cleanup:** Automated via `pr-closed.yml` workflow

### Dev Stacks

**Purpose:** Personal development and testing stacks

**Who Can Use:** Pulumi organization members

**Naming:** `dev-{username}`

**Usage:**

```bash
# Create dev stack
pulumi stack init dev-myname

# Deploy
pulumi up

# Destroy
pulumi destroy
```

**Benefits:**

- Test infrastructure changes without affecting production or testing
- Personal sandbox environment
- Full CloudFront distribution (not just S3)

**Costs:** Developer is responsible for cleaning up

### Environment Variables

Critical environment variables used across all environments:

#### Build Variables

| Variable | Purpose | Example |
|----------|---------|---------|
| `ASSET_BUNDLE_ID` | Asset versioning | `abc1234` or `pr-123-abc1234` |
| `CSS_BUNDLE_ID` | CSS versioning | Same as ASSET_BUNDLE_ID |
| `REL_CSS_BUNDLE` | CSS path for Hugo | `/css/styles.abc1234.css` |
| `REL_JS_BUNDLE` | JS path for Hugo | `/js/bundle.min.abc1234.js` |
| `HUGO_BASEURL` | Site base URL | `https://www.pulumi.com/` |
| `DEPLOYMENT_ENVIRONMENT` | Environment name | `production` or `testing` |
| `NODE_OPTIONS` | Node.js memory | `--max_old_space_size=8192` |

#### AWS Variables

| Variable | Purpose | Source |
|----------|---------|--------|
| `AWS_REGION` | AWS region | Pulumi config |
| `AWS_ACCESS_KEY_ID` | AWS credentials | OIDC (temporary) |
| `AWS_SECRET_ACCESS_KEY` | AWS credentials | OIDC (temporary) |
| `AWS_SESSION_TOKEN` | AWS credentials | OIDC (temporary) |
| `CDN_PULUMI_URN` | CloudFront URN | Pulumi stack output |

#### Pulumi Variables

| Variable | Purpose | Source |
|----------|---------|--------|
| `PULUMI_ACCESS_TOKEN` | Pulumi API access | Pulumi ESC |
| `PULUMI_STACK_NAME` | Current stack | Workflow config |
| `PULUMI_CONFIG_PASSPHRASE` | Stack encryption | Not used (ESC) |

#### External Service Variables

| Variable | Purpose | Source |
|----------|---------|--------|
| `ALGOLIA_APP_ID` | Search app ID | Pulumi ESC |
| `ALGOLIA_APP_ADMIN_KEY` | Search admin key | Pulumi ESC |
| `SLACK_WEBHOOK_URL` | Notifications | Pulumi ESC |
| `GITHUB_TOKEN` | GitHub API | GitHub Actions |

#### Feature Flags

| Variable | Purpose | Values |
|----------|---------|--------|
| `NOBUILD` | Skip repo rebuilds | `1` or unset |
| `ONLY_TEST` | Test single program | Program name |

### Pulumi ESC Integration

**What is Pulumi ESC?**

Pulumi ESC (Environments, Secrets, and Configuration) is a centralized secrets and config management service.

**Why Use It?**

- No static credentials in GitHub
- OIDC authentication for AWS
- Dynamic credential generation
- Audit logging
- Centralized secret rotation

**GitHub Actions Integration:**

```yaml
- uses: pulumi/esc-action@v1
  with:
    organization: pulumi
    environment: github-secrets/pulumi-docs
  env:
    PULUMI_ACCESS_TOKEN: ${{ secrets.PULUMI_ACCESS_TOKEN }}
```

**What It Provides:**

All secrets and config for:

- AWS credentials (via OIDC)
- Pulumi tokens
- Algolia keys
- Slack webhooks
- GCP credentials
- Azure credentials

**No Hardcoded Secrets:** All sensitive values retrieved dynamically at runtime.

---

## Troubleshooting

Common issues and their solutions.

### Build Issues

#### Hugo Version Mismatch

**Symptom:** Build fails with Hugo errors

**Solution:**

```bash
# Check Hugo version
hugo version

# Should match the pinned version
./scripts/hugo-version.sh

# Update if different
mise install

# Verify every restatement of the pin agrees (also part of `make lint`)
./scripts/hugo-version.sh --check
```

> **Note:** CI installs exactly the pinned version through `.github/actions/setup-hugo`, which fails the job if the installed Hugo doesn't match. Version mismatches cause template compatibility issues.

#### Node.js Memory Issues

**Symptom:** Build fails with "JavaScript heap out of memory"

**Solution:**

```bash
# Increase Node.js memory
export NODE_OPTIONS="--max_old_space_size=8192"

# Or in package.json scripts:
"build": "NODE_OPTIONS='--max_old_space_size=8192' webpack"
```

#### Dependency Installation Failures

**Symptom:** `make ensure` fails with peer dependency errors

**Solution:**

TypeDoc peer dependency warnings are expected and safe to ignore:

```
npm WARN ERESOLVE overriding peer dependency
npm WARN While resolving: typedoc-plugin-script-inject@2.0.0
```

Real errors look different (missing packages, network timeouts). If you see those:

```bash
# Clear cache and retry
make clean
yarn cache clean
make ensure
```

#### Asset Compilation Errors

**Symptom:** Webpack build fails

**Solution:**

```bash
# Check theme dependencies
cd theme
yarn install

# Rebuild assets
yarn run build

# Check for TypeScript errors
yarn run tsc --noEmit
```

#### Missing Environment Variables

**Symptom:** Build fails with "undefined environment variable"

**Solution:**

Check that required variables are set:

```bash
# For local builds
export ASSET_BUNDLE_ID=$(git rev-parse --short HEAD)
export CSS_BUNDLE_ID=$ASSET_BUNDLE_ID

# For CI/CD, check Pulumi ESC configuration
pulumi config -s www-production
```

### Deployment Issues

#### S3 Bucket Creation Failures

**Symptom:** "Bucket already exists" or permission errors

**Cause:** Bucket name collision or insufficient permissions

**Solution:**

```bash
# Check if bucket exists
aws s3 ls | grep pulumi-docs-origin

# If exists from failed deployment, delete it
aws s3 rb s3://{bucket-name} --force

# Check AWS credentials
aws sts get-caller-identity

# Should show role: ContinuousDelivery
```

#### CloudFront Cache Issues

**Symptom:** Changes not visible on production site

**Cause:** CloudFront cache serving old content

**Solution:**

```bash
# Create cache invalidation
aws cloudfront create-invalidation \
  --distribution-id E3PRSXO1BZJEEY \
  --paths "/*"

# Check invalidation status
aws cloudfront get-invalidation \
  --distribution-id E3PRSXO1BZJEEY \
  --id {invalidation-id}
```

> **Note:** Invalidations take 5-15 minutes to propagate globally.

#### Lambda@Edge Propagation Delays

**Symptom:** Edge functions not executing after deployment

**Cause:** Lambda@Edge replication to edge locations takes time

**Timeline:**

- Code update: Immediate
- Replication to edges: 5-30 minutes
- Full propagation: Up to 1 hour

**Verification:**

```bash
# Check function version
aws lambda get-function \
  --function-name edge-redirects \
  --region us-east-1

# Lambda@Edge must be in us-east-1
```

**Solution:** Wait for propagation or test from different edge location.

#### Pulumi State Conflicts

**Symptom:** "Another update is currently in progress"

**Cause:** Concurrent Pulumi operations or orphaned locks

**Solution:**

```bash
# Check for in-progress operations
pulumi stack -s www-production

# Cancel orphaned updates (if safe)
pulumi cancel -s www-production

# If persistent, check Pulumi service console
# https://app.pulumi.com/pulumi/docs/www-production
```

#### Search Index Update Failures

**Symptom:** Search returns old results

**Cause:** Algolia indexing failed or timed out

**Solution:**

```bash
# Manual index update
make ci_update_search_index

# Check Algolia dashboard
# https://www.algolia.com/apps/OCCYMHQD/

# Verify index settings
node scripts/search/check-settings.js
```

### Test Failures

#### Example Program Test Failures

**Symptom:** `make test` fails for specific programs

**Debug:**

```bash
# Run single test with verbose output
ONLY_TEST="aws-s3-bucket-typescript" \
PULUMI_VERBOSE_LOGGING=true \
./scripts/programs/test.sh

# Check for common issues:
# - Missing cloud credentials
# - Outdated dependencies
# - API changes

# Update dependencies
cd static/programs/aws-s3-bucket-typescript
npm update
```

#### Cypress Browser Test Failures

**Symptom:** Browser tests fail in CI but pass locally

**Common Causes:**

- Timing issues (page not loaded)
- Environment differences (URLs, auth)
- Flaky tests (random failures)

**Debug:**

```bash
# View video artifacts in GitHub Actions
# Artifacts > browser-test-videos.zip

# Run locally with same baseURL
CYPRESS_BASE_URL=http://bucket.s3-website.amazonaws.com \
npx cypress run
```

**Fix:**

```javascript
// Add explicit waits
cy.get('.element').should('be.visible');
cy.wait('@apiCall');

// Increase timeout
cy.get('.element', { timeout: 10000 });
```

#### Link Checking Failures

**Symptom:** `make check_links` reports broken links

**Triage:**

1. **Internal links:** Usually due to moved/deleted pages
   - Check if file was moved → add alias
   - Check if intentionally deleted → update linking pages

2. **External links:** May be temporary outages
   - Verify in browser
   - Check if domain changed
   - Consider link rot (archive.org)

3. **Anchors:** Fragment not found
   - Verify heading exists
   - Check for typos in anchor
   - Hugo auto-generates slugs (spaces → hyphens, lowercase)

**Fix:**

```bash
# Find pages linking to broken URL
grep -r "broken-url" content/

# Update or remove links
```

#### Lighthouse Performance Failures

**Symptom:** Performance score drops below threshold

**Common Causes:**

- Large images not optimized
- JavaScript bundle size increased
- Render-blocking resources
- Third-party scripts

**Debug:**

```bash
# Run Lighthouse locally
npx @lhci/cli@latest autorun --url=https://www.pulumi.com

# Analyze bundle size
cd theme
yarn run webpack-bundle-analyzer

# Check image sizes
find static/images -type f -size +500k
```

**Fix:**

- Optimize images (compress, WebP format)
- Code split large bundles
- Lazy load images
- Defer non-critical JavaScript

### Debug Commands

#### Check Site Health

```bash
# Verify site is accessible
curl -I https://www.pulumi.com

# Check specific page
curl -I https://www.pulumi.com/docs/

# Check S3 bucket
aws s3 ls s3://www-production-pulumi-docs-origin-abc1234/

# Test S3 website directly
curl -I http://www-production-pulumi-docs-origin-abc1234.s3-website.us-west-2.amazonaws.com
```

#### Check CloudFront

```bash
# Get distribution details
aws cloudfront get-distribution --id E3PRSXO1BZJEEY

# List cache behaviors
aws cloudfront get-distribution-config --id E3PRSXO1BZJEEY \
  | jq '.DistributionConfig.CacheBehaviors'

# Check origin configuration
aws cloudfront get-distribution-config --id E3PRSXO1BZJEEY \
  | jq '.DistributionConfig.Origins'
```

#### Check Pulumi Stack

```bash
# View stack outputs
pulumi stack output -s www-production

# View configuration
pulumi config -s www-production

# View recent updates
pulumi stack history -s www-production

# View resources
pulumi stack -s www-production
```

#### Check Logs

**GitHub Actions Logs:**

- Navigate to Actions tab
- Select workflow run
- View job logs

**CloudWatch Logs:**

```bash
# Lambda@Edge logs are in region where function executed
# Check multiple regions

aws logs tail /aws/lambda/us-east-1.edge-redirects --follow
```

**S3 Access Logs:**

```bash
# Download logs
aws s3 sync s3://www-prod.pulumi.com-website-logs/ ./logs/

# Analyze with AWS Athena (if configured)
```

---

## Infrastructure Change Review

When reviewing infrastructure changes (`infrastructure/`, `package.json`, webpack config, Lambda@Edge, CloudFront), identify potential risks that require human attention. This section provides guidance on common issues to flag during review.

### Key Risk Areas

**Lambda@Edge Bundling Issues:**

Lambda@Edge failures are often caused by bundling problems that aren't caught until runtime:

- **ESM/CommonJS incompatibility**: ESM-only packages (e.g., `url-pattern` >=7.0.0) break if webpack is misconfigured
- **Webpack config changes**: Changes to `output.module` or `experiments.outputModule` can break bundling
- **Dynamic imports**: `import()` statements may not work in Lambda@Edge runtime
- **Bundle size**: Lambda@Edge has strict limits (1MB compressed, 50MB uncompressed)

**What to flag in reviews:**

- Dependency updates that affect webpack, babel, or bundlers (especially major versions)
- Changes to webpack configuration files
- New dependencies in `package.json` used by Lambda@Edge code
- Changes to `infrastructure/index.ts` (Lambda@Edge function code)

**CloudFront Distribution Changes:**

- **Redirect logic**: Changes to redirect handling may break existing URLs
- **Cache behavior**: Modified cache settings require invalidation
- **Lambda associations**: Changes to CloudFront-Lambda event types must be coordinated

**Deployment Risks:**

- **High risk** (affects all users immediately): Lambda@Edge, CloudFront, WAF, DNS changes
- **Medium risk** (affects next deployment): Build system, dependency updates
- **Low risk** (limited scope): Documentation, scripts

**Dependency Updates:**

Large batches of dependency updates (especially Dependabot PRs with 20+ updates) increase risk:

- Flag webpack/bundler updates for testing against Lambda@Edge bundling
- Flag major version bumps for changelog review
- Suggest splitting build tool updates into separate PRs

### Testing & Validation

**For human reviewers to verify:**

- Changes tested on pulumi-test.io staging environment
- Lambda@Edge execution tested manually (not just deployment)
- Critical pages return expected status codes (not 503/500)
- CloudWatch logs checked for Lambda@Edge errors (logs appear in edge regions)

### Resources

- Lambda@Edge limits: <https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/lambda-requirements-limits.html>
- Lambda@Edge code: `infrastructure/index.ts`
- CloudWatch logs: Edge regions (not us-east-1)

---

## Maintenance Tasks

Regular maintenance tasks to keep the infrastructure healthy and cost-effective.

### Bucket Cleanup

#### Automated Cleanup

**Workflows:**

- `bucket-cleanup.yml` (production)
- `bucket-cleanup-testing.yml` (testing)

**Schedule:** Daily at 3:00 PM UTC

**Process:**

1. List all origin buckets
2. Identify buckets older than retention period (typically 7 days)
3. Delete old buckets and contents
4. Clean up metadata in AWS Parameter Store
5. Report cleanup results

**Retention Policy:**

Retains 10 buckets beyond the currently deployed bucket (count-based, not time-based).

Configured in `scripts/list-recent-buckets.sh`:

```bash
buckets_to_retain=10
```

**Why It Matters:** Old buckets accumulate quickly (1 per deployment), costing money and cluttering AWS console.

#### Manual Cleanup

**List recent buckets:**

```bash
./scripts/list-recent-buckets.sh

# Output:
# www-production-pulumi-docs-origin-abc1234 (2 days old)
# www-production-pulumi-docs-origin-def5678 (5 days old)
# www-production-pulumi-docs-origin-ghi9012 (10 days old) ← Cleanup candidate
```

**Delete specific bucket:**

```bash
# Delete bucket and contents
aws s3 rb s3://bucket-name --force

# Verify deletion
aws s3 ls | grep bucket-name
```

**Bulk cleanup:**

```bash
# Delete all buckets older than 30 days
./scripts/ci-bucket-cleanup.sh --days 30
```

### Dependency Updates

#### Node.js Dependencies

**Locations:**

- Root `package.json`
- `theme/package.json`
- `theme/stencil/package.json`
- `infrastructure/package.json`
- `infrastructure/versioned-docs/package.json`

**Update Process:**

```bash
# Check for outdated packages and pick updates interactively
yarn upgrade-interactive

# Update a specific package
yarn up package-name

# Run tests
make test

# Commit changes
git add package.json yarn.lock
git commit -m "Update Node.js dependencies"
```

**Automation:** Dependabot creates PRs for dependency updates monthly, with a 7-day `cooldown` on version updates (security updates skip it), which also clears Yarn's rule against installing a version published less than a day ago.

**Yarn's guardrails.** `make lint` runs `scripts/check-yarn-lockfiles.js`, which keeps Yarn's settings and lockfiles the way they're committed:

- **Install scripts are off** (`enableScripts: false`). A dependency that needs its `postinstall` (today `cypress` and `puppeteer`) gets `"built": true` under `dependenciesMeta` in its project's `package.json`, and a line in `ALLOWED_BUILT`. Yarn prints `YN0004` for a new package whose script was skipped; decide whether it needs one, and set `"built": true` or `"built": false` to say so.
- **Every lockfile entry needs a checksum.** Platform-specific packages (lockfile entries with `conditions:`) usually get none, so a missing checksum is allowed only for the names in `scripts/yarn-conditional-packages.txt`. When a dependency brings in a new platform-specific package, add its name there in the same PR.
- **`.yarnrc.yml` and Yarn's environment are fixed.** Changing a setting, setting a `YARN_*` variable in a workflow or script, or letting another dependency run its install scripts means editing `ALLOWED_YARNRC`, `ALLOWED_ENV` or `ALLOWED_BUILT` in the check.
- **Upgrading Yarn:** run `yarn set version <x.y.z>`, compare the new `.yarn/releases/yarn-<x.y.z>.cjs` with `bin/yarn.js` in `@yarnpkg/cli-dist@<x.y.z>` on npm, and update `YARN_RELEASE` in the check.

#### Hugo Version Updates

The Hugo version is pinned once, in `mise.toml`. Workflows install it through `.github/actions/setup-hugo` and `scripts/ensure.sh` checks against it, both via `scripts/hugo-version.sh`, so no workflow restates the version.

**Files to Update:**

1. `mise.toml`: both Hugo lines (`hugo = { version = "X.Y.Z" ... }` for Linux and `"asdf:NeoHsu/asdf-hugo" = { version = "extended_X.Y.Z" ... }` for macOS)
1. `.devcontainer/devcontainer.json`: the Hugo feature's `version` (plain JSON, so it can't read the pin)

**Process:**

```bash
# Edit the files above, then confirm every restatement agrees (also part of `make lint`)
./scripts/hugo-version.sh --check

# Test locally
mise install
make clean
make ensure
make build

# Test in PR before merging
```

#### SDK Documentation Tools

**TypeDoc:**

```bash
# Check current version
npm list typedoc

# Update
yarn add --dev typedoc@latest typedoc-plugin-script-inject@latest

# Regenerate docs locally to verify
NOBUILD=true PKGS=pulumi ./scripts/run_typedoc.sh
```

**Sphinx:**

```bash
# Update in Python requirements
# (typically handled in scripts/generate_python_docs.sh)

# Test generation
./scripts/generate_python_docs.sh
```

#### GitHub Actions Versions

Dependabot automatically updates GitHub Actions versions. Review and merge Dependabot PRs regularly.

**Current Action Versions (as of January 2026):**

| Action | Version | Purpose |
|--------|---------|---------|
| `actions/checkout` | v4 | Repository checkout |
| `actions/setup-node` | v6 | Node.js environment setup |
| `actions/setup-go` | v5 | Go environment setup |
| `actions/setup-python` | v5 | Python environment setup |
| `actions/setup-dotnet` | v4 | .NET environment setup |
| `actions/setup-java` | v3 | Java environment setup |
| `actions/upload-artifact` | v4 | Artifact upload |
| `actions/create-github-app-token` | v2 | GitHub App token generation |
| `aws-actions/configure-aws-credentials` | v4 | AWS credential configuration |
| `google-github-actions/auth` | v2 | Google Cloud authentication |
| `peaceiris/actions-hugo` | v2 | Hugo installation |
| `pulumi/actions` | v4 | Pulumi CLI installation |
| `pulumi/esc-action` | v1 | Pulumi ESC integration |
| `pulumi/action-install-pulumi-cli` | v1.0.1 | Legacy action used in the CLI release workflow; `pulumi/actions` should be used everywhere else |
| `jaxxstorm/action-install-gh-release` | v2.1.0 | Install tools from GitHub releases |
| `treosh/lighthouse-ci-action` | v12 | Lighthouse CI integration |
| `hmarr/auto-approve-action` | v4 | Automated PR approval |
| `repo-sync/pull-request` | v2 | Pull request creation |
| `helm/kind-action` | v1 | Kubernetes KinD cluster setup |

**Recent Major Version Updates:**

- **setup-node v4 → v6**: Updated Node.js setup action with improved caching and performance
- **jaxxstorm/action-install-gh-release v1 → v2**: Enhanced GitHub release installation with better error handling
- **create-github-app-token v1 → v2**: Updated GitHub App token generation with security improvements

**Example Update:**

```yaml
# Before
- uses: actions/setup-node@v4

# After (Dependabot PR)
- uses: actions/setup-node@v6
```

### Clearing Google's robots.txt cache

Google generally caches `robots.txt` for up to 24 hours, after which its crawlers pick up any changes automatically (it may occasionally cache longer when refreshing isn't possible). If you need the cache refreshed sooner (for example, after a significant crawling rule change), you can request an immediate refresh through Google Search Console.

> **Note:** Access to the [Pulumi Google Search Console](https://search.google.com/search-console?resource_id=sc-domain%3Apulumi.com) property is required. If you don't have access, contact a member of the docs team who does.

**Steps:**

1. Open [Google Search Console](https://search.google.com/search-console?resource_id=sc-domain%3Apulumi.com) and select the **pulumi.com** property.
1. In the left navigation, go to **Indexing** > **robots.txt**.
1. In the robots.txt report, click **Request a recrawl**.
1. Confirm the request. Google will refresh its cached copy within a few hours instead of waiting for the cache to expire.

For reference, see [Google's documentation on submitting an updated robots.txt](https://developers.google.com/crawling/docs/robots-txt/submit-updated-robots-txt).

## Dependency management

This section provides comprehensive guidance for triaging and managing Dependabot pull requests in this repository.

### Dependabot configuration

**Schedule:** Monthly version updates (09:00 UTC). Security updates ignore the schedule entirely — see below.

**Ecosystems:**

- npm — root, `/theme`, `/theme/stencil`, `/infrastructure`, `/infrastructure/versioned-docs`, `/scripts/snippet-sweep`
- GitHub Actions
- pip — `/scripts/python`, `/scripts/image-borders`, `/tools/pydocgen`. (The root `Pipfile` declares no packages; it only pins `python_version`.) **Only `/tools/pydocgen` is expected to produce updates today**: it is the sole directory with real version constraints (`sphinx >=7.1,<7.2`) and a `Pipfile.lock`. The other two pin every package as `"*"` and ship no lock, so there is no resolved version for Dependabot to bump or to match against an advisory range — the same "matches nothing" failure as the old `/scripts` entry, one level subtler. Committing a `Pipfile.lock` for those two directories is what would make them live.
- devcontainers — `.devcontainer/devcontainer.json`
- `/static/programs` — **security batching only**, across npm, gomod, pip, nuget, maven, and docker. These entries carry `open-pull-requests-limit: 0`, so they never produce version updates; they exist purely to collapse the security PRs GitHub opens against the 444 sample programs. `scripts/programs/upgrade.sh` owns version upgrades for those.

**Grouping strategy:** every entry carries two groups — a catch-all for version updates, and a second catch-all with `applies-to: security-updates`.

The second one matters more than the first. A `groups` entry without `applies-to` covers version updates *only*, so before it was added, security updates were completely ungrouped: one PR per affected package per manifest. That is how the repo saw 9 Dependabot PRs on 2026-07-23, 8 on 2026-08-03, and 11 on 2026-09-01, and why `js-yaml` alone produced 9 PRs between July and September.

**Expected volume:** roughly 9 grouped version-update PRs per month (one per configured ecosystem/directory), plus one security PR per ecosystem per advisory day.

**PR limits:** 1 PR per ecosystem for version updates. **This limit does not apply to security updates** — GitHub's documentation is explicit that security PRs "are not subject to this limit and do not count toward it." Neither `schedule` nor `open-pull-requests-limit` constrains them; only grouping does.

**Major version updates:** Blocked for non-security updates via wildcard ignore rules. Note that `ignore` conditions apply to security updates too, so an advisory whose only fix is a major bump can be suppressed by these rules — see the caveat under Security patch handling.

**Security updates:** Arrive immediately regardless of schedule, and are the dominant source of PR volume. In the two months to 2026-09-02, 59 Dependabot PRs were opened: only 10 came from the monthly schedule and the other 49 were security updates. Treat that 5:1 ratio as a snapshot of one advisory-heavy window rather than a constant — the monthly figure is fixed by the config, but the security figure tracks whatever advisories land.

### Automated labeling

All Dependabot PRs automatically receive:

**Dependabot-applied labels:**

- `dependencies` - Standard label applied by Dependabot

**Auto-applied labels (via label-dependabot.yml workflow):**

- `deps-security-patch` - Genuine security update (derived from Dependabot's signed advisory metadata)
- `deps-lambda-edge-risk` - Bundler, `@pulumi/aws` / `@pulumi/pulumi`, or AWS SDK updates (see Infrastructure Change Review)
- `deps-bulk-update` - 5 or more dependencies in a single PR

All three are computed from `dependabot/fetch-metadata` outputs rather than from the PR body. That distinction is load-bearing, because body parsing got both of the interesting labels wrong:

- **`deps-security-patch` fired on nearly everything.** The old test was a `security` substring match on the title and body, and every single-dependency Dependabot PR carries boilerplate containing that word (a compatibility-score link to `about-dependabot-security-updates`, plus the footer "You can disable automated security fix PRs…"). Measured on this repo: 207 Dependabot PRs match that boilerplate; only 52 reference an actual advisory. A label reading "merge immediately" that appears on routine bumps carries no signal.
- **`deps-bulk-update` and `deps-lambda-edge-risk` never fired on grouped PRs at all.** The old extractor matched `Bumps [name]`, but a grouped body reads `Bumps the all-dependencies group … with 7 updates:` followed by a markdown table and ``Updates `name` from x to y`` lines — no bracket in either. So the dependency list was empty for every grouped PR, which is the only kind that can be bulk. PR #21285 bumped 7 packages including `webpack` and `css-loader` and received neither label.

The workflow does not classify PRs into risk tiers. The three flags surface the signals that change handling: `deps-lambda-edge-risk` PRs need the bundle-size check, and `deps-bulk-update` PRs warrant a closer read.

### Auto-merge

When the `DEPS_AUTO_MERGE` repository variable is set to `true`, `label-dependabot.yml` approves qualifying Dependabot PRs as `pulumi-bot` and hands them to GitHub's native auto-merge, which waits for the required build check on its own. **A PR qualifies unless it carries `deps-lambda-edge-risk` or `deps-bulk-update`** — those two stay in the human queue, and the triage comment says which flag held it. A PR is also withheld, with no flag set, whenever Dependabot's metadata was unavailable and the labels had to come from body parsing; the triage comment says so explicitly, because that is the one held state no label explains.

Unset the variable to turn the whole thing off; PRs already armed can be released individually with `gh pr merge --disable-auto <number>`. Same switch pattern as `BLOG_REVIEW_COUNT`.

Two details that are load-bearing rather than incidental:

- **The approval is posted as `pulumi-bot`, using a token minted from Pulumi ESC over OIDC.** `master` requires an approving review, and GitHub's auto-merge waits for *every* branch protection requirement, not just checks — so an unapproved PR with a green build sits armed indefinitely. A bot approving a bot-authored PR gated on CI states that policy honestly, which a routine stamping every PR under a human's name did not.
- **The merge must be armed with `PULUMI_BOT_TOKEN`, never `GITHUB_TOKEN`.** `build-and-deploy.yml` triggers on push to `master`, and events created with `GITHUB_TOKEN` do not trigger workflows. A `GITHUB_TOKEN` merge would land and never deploy — and the three daily scheduled rebuilds would hide that for hours rather than surfacing it.

Because both risk flags were computed incorrectly before 2026-09 (see above), do not enable this switch against a build of the labelling workflow that predates that fix: PR #21285 bumped `webpack` and would have qualified.

One detail worth recording, because it is easy to assume otherwise: the GitHub OIDC subject claim does **not** include the actor. A `pull_request` run presents `repo:pulumi/docs:pull_request` whether Dependabot or a person opened the PR, so the ESC token path was verifiable on an ordinary PR and needed no Dependabot event to test. It was confirmed on run `33815532057`: a token is issued with no `environment:` set, and it authenticates as `pulumi-bot`.

### Monthly triage workflow

Each month Dependabot generates one grouped version-update PR per configured ecosystem/directory, plus security patches as advisories land. With `DEPS_AUTO_MERGE` enabled, the small ones merge themselves; the larger grouped PRs — anything at five or more packages, and anything touching `@pulumi/aws`, `@pulumi/pulumi`, or a bundler — are held by a risk flag, and the list below applies to those. Since every entry uses a catch-all `patterns: ["*"]` group, expect a good share of the *monthly* PRs to be held; it is the off-schedule security PRs, which are usually one or two packages, that mostly merge unattended. With the variable unset, the policy is to **evaluate each PR and merge it as it comes in** — there is no risk tiering and no quarterly deferral.

For each PR:

1. **Build and spot-check.** Run `make build` (or `make serve-all` when the PR touches browser-facing packages such as search, markdown rendering, or web components) and confirm the site builds and loads. Spot-check search, console errors, and markdown rendering.
1. **Let CI gate it.** The PR's build/lint/Cypress checks (`pull-request.yml`) are the merge gate. Merge once they're green.
1. **Prioritize security patches.** PRs labeled `deps-security-patch` arrive off-schedule — evaluate and merge them promptly rather than waiting for the monthly batch.
1. **Give Lambda@Edge updates the bundle check.** For PRs labeled `deps-lambda-edge-risk` (webpack/bundler/AWS SDK), cross-reference the [Infrastructure Change Review](#infrastructure-change-review) section, check the Lambda@Edge function size against the 1MB compressed limit, and verify the CloudFront deployment succeeds in the testing environment before merging.

Automated Claude review does not run on Dependabot PRs (the review pipeline is built for prose, not dependency bumps). To get a Claude pass on a specific PR, run `/pr-review <number>`.

**Expected Monthly Time:** 5-10 minutes for triage + extra time only for Lambda@Edge or bulk PRs that warrant deeper testing.

### Security patch handling

**Override Rule:** Security patches bypass all other processes

**Arrival:** Immediately when vulnerability discovered (ignores monthly schedule)

**Labels:** Auto-labeled with `deps-security-patch`

**Workflow:**

1. Dependabot opens PR immediately (any time of month)
1. Auto-labeling workflow adds `deps-security-patch`
1. Build and spot-check (`make build`, or `make serve-all` for browser-facing packages)
1. Merge within 24 hours once CI is green
1. Deploy to production immediately

**Example:** CVE in `marked`

- PR arrives immediately
- Labels: `deps-security-patch` (and `deps-lambda-edge-risk` if a bundler/AWS SDK update)
- Build and spot-check search/markdown rendering
- Merge and deploy within 24 hours

### Bulk updates (10+ dependencies)

**Label:** `deps-bulk-update`

**Risk:** Higher chance of conflicts or breaking changes

**Process:**

1. Review PR carefully—don't rely solely on automated labels
1. Check for major version updates within the bulk (may be hidden)
1. Test more thoroughly than single-dependency updates
1. Consider splitting into smaller batches if failures occur

**Testing:**

1. Full test suite: `make test && make lint`
1. Local build: `make serve-all`
1. Visual regression testing on key pages
1. Extended soak testing (leave `make serve-all` running for 30 minutes)

### Cross-references

**Lambda@Edge Deployment Risks:**

- See [Infrastructure Change Review](#infrastructure-change-review) section
- Webpack, bundlers, and AWS SDK updates affect Lambda@Edge function size
- 1MB compressed size limit—test after bundler updates

**Infrastructure Changes:**

- Pulumi infrastructure updates (`@pulumi/*`, `@aws-sdk/*`)
- See [Infrastructure Change Review](#infrastructure-change-review) for deployment process

### Known exceptions

**Prettier v3.x:**

- Ignored in root and theme `dependabot.yml`
- Reason: Performance regression (5-10x slower than v2.x)
- Revisit: When performance regression is fixed upstream

**Tailwindcss Major Versions:**

- Ignored in root and theme `dependabot.yml`
- Currently on v4.x (migrated from v2)
- Reason: Breaking changes require manual migration
- Revisit: During planned design system updates

**pulumi/action-install-pulumi-cli:**

- Ignored in `dependabot.yml` GitHub Actions section
- Reason: v2+ has circular dependency on `versions.json` which the CLI release workflow creates
- Current version: v1.0.1 (downloads directly from GitHub releases)
- Usage: `.github/workflows/pulumi-cli.yml` only; `pulumi/actions` should be used elsewhere
- Revisit: When action is fixed to support direct GitHub release downloads without `versions.json`

**Major Versions (Wildcard):**

- Ignored across all ecosystems via wildcard rule
- Reason: Breaking changes require manual review and testing
- Exception: Security patches override this rule

### Search Index Management

#### Algolia Configuration

**Settings File:** `scripts/search/settings.js`

**Configuration:**

- Searchable attributes
- Ranking rules
- Custom ranking
- Facets
- Synonyms

**Update Settings:**

```bash
# Apply settings
node scripts/search/apply-settings.js

# Verify settings
node scripts/search/check-settings.js
```

#### Index Update

**Manual Reindexing:**

```bash
# Update all indices
make ci_update_search_index

# Update specific index
ALGOLIA_INDEX=pulumi node scripts/search/update-index.js
```

**Automated Updates:**

- **Hourly:** Via `update-search-index.yml`
- **On Deploy:** Via `ci-push.sh`; PR previews build the index in `make ci_pull_request_build` and upload it in `ci-pull-request.sh`

#### Search Ranking Rules

Priority order for search results:

1. Exact match
2. Page title match
3. Heading match
4. Content match
5. Custom ranking:
   - Documentation > Blog > Registry
   - Newer content ranked higher

**Modify Ranking:**

Edit `scripts/search/settings.js`:

```javascript
ranking: [
  'typo',
  'geo',
  'words',
  'filters',
  'proximity',
  'attribute',
  'exact',
  'custom'
],
customRanking: [
  'desc(date)',
  'desc(weight)'
]
```

### Performance Optimization

#### CSS Bundle Size Monitoring

**Check Current Size:**

```bash
# Build site
make build

# Check CSS sizes
ls -lh public/css/

# Target: < 200KB per bundle
```

**Optimization Techniques:**

1. **Scope Tailwind's content scan**

   Tailwind v4 tree-shakes by default — it only emits CSS for classes it detects
   in scanned files. If the bundle is larger than expected, narrow the scan with
   explicit `@source` directives in `theme/src/scss/main.scss`:

   ```scss
   /* Restrict scanning to only the directories that use Tailwind classes */
   @source "../../layouts/**/*.html";
   @source "../../content/**/*.md";
   ```

   Avoid broad globs like `../../**` that pull in `node_modules` or generated
   files — these inflate the detected class list and slow builds.

2. **Code Splitting**
   - Separate critical CSS
   - Load non-critical CSS async

#### JavaScript Bundle Optimization

**Analyze Bundle:**

```bash
cd theme
npx webpack-bundle-analyzer dist/stats.json
```

**Optimization Techniques:**

1. **Code Splitting**

   ```javascript
   // Dynamic imports
   const module = await import('./heavy-module');
   ```

2. **Tree Shaking**
   - Use ES modules
   - Avoid default exports

3. **Lazy Loading**

   ```javascript
   // Load on interaction
   button.addEventListener('click', async () => {
     const module = await import('./feature');
   });
   ```

#### Image Optimization

**Check Large Images:**

```bash
find static -type f \( -name "*.png" -o -name "*.jpg" \) -size +500k

# Optimize with ImageOptim, TinyPNG, or similar
```

**Best Practices:**

- Use WebP format with fallback
- Provide multiple sizes (srcset)
- Lazy load images below fold
- Use SVG for icons and logos

#### CloudFront Cache Strategies

**Cache Headers:**

```yaml
# Long cache for fingerprinted / immutable assets (1 year)
/css/bundle.*.css: 1 year
/js/bundle.*.js: 1 year
/js/search.*.js: 1 year
/js/chunk.*.js: 1 year
/js/consent-manager.*.js: 1 year
/js/algolia.*.js: 1 year
/js/homepage.*.js: 1 year
/js/marketing.*.js: 1 year
/fonts/*: 1 year
/fingerprinted/*: 1 year

# Short cache for HTML (invalidated on deploy)
Default (HTML): 10 minutes
/docs/*: 10 minutes
/registry/*: 30 minutes
/guides/*: 30 minutes

# No cache for build-specific files
/metadata.json: 0
```

**Post-deploy invalidation:**

After each deploy, `scripts/run-pulumi.sh` invalidates the whole CloudFront cache with a
single `/*` path, as `invalidate-marketing-web-cache.yml` does
after each marketing-web deploy. This allows aggressive TTLs without stale content after deploys.

**Optimization:**

1. **Increase TTL for static assets**
   - Fingerprinted assets can cache forever
   - Use content-hash URLs for cache busting

2. **Cache Patterns**

   Every cache behavior attaches a `CachePolicy` via `cachePolicyId`. Legacy
   `forwardedValues`/`minTtl`/`defaultTtl`/`maxTtl` on the behavior is only used
   for the two CORS-forwarding paths (`/uploads/*`, `/*/rss.xml`) since cache
   policies can't forward arbitrary CORS request headers to S3 without inflating
   the cache key. CachePolicy is also required to serve Brotli — see
   [Serving compressed files](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/ServingCompressedFiles.html).

   Use the `cacheKeyPolicy(name, ttl)` helper in `infrastructure/index.ts` to
   create new cache policies; it enables Brotli + gzip by default.

   > **⚠️ Always use the helper.** CloudFront's automatic compression silently
   > fails — `compress: true` becomes a no-op, responses ship uncompressed with
   > no error or warning — if a `CachePolicy` is created without
   > `enableAcceptEncodingGzip` / `enableAcceptEncodingBrotli`. The helper sets
   > both. Hand-rolled `aws.cloudfront.CachePolicy` resources will compile,
   > deploy, and pass review while serving 5–10× more bytes than they should.
   > This is the bug that affected `/registry/*`, `/guides/*`, and
   > `/fingerprinted/logos/pkg/*` before this refactor — it took several hours
   > of investigation to find because every diagnostic signal pointed elsewhere.
   > Verify with `curl -sD - -o /dev/null -H 'Accept-Encoding: gzip' <url>` (a
   > GET — `curl -sI` HEAD requests don't always reflect compression state for
   > cache-policy paths).

   ```typescript
   // infrastructure/index.ts
   const imagesCacheKeyPolicy = cacheKeyPolicy("images-cache", oneDay);

   orderedCacheBehaviors: [{
       ...baseCacheBehavior,
       pathPattern: "/images/*",
       cachePolicyId: imagesCacheKeyPolicy.id,
   }]
   ```

3. **Compression**
   - Brotli and gzip are enabled on every cache policy via
     `enableAcceptEncodingBrotli` / `enableAcceptEncodingGzip`. CloudFront picks
     Brotli when the viewer sends `Accept-Encoding: br`, and falls back to gzip
     otherwise. Brotli is roughly 15-24% smaller than gzip on text assets.
   - Uncompressed origin responses: CloudFront compresses at the edge for any
     behavior with `compress: true` plus a cache policy that has the encoding
     flags set.

#### Asset fingerprinting

Static assets (images, icons) used on the homepage and product pages can be fingerprinted for long-term caching. Hugo's `fingerprint` pipe appends a content hash to the filename, allowing a 1-year CloudFront TTL with `Cache-Control: immutable` headers.

**How it works:**

1. Place source assets in `assets/fingerprinted/` (e.g., `assets/fingerprinted/images/product/neo-tasks.png`).
1. Use the `fingerprinted-img.html` partial in templates:
   ```html
   {{ partial "fingerprinted-img.html" (dict "src" "images/product/neo-tasks.png" "alt" "Alt text") }}
   ```
1. Hugo hashes the file, converts non-SVG images to WebP, and outputs to `/fingerprinted/<hash>.webp`.
1. CloudFront serves these with a 1-year TTL and immutable cache headers via the `/fingerprinted/*` cache behavior.

**Partial parameters:** `src` (required), `alt`, `class`, `style`.

**Important:** `meta_image` frontmatter must point to a stable path in `static/`, not a fingerprinted asset, since social media crawlers need a predictable URL.

### Security Updates

#### Dependabot Configuration

See [Dependency management](#dependency-management) for the schedule, grouping strategy, labels, and triage workflow. The configuration itself lives in `.github/dependabot.yml` and is documented by comments in that file.

This section previously inlined a copy of the config. It had drifted badly — it still described a two-entry, weekly, `open-pull-requests-limit: 10` setup that had not existed for a long time, and its process steps contradicted the triage workflow documented above. An inline copy of a config file will always drift, so it is deliberately not reproduced here.

#### Secret Rotation

**Pulumi ESC Secrets:**

All secrets managed via Pulumi ESC with automatic rotation capabilities.

**To Rotate:**

1. Update secret in Pulumi ESC console
2. No code changes needed
3. Next deployment uses new secret

**Secrets to Rotate Regularly:**

- Pulumi tokens
- AWS IAM roles (refresh OIDC trust)
- Algolia keys
- Slack webhooks

#### IAM Role Reviews

**Check Role Permissions:**

```bash
# Production role
aws iam get-role --role-name ContinuousDelivery --profile production

# Testing role
aws iam get-role --role-name ContinuousDelivery --profile testing
```

**Principle of Least Privilege:**

Regularly review and remove unnecessary permissions:

```json
{
  "Effect": "Allow",
  "Action": [
    "s3:CreateBucket",
    "s3:DeleteBucket",
    "s3:GetObject",
    "s3:PutObject",
    "s3:DeleteObject"
  ],
  "Resource": "arn:aws:s3:::www-*-pulumi-docs-origin-*"
}
```

#### OIDC Token Management

**GitHub OIDC Configuration:**

Trust relationship between GitHub and AWS allows temporary credentials:

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {
      "Federated": "arn:aws:iam::388588623842:oidc-provider/token.actions.githubusercontent.com"
    },
    "Action": "sts:AssumeRoleWithWebIdentity",
    "Condition": {
      "StringEquals": {
        "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
        "token.actions.githubusercontent.com:sub": "repo:pulumi/docs:ref:refs/heads/master"
      }
    }
  }]
}
```

**Benefits:**

- No long-lived credentials
- Automatic expiration (2 hours)
- Audit trail in CloudTrail
- Scoped to specific workflows

**Verify OIDC Config:**

```bash
aws iam get-role --role-name ContinuousDelivery \
  | jq '.Role.AssumeRolePolicyDocument'
```

---

## Reference

### Key Scripts Reference

Complete reference of all build and deployment scripts.

| Script | Location | Purpose | Usage |
|--------|----------|---------|-------|
| **build-site.sh** | scripts/ | Main build orchestrator | `./scripts/build-site.sh [preview]` |
| **ensure.sh** | scripts/ | Install dependencies | `./scripts/ensure.sh` |
| **serve.sh** | scripts/ | Local dev server | `./scripts/serve.sh` |
| **clean.sh** | scripts/ | Remove build artifacts | `./scripts/clean.sh` |
| **ci-push.sh** | scripts/ | Production deployment | `./scripts/ci-push.sh` |
| **ci-pull-request.sh** | scripts/ | PR preview deploy, from a built `public/` | `make ci_pull_request_build && ./scripts/ci-pull-request.sh` |
| **sync-and-test-bucket.sh** | scripts/ | S3 sync and validation | `./scripts/sync-and-test-bucket.sh update` |
| **run-pulumi.sh** | scripts/ | Pulumi deployment | `./scripts/run-pulumi.sh` |
| **make-s3-redirects.sh** | scripts/ | Apply S3 redirects | `./scripts/make-s3-redirects.sh` |
| **generate-search-index.sh** | scripts/ | Update search index | `./scripts/generate-search-index.sh` |
| **run_typedoc.sh** | scripts/ | Generate Node.js docs | `./scripts/run_typedoc.sh` |
| **generate_python_docs.sh** | scripts/ | Generate Python docs | `./scripts/generate_python_docs.sh` |
| **run-browser-tests.sh** | scripts/ | Run Cypress tests | `./scripts/run-browser-tests.sh` |
| **check-links.sh** | scripts/link-checker/ | Verify links | `./scripts/link-checker/check-links.sh` |
| **check-urls.sh** | scripts/search/ | Validate search index | `./scripts/search/check-urls.sh` |
| **minify-css.js** | scripts/ | Optimize CSS | `node scripts/minify-css.js` |
| **generate-docs-content.js** | scripts/content/ | Generate search data | `node scripts/content/generate-docs-content.js` |
| **list-recent-buckets.sh** | scripts/ | List S3 buckets | `./scripts/list-recent-buckets.sh` |
| **ci-bucket-cleanup.sh** | scripts/ | Delete old buckets | `./scripts/ci-bucket-cleanup.sh --days 30` |
| **common.sh** | scripts/ | Shared utilities | Sourced by other scripts |

### Critical Environment Variables

| Variable | Purpose | Example | Set By |
|----------|---------|---------|--------|
| **ASSET_BUNDLE_ID** | Asset versioning | `abc1234` or `pr-123-abc1234` | build-site.sh |
| **CSS_BUNDLE_ID** | CSS versioning | Same as ASSET_BUNDLE_ID | build-site.sh |
| **REL_CSS_BUNDLE** | CSS path (Hugo) | `/css/styles.abc1234.css` | build-site.sh |
| **REL_JS_BUNDLE** | JS path (Hugo) | `/js/bundle.min.abc1234.js` | build-site.sh |
| **HUGO_BASEURL** | Site base URL | `https://www.pulumi.com/` | Workflow |
| **DEPLOYMENT_ENVIRONMENT** | Environment | `production` or `testing` | Workflow |
| **NODE_OPTIONS** | Node.js memory | `--max_old_space_size=8192` | Workflow |
| **AWS_REGION** | AWS region | `us-west-2` | Pulumi config |
| **CDN_PULUMI_URN** | CloudFront URN | `urn:pulumi:www-production::...` | Pulumi stack |
| **PULUMI_ACCESS_TOKEN** | Pulumi API | `pul-...` | Pulumi ESC |
| **PULUMI_STACK_NAME** | Stack name | `www-production` | Workflow |
| **ALGOLIA_APP_ID** | Search app | `OCCYMHQD` | Pulumi ESC |
| **ALGOLIA_APP_ADMIN_KEY** | Search admin key | (secret) | Pulumi ESC |
| **SLACK_WEBHOOK_URL** | Notifications | (secret) | Pulumi ESC |
| **GITHUB_TOKEN** | GitHub API | (auto) | GitHub Actions |
| **NOBUILD** | Skip rebuilds | `1` | User |
| **ONLY_TEST** | Test single program | `aws-s3-typescript` | User |
| **GOMEMLIMIT** | Go soft memory ceiling for Hugo (CI only) | `12GiB` | build-site.sh |

### AWS Resource Naming Conventions

| Resource Type | Naming Pattern | Example |
|---------------|----------------|---------|
| **S3 Origin Bucket** | `www-{env}-pulumi-docs-origin-{id}` | `www-production-pulumi-docs-origin-abc1234` |
| **S3 Preview Bucket** | `www-testing-pulumi-docs-origin-pr-{num}-{sha}` | `www-testing-pulumi-docs-origin-pr-123-abc1234` |
| **S3 Logs Bucket** | `{domain}-website-logs` | `www-prod.pulumi.com-website-logs` |
| **CloudFront Distribution** | Manual (persistent) | `E3PRSXO1BZJEEY` |
| **Lambda@Edge Function** | `edge-{purpose}` | `edge-redirects` |
| **WAF WebACL** | `cdn-waf` | `cdn-waf` |
| **IAM Role** | `ContinuousDelivery` | `ContinuousDelivery` |
| **Pulumi Stack** | `www-{environment}` | `www-production` |

### Port and URL Reference

| Service | URL/Port | Purpose |
|---------|----------|---------|
| **Local Dev Server** | <http://localhost:1313> | Hugo development server |
| **Static Server** | <http://localhost:8080> | Serve built public/ directory |
| **Production** | <https://www.pulumi.com> | Production site |
| **Testing** | <https://www.pulumi-test.io> | Testing environment |
| **PR Preview** | http://{bucket}.s3-website.{region}.amazonaws.com | PR preview sites |
| **Pulumi Console** | <https://app.pulumi.com> | Pulumi service |
| **Algolia Dashboard** | <https://www.algolia.com/apps/OCCYMHQD> | Search management |
| **GitHub Actions** | <https://github.com/pulumi/docs/actions> | CI/CD workflows |

### Related Documentation

| Document | Location | Purpose |
|----------|----------|---------|
| **README.md** | / | Getting started guide |
| **CONTRIBUTING.md** | / | Contribution guidelines |
| **BLOGGING.md** | / | Blog post creation |
| **STYLE-GUIDE.md** | / | Content style guide |
| **AGENTS.md** | / | AI agent guidelines |
| **CODE-EXAMPLES.md** | / | Example program guide |
| **SEO.md** | / | Search optimization |
| **SCHEMA.md** | / | Data schemas |
| **infrastructure/README.md** | infrastructure/ | Infrastructure details |
| **Pulumi Docs** | <https://www.pulumi.com/docs/> | Pulumi documentation |
| **Hugo Docs** | <https://gohugo.io/documentation/> | Hugo reference |
| **AWS CloudFront** | <https://docs.aws.amazon.com/cloudfront/> | CloudFront documentation |
| **GitHub Actions** | <https://docs.github.com/actions> | Workflow documentation |
| **Algolia Docs** | <https://www.algolia.com/doc/> | Search documentation |

### External Dependencies

| Dependency | Version | Purpose |
|------------|---------|---------|
| **Node.js** | 24.x | Runtime for build tools |
| **Hugo** | pinned in `mise.toml` | Static site generator |
| **Yarn** | 4.x (committed under `.yarn/releases`) | Package manager |
| **Go** | 1.26+ | Doc generation |
| **Python** | 3.13+ | Doc generation |
| **Pulumi CLI** | Latest | Infrastructure deployment |
| **TypeDoc** | 0.28.15 | Node.js doc generation |
| **Sphinx** | Latest | Python doc generation |
| **Webpack** | 5.x | Asset bundling |
| **Tailwind CSS** | 4.x | CSS framework (CSS-first config via `@import "tailwindcss"`) |
| **@tailwindcss/postcss** | 4.x | PostCSS plugin for Tailwind v4 |
| **PostCSS** | 8.x | CSS processing |
| **Cypress** | Latest | Browser testing |
| **AWS CLI** | 2.x | AWS operations |
| **GitHub CLI (gh)** | Latest | GitHub operations |

---

## Frequently Asked Questions

### How do I roll back a bad deployment?

The atomic deployment strategy makes rollbacks easy. Choose the method based on the situation:

**Most Common: Git Revert (10-15 min)**

```bash
git revert {problematic-commit-sha}
git push origin master
# Auto-triggers full rebuild and deployment
```

**Faster: Pin to Previous Bucket (1-2 min)**

For infrastructure issues or when git revert isn't suitable:

1. Find previous bucket (check GitHub Actions artifacts: `origin-bucket-metadata.json`)
2. Update config in Pulumi Cloud console:
   - <https://app.pulumi.com/pulumi/docs/www-production>
   - Settings → Configuration → Set `originBucketNameOverride`
3. Trigger "Build and deploy" workflow in GitHub Actions

CloudFront switches origins within 1-2 minutes (no rebuild).

**See [Rollback Procedures](#rollback-procedures) for detailed instructions on all methods.**

### How long do PR preview environments stay active?

PR preview environments persist until the PR is closed. They are automatically cleaned up by the `pr-closed.yml` workflow.

### Can I test infrastructure changes without affecting production?

Yes! Use the testing environment or create a personal dev stack:

```bash
# Testing environment (shared)
# Push to master, manually trigger testing-build-and-deploy.yml

# Personal dev stack
cd infrastructure
pulumi stack init dev-myname
pulumi up
```

### What happens if a build fails in production?

- CloudFront continues serving the previous deployment
- No downtime occurs
- Slack alert sent to `docs-ops` channel
- Failed build artifacts retained for debugging

### How do I add a new redirect?

It depends on the scenario:

1. **Moved Hugo content:** Add alias to frontmatter
2. **Generated content:** Add to `scripts/redirects/*.txt`
3. **Cross-origin:** Update Lambda@Edge function in `infrastructure/index.ts`

See [Redirect Management](#redirect-management) for details.

### Why are there so many S3 buckets?

Each deployment creates a new bucket for atomic deployments. Old buckets are automatically cleaned up after 7 days by the `bucket-cleanup.yml` workflow.

### How do I update the Hugo version?

Update in **all** workflow files and `scripts/ensure.sh`. See [Hugo Version Updates](#hugo-version-updates).

### What is Pulumi ESC and why do we use it?

Pulumi ESC (Environments, Secrets, and Config) manages all secrets and credentials. It provides:

- No static credentials in GitHub
- OIDC-based AWS authentication
- Centralized secret management
- Audit logging

### Can I run the full build locally?

Yes:

```bash
make clean
make ensure
# Optionally regenerate any SDK / CLI reference docs you want to inspect locally
# (see README's "Generating SDK and CLI documentation" section). Skip for an
# ordinary site build.
make build
make serve-static
```

The site will be available at <http://localhost:8080>.

### What access do I need to perform a rollback?

**For Git Revert (Method 1 - Most Common):**

- Write access to GitHub repository (to push reverts to master)
- That's it! No additional credentials needed

**For Bucket Pinning (Method 2 - Fast Rollback):**

- Access to Pulumi Cloud organization (`pulumi/docs` stack)
- Permission to trigger GitHub Actions workflows

**For Local Execution (Method 3 - Advanced):**

- All of the above, plus:
- Pulumi CLI installed locally
- `PULUMI_ACCESS_TOKEN` environment variable
- AWS CLI configured (SSO/OIDC)
- Local development environment setup

**Don't have access?** Contact your team admin or use Method 1 (git revert) which requires minimal permissions.

### Rollback Troubleshooting

**Issue: "Cannot access Pulumi stack"**

- Verify you're logged into Pulumi Cloud (<https://app.pulumi.com>)
- Check you have access to the `pulumi` organization
- Verify stack name: `pulumi/docs/www-production`
- Contact team admin for access if needed

**Issue: "AWS credentials not configured" (Local execution)**

- Configure AWS CLI with SSO: `aws sso login --profile production`
- Or use Pulumi ESC: Credentials are automatically provided in GitHub Actions
- Check your AWS profile is set: `export AWS_PROFILE=production`

**Issue: "Bucket not found"**

- Verify bucket name format: `www-production-pulumi-docs-origin-{git-sha-short}`
- Check bucket wasn't cleaned up (retention is 10 buckets beyond current)
- Older buckets may have been deleted by automated cleanup workflow
- Find bucket name in GitHub Actions artifacts: `origin-bucket-metadata.json`

**Issue: "Git revert creates conflicts"**

- If automatic revert fails, manually revert changes:

  ```bash
  git revert {commit-sha} --no-commit
  # Resolve conflicts manually
  git add .
  git commit
  git push origin master
  ```

**Issue: "Rollback didn't fix the problem"**

- Verify you reverted/pinned to a known-good deployment
- Check GitHub Actions history for last successful deployment
- Issue might be in external service (check Algolia, CloudFront, Lambda@Edge)
- Consider rolling back further if problem persists

### How do I debug a failed workflow?

1. Navigate to GitHub Actions tab
2. Select the failed workflow run
3. Expand failed job steps
4. Download artifacts (browser-test-videos, bucket-metadata)
5. Check Slack notifications for summary

For deployments, also check:

- AWS CloudWatch Logs
- S3 bucket contents
- CloudFront distribution status
- Pulumi stack history

---
