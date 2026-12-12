---
description: Create a new blog post with proper structure, frontmatter, and automatic author detection/onboarding.
---

# /new-blog-post Command

**Use this when:** You're creating a new blog post for the Pulumi website.

Creates a new blog post with proper structure, frontmatter, and author onboarding if needed. Automatically detects the author from git configuration and handles all required setup.

## Instructions for Claude

**CRITICAL**: Complete all 5 steps in sequence. Display progress as **[Step X/5]** before each step.

**Important**:

- **Always display all 5 steps**: Even when skipping a step, display it with an explanation (e.g., "[Step 2/5] Skipped - using suggested location from Step 1")
- **Minimize open-ended questions**: ALWAYS use AskUserQuestion with prepopulated suggestions whenever possible. Always provide smart defaults based on context.
- **Store decisions**: Track choices to avoid re-asking

When this command is invoked, you should:

### 1. Detect Context and Gather Information

**First, gather context automatically:**

1. Get git user information: `git config user.name` and `git config user.email`
2. Try to detect GitHub username from:
   - `git config github.user` (if set)
   - Git remote URL (e.g., `git@github.com:username/repo.git`)
   - Recent commit authors (if available)
3. Generate a suggested author ID from the git name (e.g., "Jane Doe" → "jane-doe")
4. Check if `data/team/team/{suggested-author-id}.toml` exists
5. If it doesn't exist, search for existing author files that match the git user's name or email (use grep/glob)
6. Determine if this is likely a new author who needs onboarding

**Then ask the user for the following information using AskUserQuestion:**

**Blog Post Details:**

- **Title**: The blog post title (sentence case in frontmatter — the brand standard). If the user doesn't have a title yet, ask for a working title or topic to generate a slug and suggested meta description/tags. Be clear that the user can update the title later before publishing.
- **Author ID**: The author's ID (e.g., "jane-doe"). Prepopulate with the suggested author ID from git config if detected.
- **Summary**: Suggest a concise, one-sentence meta description based on the post title (50-160 characters, optimized for SEO)
- **Tags**: Suggest 1-3 relevant tags based on the post title and similar existing blog posts. Tags are the topical axis (clouds, languages, products, scenarios). **Reuse existing tags from `data/blog_tags.yaml`** and avoid minting near-duplicates (e.g. use `kubernetes` not `k8s`, `infrastructure-as-code` not `iac`, `pulumi-cloud` not `pulumi-service`, `dotnet` not `c#`/`.net`). Common tags: features, releases, pulumi-cloud, aws, azure, kubernetes, ai, platform-engineering, security.
- **Category**: A category is **required** and **singular** — exactly one value (a scalar). Categories are a CLOSED, lint-enforced set defined in `data/blog_categories.yaml`. Ask using AskUserQuestion, seeding the options from the allowed list with a smart default inferred from the title/tags. `general` is the default — recommend it for posts that don't clearly fit a specific kind (e.g. SEO comparisons or "what is X" explainers):
  - Question: "What kind of post is this?"
  - Header: "Category"
  - Options (label / description):
    1. `product` / Releases, new features, announcements, recaps, roadmaps
    2. `engineering` / How we built it, deep dives, performance, internals
    3. `community` / Events, meetups, webinars, guest posts, open source, interns
    4. `best-practices` / Architecture, IaC, platform-engineering, and security/governance patterns
    5. `tutorials` / Step-by-step how-tos and getting-started guides
    6. `customers` / Customer stories and case studies for a named customer
    7. `perspectives` / Thought leadership / opinion — an original argument in the author's voice
    8. `company` / Funding, hiring, partnerships, brand, year-in-review
    9. `general` (default) / Catch-all for posts that don't fit a specific kind (SEO comparisons, "what is X" explainers, listicles); relies on tags
  - Do NOT invent categories or accept values outside this list. Write it as a singular scalar: `category: general`.
