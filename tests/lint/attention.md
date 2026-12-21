---
type: Note
title: "Scaled dot-product attention"
description: "Why attention divides the scores by the square root of the key size."
status: draft
generated: {by: "kb/0.2", at: "2026-12-21T12:00:00+08:00"}
---
# Scaled dot-product attention

Attention divides the scores by √d_k so the softmax doesn't saturate when the key size grows.

## Body

The scores are scaled before the softmax ([p. 4](/assets/attention.pdf#page=4:~:text=We%20suspect%20that,small%20gradients)).
In Chinese notes the passage stays readable ([第 4 页](/assets/attention.pdf#page=4:~:text=多头注意力)).

```mermaid
flowchart LR
  Q[Queries] --> S[Scores]
  K[Keys] --> S
  S --> P[Softmax]
  P --> O[Output]
  V[Values] --> O
```

| Term | Meaning           |
| ---- | ----------------- |
| d_k  | key size          |
| 头数 | number of heads   |

> [!note]
> The scaling is a fixed constant, not a learned one.

> [!tip]
> Compare with additive attention.

### Example

A key size of 64 divides the scores by 8.[^paper]

## Recall

- Q: Why scale by √d_k? A: Large dot products push the softmax into regions with tiny gradients. [p. 4](/assets/attention.pdf#page=4)

### Example

A key size of 16 divides the scores by 4.

## Related

- [Transformer](/resources/notes/transformer.md)

[^paper]: Vaswani et al., 2017, page 4.
