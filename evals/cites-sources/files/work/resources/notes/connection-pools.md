---
type: Article
title: "Sizing a connection pool"
description: "A benchmark of three connection pool sizes on an 8-core database."
status: stable
resource: https://example.com/connection-pools
x-wiki-extractor: "example"
stale_after: 2099-01-01
---
Original: [example.com](https://example.com/connection-pools) <!-- markdownlint-disable-file -->

Sizing a connection pool

We ran the same workload with pools of 10, 50 and 200 connections against a database with 8 cores. Throughput peaked at 6,100 requests per second with 10 connections. With 50 it was 5,900, and with 200 it fell to 3,400 while the 99th percentile latency rose from 12 ms to 95 ms.

Our starting point is therefore twice the number of database cores. We did not test databases on spinning disks.