- **Date**: Publication date. Ask using AskUserQuestion with these options:
  - Question: "When should this blog post be published?"
  - Header: "Publish Date"
  - Options:
    1. label: "Today ({current-date}) (Recommended)" / description: "Publish immediately when merged to master"
    2. label: "Enter a specific date" / description: "Schedule for future publication (you'll provide YYYY-MM-DD format)"
    3. label: "I don't know yet" / description: "Sets placeholder date 2099-01-01 (must be updated before publishing)"
  - After getting the response:
    - Option 1: Use today's date in YYYY-MM-DD format
    - Option 2: Prompt for custom date in YYYY-MM-DD format, validate the format
    - Option 3: Use 2099-01-01 and set a flag to add TODO comment in frontmatter
  - Note: Replace {current-date} with the actual current date (e.g., "2026-02-05")
  - DO NOT display the day of the week in the date options. Use only the date in YYYY-MM-DD format for clarity and consistency.

**For New Authors Only (skip if existing author detected):**

If the author file doesn't exist, also gather:

- **Full name**: Prepopulate with git user.name if available
- **Title**: Job title (e.g., "Senior Software Engineer")
- **GitHub username**: Try to extract from git config or recent commits
- **LinkedIn username**: LinkedIn handle (without linkedin.com/in/)

**Additional Authors:**

After gathering the primary author information, ask:

- **Are there additional authors on this post?** If yes, ask for their names or author IDs (comma-separated)
- For each additional author:
  1. Try to find their existing TOML file in `data/team/team/`
  2. If found, confirm and add to the authors list
  3. If not found, ask if you should create a profile for them (gather same info as primary author)
  4. Keep track of all author IDs for the frontmatter

### 2. Create Author Profiles (if new)

For each author that doesn't exist in `/data/team/team/`:

1. Use information gathered from git config and user input
2. For GitHub username, check git remote URL or recent commit history if not provided
3. Create `data/team/team/{author-id}.toml` with this structure:

```toml
id = "author-id"
name = "Full Name"
title = "Job Title"
weight = 1

status = "active"

[social]
github = "githubusername"
linkedin = "linkedinusername"
```

Inform the user if author information was auto-populated and give them a chance to review/correct it.

**For additional authors**: Process each one separately, creating profiles as needed.

### 3. Create Blog Post Directory and File

1. **Generate slug**: Convert title to lowercase, replace spaces with hyphens, keep only alphanumeric characters and hyphens (remove all other special characters)
2. **Create directory**: `content/blog/{slug}/`
3. **Do not add a feature image**: Leave `feature_image` blank in the frontmatter and don't copy any placeholder file into the directory. The author adds a real one later via `/blog-feature-image` or a `needs-design` PR label. Note the rule for Step 5: a published post needs a feature image unless it's `category: general` or `draft: true`.
4. **Create index.md** with this structure:

```markdown
---
title: "Title in sentence case"
# If user selected "I don't know yet": Add TODO comment above date
# TODO: Update this date before publishing! Currently set to far future to prevent premature publication.
date: YYYY-MM-DD  # Use 2099-01-01 if "I don't know yet" was selected, otherwise use the chosen date
draft: false
meta_desc: "The one-sentence summary provided by user"
# Leave blank — add a real hero image later with /blog-feature-image or a
# designer-supplied one (1884x1256). Never commit a placeholder. Required
# before publishing unless the post is `category: general` or `draft: true`.
feature_image:
authors:
    - author-id-1
    - author-id-2  # Include all authors gathered during setup
tags:
    - tag1
    - tag2
# Required: exactly one category (a scalar) from the closed set in
# data/blog_categories.yaml. Use "general" for posts that don't clearly fit a
# specific kind. Validated by `make lint`.
category: category-id
schema_type: auto

# Optional social copy, written by the author. Leave these blank.
social:
    twitter:
    linkedin:
    bluesky:
---

Introduction paragraph. This will appear on the blog index page.

<!--more-->

Main content goes here. Everything after the <!--more--> comment appears only on the full post page.

Avoid using images or code samples in the first 70 words, as they may not render properly in summaries.

For more guidance, see [BLOGGING.md](https://github.com/pulumi/docs/blob/master/BLOGGING.md).
```

### 4. Validation

Before finishing:

