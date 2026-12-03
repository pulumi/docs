---
title: {{ .Title }}
{{ with or .Params.meta_desc .Description }}description: {{ replaceRE `\s+` " " (replaceRE `<[^>]+>` "" (trim . " \n")) }}
{{ end }}url: {{ .RelPermalink }}
---
{{- $content := .RenderShortcodes -}}
{{- $content = partial "docs/markdown-pipeline.md" $content -}}
{{ with .Params.pulumi_cloud_feature }}
> {{ partial "cloud-availability-body.html" (dict "feature" . "where" $.RelPermalink) }}
{{ end }}

{{ $content }}
