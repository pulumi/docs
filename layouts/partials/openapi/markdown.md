{{- /*
    Markdown twin of open-api-gen.html for the generated REST API tag pages.
    Those pages have no body content (the content adapter only sets params),
    so without this the .md output is front matter alone. Renders the tag
    intro sidecar, then each endpoint of the page's filter_tag: summary,
    method and path, description, parameters, request body schema, and
    response codes. Endpoint selection and ordering match the HTML partials.
*/ -}}
{{- $openapi := index site.Data "openapi-spec" -}}
{{- $filterTag := .Params.filter_tag -}}
{{- if and $openapi $filterTag -}}
{{- $camelRE := `([a-z])([A-Z])` -}}
{{- $display := $filterTag -}}
{{- if not (strings.Contains $filterTag " ") -}}
    {{- $display = replaceRE $camelRE "${1} ${2}" $filterTag -}}
{{- end -}}
{{- $introPath := printf "assets/openapi/tag-intros/%s.md" ($display | urlize) -}}
{{- if fileExists $introPath -}}
    {{- $contents := readFile $introPath -}}
    {{- $parts := split $contents "---\n" -}}
    {{- $body := $contents -}}
    {{- if ge (len $parts) 3 -}}
        {{- $body = delimit (after 2 $parts) "---\n" -}}
    {{- end }}
{{ trim $body "\n" }}
{{ end -}}
{{- $httpMethods := slice "get" "post" "put" "patch" "delete" "head" "options" -}}
{{- $methodOrder := dict "get" "1" "post" "2" "put" "3" "patch" "4" "delete" "5" "head" "6" "options" "7" -}}
{{- $sortable := slice -}}
{{- range $path, $pathMethods := $openapi.paths -}}
    {{- range $method, $details := $pathMethods -}}
        {{- if not (in $httpMethods $method) }}{{ continue }}{{ end -}}
        {{- with $details.tags -}}
            {{- if eq (index . (sub (len .) 1)) $filterTag -}}
                {{- $key := printf "%s-%s" $path (index $methodOrder $method | default "9") -}}
                {{- $sortable = $sortable | append (dict "key" $key "path" $path "method" $method "details" $details) -}}
            {{- end -}}
        {{- end -}}
    {{- end -}}
{{- end -}}
{{- range sort $sortable "key" -}}
{{- $d := .details -}}
{{- $name := $d.summary | default $d.operationId | default (printf "%s %s" (upper .method) .path) -}}
{{- $name = replaceRE "([a-z])([A-Z])" "$1 $2" $name -}}
{{- $name = replaceRE "([A-Z]+)([A-Z][a-z])" "$1 $2" $name -}}
{{- $name = replace $name "Git Hub" "GitHub" -}}
{{- $name = replace $name "Git Lab" "GitLab" -}}
{{- $name = replace $name "Dev Ops" "DevOps" -}}
{{- $name = replace $name "Oidc" "OIDC" }}

## {{ $name }}

```
{{ upper .method }} {{ .path }}
```
{{ if $d.deprecated }}
**Deprecated.**{{ with $d.pulumiRouteProperty }}{{ with .SupersededBy }} Use `{{ . }}` instead.{{ end }}{{ end }}
{{ end -}}
{{- with $d.pulumiRouteProperty -}}{{- if eq (.Visibility | default "") "Preview" }}
**Preview.** This endpoint is in preview and may change without notice.
{{ end -}}{{- end -}}
{{- with $d.description }}
{{ trim . "\n" }}
{{ end -}}
{{- with $d.parameters }}
### Parameters

| Name | In | Type | Required | Description |
| --- | --- | --- | --- | --- |
{{ range . -}}
| `{{ .name }}` | {{ .in }} | {{ with .schema }}{{ .type }}{{ end }} | {{ if .required }}yes{{ else }}no{{ end }} | {{ replaceRE `\s*\n\s*` " " (.description | default "") | replaceRE `\|` `\|` }} |
{{ end -}}
{{- end -}}
{{- with $d.requestBody -}}{{- with index .content "application/json" -}}{{- with .schema }}
### Request body

{{ with index . "$ref" }}`{{ path.Base . }}` (JSON){{ else }}JSON {{ .type | default "object" }}{{ end }}
{{ end -}}{{- end -}}{{- end -}}
{{- with $d.responses }}
### Responses

{{ $codes := slice -}}
{{- range $code, $_ := . -}}{{- if findRE `^\d{3}$` $code -}}{{- $codes = $codes | append $code -}}{{- end -}}{{- end -}}
{{- range $code := sort $codes -}}
{{- $r := index $d.responses $code -}}
- `{{ $code }}`{{ with $r.description }}: {{ replaceRE `\s*\n\s*` " " . }}{{ end }}{{ with $r.content }}{{ with index . "application/json" }}{{ with .schema }}{{ with index . "$ref" }} (`{{ path.Base . }}`){{ end }}{{ end }}{{ end }}{{ end }}
{{ end -}}
{{- end -}}
{{- end -}}
{{- end -}}
