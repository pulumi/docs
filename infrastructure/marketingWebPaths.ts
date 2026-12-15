// Copyright 2026, Pulumi Corporation.  All rights reserved.

// Behavior order matters; invalidate-marketing-web-cache.yml reads this list from the stack output.
export const marketingWebPaths = [
    // The homepage. Exact paths: a wildcard here would also take every other
    // top-level page this repo still serves off S3.
    "/",
    "/index.html",
    "/index.md",
    "/dev*",
    // The Dev Center's root-relative CSS/JS/images; this repo serves its own from /css and /js.
    "/assets*",
    // Exact paths: /community* would also take the /community/community-engineering/ redirects off S3.
    "/community",
    "/community/",
    "/community.md",
    "/community/puluminaries*",
    // Also matches the .md twins (/community/team/engin-diri.md).
    "/community/team/*",
    // marketing-web 301s the old /pricing/open-source-free-tier/ URL at its own CDN.
    "/pricing*",
    // Exact paths: /up* would also take the /updateplans/ alias off S3. /up/* also matches /up/.
    "/up",
    "/up/*",
    // Also takes /topics/containers/ off S3, so its old 301 to the Kubernetes docs no longer fires.
    "/topics*",
    // Hides every S3 object under /customers/, so marketing-web 301s the old case-study stubs and /customers/industry/{,blockchain/} itself.
    "/customers*",
    // Wildcards rather than exact paths to stay under CloudFront's per-distribution behavior limit; nothing on S3 shares these prefixes.
    "/pulumi-for-startups*",
    "/extend-trial*",
    "/subscribe*",
    "/agent-start*",
    "/contact*",
    "/request-a-demo*",
    "/onboard.md",
    // marketing-web 301s /confirmation/ to / at its own CDN, as the Hugo page's redirect_to did.
    "/confirmation*",
    // Exact paths: /gads* would also take the /gads/ redirect and the retired gads pages' redirects off S3.
    "/gads/infrastructure-as-code*",
    // One wildcard for every /try/ ad page: CloudFront caps behaviors per distribution, so a pair per page hit TooManyCacheBehaviors. Nothing here serves /try/.
    "/try/*",
    // The old /testimonials/ page; S3 301s it here (scripts/redirects/love-redirects.txt).
    "/love*",
    "/enterprise*",
    // Covers /releases/, /releases/changelog/**, both release pages, the
    // RSS/JSON feeds, and the changelog entry images/videos. marketing-web
    // 301s the old /releases/changelog/<slug>/ alias URLs at its own CDN.
    "/releases*",
    "/sitemap-www-*",
    // Hides every S3 object under /product/, so marketing-web 301s the old
    // product/waitlist and product/private-previews stubs itself.
    //
    // Appended after /sitemap-www-* (not alphabetically, between /love.md and
    // /sitemap-www-*) on purpose: pulumi/docs#22948 inserts /releases* at
    // that same gap, and this placement keeps the two PRs' diffs from
    // touching the same lines, so neither needs a merge conflict resolved
    // against the other regardless of merge order.
    "/product*",
    // Hides every S3 object under /whitepapers/, so marketing-web 301s the two retired papers itself.
    "/whitepapers*",
    "/state-of-agentic-infrastructure*",
    // /professional-services* would also take the /professional-services-agreement/ legal page off S3. /professional-services/* also matches /professional-services/.
    "/professional-services",
    "/professional-services/*",
    "/professional-services.md",
    // Wildcards so the .md twins (/about.md) match too; nothing on S3 shares these prefixes.
    "/about*",
    // Also takes the /careers/jobs/ redirect off S3.
    "/careers*",
    "/newsroom*",
    // marketing-web 301s the old /security/pulumi-cloud-security-whitepaper/ URL at its own CDN.
    "/security*",
    // marketing-web 301s the old /awsx/, /aws-reinvent-2021/, /azure-resource-manager/, and /azure-infrastructure/ URLs at its own CDN.
    "/aws*",
    "/azure*",
    // Wildcards so the .md twins match too; nothing on S3 shares these prefixes (/partner/ doesn't match /partners*).
    // marketing-web 301s the retired /solutions/ sub-pages and /cloudnative/ at its own CDN.
    "/solutions*",
    "/gcp*",
    "/partners*",
    "/kubernetes*",
    "/terraform*",
    "/automation*",
    // marketing-web 301s /support/ to /support/new/ at its own CDN, as the Hugo page's redirect_to did.
    "/support*",
    // marketing-web 301s /why-pulumi/point-of-view/ to /whitepapers/ at its own CDN.
    "/why-pulumi*",
    // marketing-web 301s the retired event URLs, /resources/* and /webinar(s) at its own CDN.
    "/events*",
    "/resources*",
    // Also matches /webinars.
    "/webinar*",
];
