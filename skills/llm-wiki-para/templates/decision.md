---
type: Decision
title: "{{the decision, as a short statement}}"
description: "{{what was decided and why, in one sentence}}"
status: stable
x-wiki-decided: "{{YYYY-MM-DD}}"
# superseded_by: /projects/{{slug}}/decisions/{{NNN}}-{{slug}}.md (add with status: deprecated when replaced)
sources:
  - id: "{{source-id}}"
    resource: "{{/resources/notes/<source>.md or a URL}}"
    title: "{{source title}}"
generated: {by: "{{agent}}", at: "{{now}}"}
---
{{YYYY-MM-DD}} · {{active}} · {{decided by}}

{{What was decided, what was done (permalinks), and why. When the user decided, quote their words.}}[^{{source-id}}]

[^{{source-id}}]: [{{source title}}]({{/resources/notes/<source>.md or a URL}})
