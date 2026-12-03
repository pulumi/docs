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
{{- if .Params.docs_home -}}
{{- with .Params.h1 }}
# {{ . }}
{{ end -}}
{{- with .Params.description }}
{{ replaceRE `<[^>]+>` "" (replaceRE `<a[^>]*href="([^"]*)"[^>]*>([^<]*)</a>` "[$2]($1)" .) }}
{{ end -}}
{{- with .Params.link_buttons -}}
{{- with .primary }}
[{{ .label }}]({{ .link }})
{{ end -}}
{{- end -}}
{{- range .Params.sections }}
{{- if .heading }}

## {{ .heading }}
{{ end -}}
{{- with .description }}
{{ replaceRE `<[^>]+>` "" (replaceRE `<a[^>]*href="([^"]*)"[^>]*>([^<]*)</a>` "[$2]($1)" .) }}
{{ end -}}
{{- range .cards }}
- [{{ with .heading }}{{ . }}{{ else }}{{ .label }}{{ end }}]({{ .link }}){{ with .description }} — {{ . }}{{ end }}
{{- end }}
{{ end -}}
{{- end -}}
