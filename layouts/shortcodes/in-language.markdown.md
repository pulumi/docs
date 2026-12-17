{{- $names := dict "typescript" "TypeScript" "python" "Python" "go" "Go" "csharp" "C#" "java" "Java" "yaml" "YAML" "hcl" "HCL" -}}
{{- $tables := dict
    "yaml" "/docs/iac/languages-sdks/yaml/yaml-language-reference/#pulumi-concepts-in-yaml"
    "hcl" "/docs/iac/languages-sdks/hcl/hcl-language-reference/#pulumi-concepts-in-hcl"
-}}
{{- $labels := slice -}}
{{- $links := slice -}}
{{- range split (.Get 0) "," -}}
  {{- $l := trim . " " -}}
  {{- $name := index $names $l | default $l -}}
  {{- $labels = $labels | append $name -}}
  {{- with index $tables $l -}}
    {{- $links = $links | append (printf "[Pulumi concepts in %s](%s)" $name .) -}}
  {{- end -}}
{{- end -}}
{{- $inner := .Inner -}}
{{- $inner = replaceRE `<div class="highlight"><pre[^>]*><code class="language-([^"]*)"[^>]*>` "```$1\n" $inner -}}
{{- $inner = replaceRE `</code></pre></div>` "\n```\n\n" $inner -}}
{{- $inner = replaceRE `</?span[^>]*>` "" $inner -}}
{{- $inner = replaceRE `</?p>` "" $inner -}}
{{- $inner = replaceRE `<a href="([^"]*)"[^>]*>([^<]*)</a>` "[$2]($1)" $inner -}}
{{- $inner = replaceRE `<code>([^<]*)</code>` "`$1`" $inner -}}
{{- $inner = replaceRE `<strong>([^<]*)</strong>` "**$1**" $inner -}}
{{- $inner = replaceRE `<em>([^<]*)</em>` "*$1*" $inner -}}
{{- $inner = $inner | htmlUnescape -}}

**In {{ delimit $labels ", " " and " }}**

{{ trim $inner " \t\n\r" }}
{{- with $links }}

For other concepts, see {{ delimit . ", " " and " }}.
{{- end }}
