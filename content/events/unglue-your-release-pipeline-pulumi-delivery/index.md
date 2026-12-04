---
# Name of the event, <= 60 characters (allow_long_title keeps the full Notion title).
title: "Unglue your release pipeline: Getting started with Pulumi Delivery"
allow_long_title: true
meta_desc: "Build a release pipeline as a Pulumi program with Pulumi Delivery: ordered stages, checks, approvals, and rollbacks, built live from scratch."

# Social card. Left blank so the build auto-generates the on-brand event card
# (landscape + square) from this frontmatter.
meta_image:
meta_image_square:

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
sortable_date: 2026-12-16T09:00:00.000-08:00

# Duration of the event.
duration: 60 minutes

# "virtual" will be shown under "show virtual events only", otherwise shown as City, State (seattle, wa)
location: virtual

# Description of the event.
description: |
    Be honest: how does a change reach production at your company? Through a CI workflow copied for every environment, a stack order nobody dares to touch, and a production approval buried in a Slack thread. When a release breaks, someone digs through git log for the last good commit and reruns jobs by hand. That held together while humans wrote every change. Now coding agents open pull requests faster than that glue can ship them.

    Pulumi Delivery, now in public preview, throws the glue out. Your release pipeline becomes a Pulumi program: stages that run in the right order, checks that stop a bad release before it spreads, an approval that sits next to the change it approves, and a rollback that doesn't start with git log. In this live workshop, we'll build one from scratch, ship real changes through it, and see what happens when a release goes wrong. You'll leave with a lab guide to build your own.

learn:
    - Model release stages, their order, and their checks as a Pulumi program
    - Put approvals next to the change and stop a bad release before it spreads
    - Roll back a broken release without digging through git log

# The event presenters
presenters:
    - name: Wladi Mitzel
      role: Solutions Architect, Pulumi
      photo: /images/team/wladi-mitzel.jpg

# case-sensitive
tags:
    level: Beginner # Beginner, Intermediate, Advanced
    topics: ["CI/CD", "Pulumi Features"]
    languages: []
    clouds: []

# Registration form (only rendered when gated: true).
form:
    # TODO: wire in from MA-1358 (https://linear.app/pulumi/issue/MA-1358) once marketing creates the form and campaign.
    hubspot_form_id: ""
    salesforce_campaign_id: ""
---
