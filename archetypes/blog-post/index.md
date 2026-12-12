---
title: "{{ replace .Name "-" " " | humanize }}"

# The date represents the post's publish date, and by default corresponds with
# the date and time this file was generated. Dates are used for display and
# ordering purposes only; they have no effect on whether or when a post is
# published. To influence the ordering of posts published on the same date, use
# the time portion of the date value; posts are sorted in descending order by
# date/time.
date: {{ .Date }}

# The draft setting determines whether a post is published. Set it to true if
# you want to be able to merge the post without publishing it.
draft: false

# Use the meta_desc property to provide a brief summary (one or two sentences)
# of the content of the post, which is useful for targeting search results or
# social-media previews. This field is required or the build will fail the
# linter test. Max length is 160 characters.
meta_desc:

# The feature_image is a high-resolution hero image (1884x1256) displayed at
# the top of the blog post page. It also drives the on-brand social/OpenGraph
# card, which is generated automatically at build time — don't add a meta_image
# (custom overrides drift off-brand and are almost never needed).
#
# It starts blank, but a published post needs one: drop the image in this
# directory and name it here. Generate it with /blog-feature-image, or label
# your PR with `needs-design` to have a designer create a custom one. The only
# posts that may ship without a feature image are `category: general` ones and
# drafts (`draft: true`) — everything else is expected to have one. Without it,
# the post renders with no hero image and the social card falls back to a
# generic branded plate.
feature_image:

# At least one author is required. The values in this list correspond with the
# `id` properties of the team member files at /data/team/team. Create a file for
# yourself if you don't already have one.
authors:
    - joe-duffy

# At least one tag is required. Lowercase, hyphen-delimited is recommended.
# Tags are the topical axis (clouds, languages, products). Reuse an existing
# tag from data/blog_tags.yaml and avoid near-duplicates.
tags:
    - change-me

# Category is REQUIRED and SINGULAR — the "kind of post" axis, a CLOSED set.
# Exactly one value (a scalar, not a list). Apply the single best-fitting kind
# when the post clearly fits; use "general" (the default) for posts that don't
# fit a specific kind (e.g. SEO comparisons, "what is X" explainers) and let
# tags place them. Allowed: product, engineering, community, best-practices,
# tutorials, customers, perspectives, company, general. See
# data/blog_categories.yaml.
category: general

# Schema type for structured data (SEO). Options: auto, faq, article, blog, howto, product, event, none
# Leave as 'auto' (or omit) for intelligent detection based on content type.
# Specify explicitly to override auto-detection. See SCHEMA.md for details.
schema_type: auto

# Optional social media copy, written by you, not by AI. Suggestions are
# welcome but not required. Nothing is posted automatically: marketing drafts
# copy where it's missing and handles the posting.
# Character limits: X ~280, Bluesky 300, LinkedIn 3000.

# Here are some examples of posts we have made in the past for inspiration:
# https://www.linkedin.com/feed/update/urn:li:activity:7171191945841561601
# https://www.linkedin.com/feed/update/urn:li:activity:7169021002394296320
# https://www.linkedin.com/feed/update/urn:li:activity:7155606616455737345
# https://twitter.com/PulumiCorp/status/1763265391042654623
# https://twitter.com/PulumiCorp/status/1762900472489185492
# https://twitter.com/PulumiCorp/status/1755637618631405655

social:
    twitter:
    linkedin:
    bluesky:

# See the blogging docs at https://github.com/pulumi/docs/blob/master/BLOGGING.md
# for details, and please remove these comments before submitting for review.
---

What you put here will appear on the index page. In most cases, you'll also want to add a Read More link after this paragraph (though technically, that's optional. To do that, just add an HTML comment like the one below.

<!--more-->

And then everything _after_ that comment will appear on the post page itself.

Either way, avoid using images or code samples [in the first 70 words](https://gohugo.io/content-management/summaries/#automatic-summary-splitting) of your post, as these may not render properly in summary contexts (e.g., on the blog home page or in social-media previews).

## Writing the Post

For help assembling the content of your post, see [BLOGGING.md](https://github.com/pulumi/docs/blob/master/BLOGGING.md). For general formatting guidelines, see the [Style Guide](https://github.com/pulumi/docs/blob/master/STYLE-GUIDE.md).

## Code Samples

```typescript
let bucket = new aws.s3.Bucket("stuff");
...
```

## Images

![Descriptive alt text](my-screenshot.png)

## Videos

{{< youtube "kDB-YRKFfYE?rel=0" >}}

Note the `?rel=0` param, which tells YouTube to suggest only videos from same channel.