- Verify git config was readable (if not, inform user and proceed with manual entry for all fields)
- Verify all author files exist and are valid TOML
- Verify all author IDs in the frontmatter match the author IDs that were created/found (prevent typos)
- Verify the blog post directory was created
- Verify index.md has valid YAML frontmatter
- Verify the user is not committing to `master` directly (if so, warn them)
- Check that all required fields are present (especially meta_desc, authors, tags)
- Verify `category` is present, is a single scalar value (not a list), and is a valid id from `data/blog_categories.yaml` — `make lint` requires it. Use `general` when the post doesn't fit a specific kind.
- If information was auto-populated, remind user to double-check author profile accuracy

### 5. Provide Next Steps

After creating the files, tell the user:

1. **Location**: Where the blog post was created
2. **Author profiles**:
   - List all authors included in the post
   - If new author profiles were created, show the file paths and confirm which details were auto-populated
   - If existing author profiles were used, confirm which ones were found and used
   - If information was auto-detected, remind user to review it for accuracy
3. **Next steps**:
   - **If date was set to 2099-01-01**: Update the publication date in frontmatter before publishing! The current placeholder date will prevent the post from appearing on the live site.
   - **Add a feature image** (1884×1256px): run `/blog-feature-image` to generate one automatically, or label your PR with `needs-design` to request a custom one from the design team. Then set `feature_image:` to its filename. Required before publishing — the only posts that may ship without one are `category: general` posts and drafts (`draft: true`). Say so explicitly based on the category chosen in Step 1: for a `general` post, note that it's optional; for any other category, note that it's expected before the PR is ready. Offer to run `/blog-feature-image` now.
   - Write the blog post content
   - Add any screenshots or images to the blog post directory
   - **Optional but recommended**: Run `/add-borders` on the blog post to add 1px grey borders to PNG images for better visual presentation
   - Preview locally: `make serve` and visit <http://localhost:1313/blog/{slug}/>
   - **Recommended**: Run `/docs-review` on your blog post to check for style issues before committing
   - **Recommended**: Run `/seo-analyze` on your blog post to review search and AI discoverability
   - Run `make lint` before committing
   - **Important**: If your post is merged to master but not showing on the live site, check the date in frontmatter - posts only appear in deployments built after their publish date.

## Important Notes

- **Publishing workflow**: Blog posts go live when merged to master, but only appear on the site after their publish date. There is no draft mode - make sure content is ready before merging.
- **Social copy**: Never write, draft, or suggest social copy, even if the user asks. Leave the `social:` block blank and tell the user it's optional, that they're welcome to write it themselves, and that marketing runs it through AI detection and rejects copy that fails. See "Social copy is human-written only" in `AGENTS.md`.
- **Directory naming**: Use just the slug (e.g., `my-awesome-post`), not date-prefixed (e.g., `2026-01-23-my-awesome-post`)
- **Images**: All images go in the same directory as `index.md`
- **Author array**: The `authors` field in frontmatter is an array. For multi-author posts, add additional author IDs to the array (e.g., `- jane-doe\n    - john-smith`)
- **More marker**: The `<!--more-->` comment marks where the excerpt ends on listing pages
- **Style guide**: Remind users that voice and writing style live in the brand guide (brand.pulumi.com, also exposed through the brand MCP server) — headings are sentence case at every level — and that `STYLE-GUIDE.md` covers this site's Hugo mechanics

## Example Usage

```markdown
User: /new-blog-post
Claude: I'll help you create a new blog post. Let me first check your git config...
[Reads git user.name and user.email]
[Checks if author file exists for suggested author ID]
[If new author: "I see you're Jane Doe (jane.doe@pulumi.com). I couldn't find an existing author profile, so I'll create one for you."]
[If existing author: "I found your existing author profile: jane-doe"]
[Asks: "Are there additional authors on this post?"]
[If yes: Processes each additional author, finding or creating profiles as needed]
[Suggests a meta description based on the post title]
[Suggests tags based on the post title by looking at similar blog posts]
[Asks remaining questions via AskUserQuestion, pre-populating detected values]
[Creates all needed author profiles, using auto-detected information where possible]
[Creates blog post structure: content/blog/my-new-post/index.md, with feature_image left blank]
[Includes all author IDs in the frontmatter authors array]
[Provides next steps with summary of what was auto-populated]
```

## Error Handling

- If author ID already exists but user says it's a new author, warn them and ask if they want to use the existing profile
- If slug already exists in content/blog/, suggest an alternative slug or ask user to provide a different one
- If required fields are missing, prompt again
