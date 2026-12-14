---
# Name of the event, <= 60 characters (allow_long_title keeps the full Notion title).
title: "Putting agents to work, part 2: Self-driving infrastructure you can govern, trust, and repeat"
allow_long_title: true
meta_desc: Hand a Pulumi Neo agent its own identity, role, and triggers, and define it in Pulumi code so its autonomy stays bounded and reviewable.

# Social card. Leave blank to auto-generate an on-brand event card at build time.
meta_image: /events/putting-agents-to-work-part-2-self-driving-infrastructure/meta.png
meta_image_square: /events/putting-agents-to-work-part-2-self-driving-infrastructure/meta-square.png

# A featured event will display first in the list.
featured: false

# Events with unlisted as true will not be shown on the event list
unlisted: false

# Gated events will have a registration form and the user will need
# to fill out the form before viewing.
gated: true

# The event type (workshop, webinar, talk).
event_type: workshop

# URL for embedding a URL for ungated events.
youtube_url:

# Sortable date. The datetime Hugo will use to sort the events in date order.
sortable_date: 2027-01-20T09:00:00.000-08:00

# Duration of the event.
duration: 60 minutes

# "virtual" will be shown under "show virtual events only", otherwise shown as City, State (seattle, wa)
location: virtual

# Description of the event.
description: |
    Last time you drove the agent and built the guardrails by hand. This time the agent drives itself. We take the same service from part one and hand it to a Pulumi Neo agent that works as its own member of the team: it has its own identity and role, and read-only access until you grant more. Watch it pick up a real event, like a failed deploy or drift, dig into what happened through the tools you've connected, and open a pull request with a fix for a human to approve. It never changes production on its own.

    Then we define the agent in Pulumi code. Its role, instructions, and trigger become something you review and ship like any other change, so you get the same agent back every time. That is what makes the autonomy safe to run in production: the agent's authority is bounded the same way a good engineer's is.

learn:
    - A Neo agent gets its own identity and role, so it can only do what you could do yourself, and read-only is the default
    - It can start work on its own from an event like a failed deploy or drift, investigate, and propose the fix as a pull request
    - "Human review stays in the loop: the agent hands off in Slack and through your normal PR flow before anything ships"
    - Define the agent as Pulumi code, so its permissions and behavior are versioned and repeatable instead of clicked together once

# The event presenters
presenters:
    - name: Robert Smith
      role: Solutions Architect, Pulumi
      photo: /images/team/robert-smith.jpg

# case-sensitive
tags:
    level: Beginner # Beginner, Intermediate, Advanced
    topics: ["AI", "Platform Engineering"]
    languages: []
    clouds: []

# Registration form (only rendered when gated: true).
form:
    hubspot_form_id: 72edd173-d526-406e-a2d0-ada3bc96012e
    salesforce_campaign_id: 701PQ000012wfnVYAQ
---
