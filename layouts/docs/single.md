---
title: {{ .Title | jsonify (dict "noHTMLEscape" true) }}
{{ with .Params.meta_desc }}description: {{ replaceRE `\s+` " " (trim . " \n") | jsonify (dict "noHTMLEscape" true) }}
{{ end }}url: {{ .RelPermalink }}
---
{{- $content := .RenderShortcodes -}}
{{- $content = partial "docs/markdown-pipeline.md" $content -}}
{{ with .Params.pulumi_cloud_feature }}
> {{ partial "cloud-availability-body.html" (dict "feature" . "where" $.RelPermalink) }}
{{ end }}

{{ $content }}
{{- if .Params.openapi_docs }}
{{ partial "openapi/markdown.md" . | replaceRE "\n{3,}" "\n\n" }}
{{- end }}
