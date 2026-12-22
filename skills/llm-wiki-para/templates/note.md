---
type: Note
title: "{{title}}"
description: "{{one sentence}}"
status: draft
sources:
  - id: "{{source-id}}"
    resource: "{{/resources/notes/<source>.md or a URL}}"
    title: "{{source title}}"
generated: {by: "{{agent}}", at: "{{now}}"}
---
# {{title}}

{{Summary in up to three lines.}}

## Body

{{A claim, cited to its source.}}[^{{source-id}}]

## Related

- [{{related title}}](/resources/notes/{{related-slug}}.md)

[^{{source-id}}]: [{{source title}}]({{/resources/notes/<source>.md or a URL}})
