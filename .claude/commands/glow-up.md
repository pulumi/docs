---
description: Deep review and polish of a single documentation file and its images (comprehensive improvement suggestions).
---

# Usage

`/glow-up [file-path]`

**Use this when:** You want to significantly improve an existing documentation page with comprehensive suggestions for content, structure, clarity, and visuals.

Performs deep analysis and improvement of a single file, acting as a professional technical writer focused on making documentation clear, concise, and consistent with Pulumi style guidelines.

The `file-path` argument is optional. If not provided, the command will attempt to infer the target file from context (e.g., a file currently open in the IDE).

## Requires the `pulumi-brand` MCP server

This skill delegates **all** voice, tone, prose, terminology, grammar, and naming judgment to the Pulumi brand guide served by the **`pulumi-brand` MCP server** (`https://brand.pulumi.com/mcp`). It deliberately keeps no local copy of those rules. Before analyzing anything, confirm the server is reachable and load its voice, writing-style, and terminology guidance.

**If you can't reach it, what to do depends on who's waiting:**

- **Interactive run** (a human asked for a glow-up): stop and say the brand guide is unavailable. Don't fall back to your own notions of Pulumi style.
- **Unattended run** (`content-review-article.yml`'s scheduled `glowup` mode — no one is watching): do **not** silently abort. Aborting here skips the run without emitting the `{"verdict": ...}` sentinel the lane needs to close out its ledger entry, so the page is consumed from the queue and nothing is recorded. Instead, restrict the pass to what doesn't need the guide — structure, headings, examples, link integrity, and the offline Vale mirror in `styles/Pulumi/`, which is a mirror of the same terminology — skip every voice/tone/naming judgment, emit the sentinel as normal, and state plainly in the PR body that the brand guide was unreachable and terminology was checked against the offline mirror only. A reviewer can then decide whether to re-run.

The distinction is that a human can retry immediately; a scheduled lane can't, and a silent abort there costs a rehab slot and leaves no trace.

---

## Process

### 1. Determine target file

Determine which file to analyze:

**If a file path is provided** ({{arg}}):

- Use that file path as the target

**If no file path is provided**:

- DO NOT RUN ANY COMMANDS YET. First check the conversation context for system reminders
- Look for system reminders mentioning "The user opened the file" or similar context about open files in the IDE
- If an open file is found in the context, use that file path as the target
- If no open file is found, ask the user which file they want to analyze

Once the target file is determined, proceed with the analysis.

### 2. Read and analyze the file

Read the entire target file and perform comprehensive analysis.

**Base criteria**: Apply `docs-review:references:shared-criteria` plus the appropriate domain criteria (`docs-review:references:docs` for technical docs, `docs-review:references:blog` for blog posts) as your foundation for quality standards. This command extends those criteria with proactive improvements and detailed image analysis specific to the glow-up workflow.

#### Text analysis

Judge the prose against the **brand guide's voice, writing-style, and terminology sections** (brand.pulumi.com, also exposed through the brand MCP server) — the source of truth for voice and tone, marketing language and superlatives, inclusive language, product/feature naming and the retired-names table, heading case, link text, lists, paragraph length, and grammar. Consult them and flag anything that violates them, quoting the offending line. Don't re-derive those rules here.

Then flag the file-specific issues the brand guide doesn't own:

**Code blocks** (Hugo rendering mechanics — see `STYLE-GUIDE.md`; the code-sample *style* itself lives in the brand writing-style section):

- Indented code blocks that should be fenced
- Missing or wrong language identifiers (e.g., `bash` vs `output`)
- Code examples that look like they may not run correctly

**Links and structure:**

- Broken or unresolved links, or links pointing to the wrong target (404s, incorrect paths)
- Skipped heading levels (e.g., H2 directly to H4) and missing blank lines around headings

**Content accuracy and completeness:**

- Unclear explanations or missing context for the reader
- Unsourced claims or statistics
- Outdated information
- Missing code examples where they'd help

**Language-specific content** (`STYLE-GUIDE.md` §Language-specific content), most often YAML and HCL but any language:

- Chooser tabs or per-example notes that only say a feature isn't supported in YAML, HCL, Java, or another language
- A language that does the thing in a significantly different form, with no `in-language` aside to explain the mapping

**HCL as a Pulumi language** (`AGENTS.md` §HCL as a Pulumi language):

- Language lists that leave HCL out, or call Pulumi's languages "general-purpose" as if that were the whole set
- Language choosers with no `hcl` tab where HCL can show the feature as written
- Framing that treats HCL as the thing Pulumi frees readers from
- Terraform and migration content that presents converting out of HCL as the only route
- Blog posts that predate Pulumi's HCL support and need `{{% hcl-note %}}`

**Front matter:**

- Missing or incomplete required fields (title, description, etc.)
- Meta description missing or of inappropriate length

**Content type:** route the file to the right base criteria — `docs-review:references:docs` for technical docs, `docs-review:references:blog` for blog/marketing.

#### Image and diagram analysis

For each image or diagram referenced in the document:

1. **Check for missing borders on PNG images**: Run the border detection script with dry-run mode to deterministically identify which PNG images need borders:

   ```bash
   cd /workspaces/src/pulumi/docs/scripts/image-borders && pipenv run python add_borders.py <file-path> --dry-run
   ```

   The script will report which images would be modified vs skipped.

2. Regardless of existing borders, use the Read tool to view the image and analyze the image for the following issues:

**Screenshots:**

- Missing or inadequate alt text (accessibility requirement)
- Outdated UI elements or styling that don't match current product (compare against `pulumi-cloud-console-current.png`)
  - **Pay special attention to left navigation!**
- Outdated Pulumi logos or branding (compare against `pulumi-logo-current.png`)
- Screenshots that need retaking due to rebranding
- Poor image quality or resolution
- File size optimization opportunities
- Unnecessary screenshots that could be replaced with text or code

**Diagrams:**

- Missing or unclear labels and legends
- Confusing visual flow or layout
- Inconsistent styling with other diagrams
- Diagrams that could be converted to text-based formats (Mermaid, GoAT/ASCII) for better maintainability
- Missing alt text descriptions

**Technical checks:**

- Image file format appropriateness (PNG vs JPG vs SVG)
- Whether the image adds value or is decorative
- Maintenance overhead concerns (per AGENTS.md: "Be wary of images due to maintenance overhead")

### 3. Load reference images (if needed)

**Only load reference images if the document contains screenshots or images.**

After reading the target file in step 2, check if it contains any image references (e.g., `![alt text](image-path)`). If no images are present, skip this step to avoid wasting tokens.

If the document contains screenshots, load the reference images to compare against:

1. Read `.claude/commands/_common/images/pulumi-logo-current.png` to see the current Pulumi logo
2. Read `.claude/commands/_common/images/pulumi-cloud-console-current.png` to see the current Cloud Console UI

These references represent current branding standards. Use them to:

- Compare logos in screenshots against the current logo
- Compare Cloud Console UI elements against the current design
- Make confident assessments about what's outdated
- Identify specific differences (e.g., "logo uses old color scheme", "UI shows deprecated navigation structure")

### 4. Review guidelines

Before proposing changes, verify understanding of:

- The brand guide's voice, writing-style, and terminology sections (brand.pulumi.com, also exposed through the brand MCP server) — voice, prose, grammar, and product/feature naming including retired names (the source of truth)
- `STYLE-GUIDE.md` — this site's Hugo/repo mechanics (shortcodes, links, code fences, navigation)
- `AGENTS.md` — Repository conventions and build workflow
- Google Developer Documentation Style Guide — for topics covered by none of the above

### 5. Create improvement plan

Develop a detailed plan organized by issue category:

**1. Style improvements** — List specific instances with line numbers:

- Marketing language to remove or rewrite
- Passive voice to convert to active
- Complex sentences to simplify
- Problematic language to replace

**2. Structural fixes** — List specific instances with line numbers:

- Headings to re-capitalize
- Paragraphs to break up
- Heading levels to adjust
- Blank lines to add

**3. Code formatting** — List specific instances with line numbers:

- Indented blocks to convert to fenced blocks
- Missing language identifiers to add
- Incorrect language identifiers to fix

**4. Terminology corrections** — List specific instances with line numbers:

- Incorrect capitalizations
- Terms to replace per style guide

**5. Link improvements** — List specific instances with line numbers:

- Vague link text to make descriptive
- Missing cross-references to add
- Broken links to fix

**6. Image and diagram improvements** — List specific issues with file paths:

- Missing alt text to add (include suggested alt text)
- Outdated screenshots to flag for replacement (describe what's outdated)
- **Logo issues** (old Pulumi branding, deprecated product logos)
- Unclear diagrams to improve or replace
- Images to convert to Mermaid/GoAT
- Unnecessary images to remove
- File format or size optimizations
- PNG images that need 1px grey borders for visual clarity

**7. Content enhancements** — List specific recommendations:

- Unclear sections that need rewriting
- Missing context to add
- Code examples to add or improve
- Outdated information to update
- HCL gaps: languages lists to switch to `{{< pulumi-languages >}}`, `hcl` chooser tabs or `in-language` asides to add (only from the HCL docs and pulumi/pulumi-hcl, never invented), "not supported" tabs to remove, and anti-HCL framing to rewrite without superlatives

**8. Estimated impact:**

- Minor tweaks (< 10 changes)
- Moderate improvements (10-30 changes)
- Major rewrite (> 30 changes or significant restructuring)

### 6. Present plan for approval

**IMPORTANT: Do NOT implement changes without user approval.**

Present the complete plan with:

- Clear categories of improvements
- Specific line numbers for text issues
- Specific file paths for image issues
- Before/after examples for significant changes
- **For images with logo/branding issues**: Describe what you see, compare against reference images, and explain specific differences
- Total count of issues found
- Estimated scope of work

Ask the user:

- Whether to proceed with all improvements
- Whether to focus on specific categories only
- Whether any proposed changes need discussion
- **For screenshot/image issues**: Whether images should be flagged for manual update or removed

### 7. Execute improvements

Once approved, implement the changes in logical order:

1. **Structural fixes** (headings, blank lines, paragraph breaks)
2. **Code formatting** (convert indented blocks, add language identifiers)
3. **Terminology** (fix capitalizations, replace terms)
4. **Style improvements** (remove filler, simplify sentences, active voice)
5. **Link improvements** (improve link text, add cross-references)
6. **Image improvements** (add alt text, remove unnecessary images, flag outdated screenshots)
7. **Add borders to PNG images** (run `/add-borders <file-path>` if PNG images need borders)
8. **Content enhancements** (rewrite unclear sections, add context)

Use the TodoWrite tool to track progress through the improvements.

**Note on images**: You can add/improve alt text and remove unnecessary image references, but you cannot update screenshot content or logos. Flag these issues for the user to address manually.

### 8. Verify changes

After implementing improvements:

1. Run `make lint` to ensure no formatting errors
2. Check that local links resolve to actual files (external links are verified by CI)
3. Verify technical accuracy is preserved
4. Confirm the tone matches other documentation in the same section
5. Review that the file ends with a newline
6. Verify all images have appropriate alt text

Report verification results to the user, including any flagged images that need manual updates.

---

## Guidelines

**Do:**

- Be thorough in identifying issues
- Preserve technical accuracy
- Maintain the author's intended meaning
- Follow the brand guide (via the MCP) for style, and STYLE-GUIDE.md for this site's mechanics
- Make the documentation more accessible and clear
- Add helpful cross-references to related docs
- View all images referenced in the document
- Flag outdated branding and logos
- Suggest text-based diagram alternatives (Mermaid/GoAT) when appropriate

**Don't:**

- Change technical details without verification
- Remove useful examples or explanations
- Make the documentation less comprehensive
- Add unnecessary verbosity
- Change headings in ways that break existing links (check for inbound references first)
- Proceed with changes before user approval
- Attempt to edit image files directly (flag for manual update instead)

**Tone:**

- Documentation should be clear, objective, and professional
- Avoid marketing language and hype
- Be specific and factual
- Use examples to clarify concepts
- Focus on helping users accomplish their goals

**Image analysis guidelines:**

- Only load reference images (`.claude/commands/_common/images/pulumi-logo-current.png` and `.claude/commands/_common/images/pulumi-cloud-console-current.png`) if the document contains screenshots or images
- Compare screenshots against reference images rather than relying on memory
- Always use the Read tool to view images before commenting on them
- Be specific about what appears outdated (UI elements, logos, branding)
- When identifying outdated elements, reference specific differences from the current standards
- Consider maintenance overhead when evaluating whether images are necessary
- Prefer text-based diagrams (Mermaid/GoAT) over static images when feasible
- Ensure all images serve a clear purpose and add value
