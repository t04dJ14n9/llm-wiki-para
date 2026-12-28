---
type: Project
title: "{{project title}}"
description: "{{the outcome, in one sentence}}"
status: draft
x-wiki-project-status: active
x-wiki-area: "{{area title}}"
sources:
  - id: "{{source-id}}"
    resource: "{{/resources/notes/<source>.md or a URL}}"
    title: "{{source title}}"
generated: {by: "{{agent}}", at: "{{now}}"}
---
# {{project title}}

## Goal

{{What the project is for, in a sentence or two.}}

## Scope

{{What is in and what is out.}}

## Definition of done

{{How you will know it is finished.}}

## Background

{{A claim, cited to its source.}}[^{{source-id}}]

## Plan

## Related

- [Project map](/projects/{{slug}}/moc.md)
- [{{shared map section}}](/resources/moc.md#{{anchor}})
- Area: [{{area title}}](/areas/{{area}}.md)

## Records

- [Todo](/projects/{{slug}}/todo.md)
- [Log](/projects/{{slug}}/log.md)
- [Decisions](/projects/{{slug}}/decisions/index.md)
- [Facts](/projects/{{slug}}/facts/index.md)

[^{{source-id}}]: [{{source title}}]({{/resources/notes/<source>.md or a URL}})
