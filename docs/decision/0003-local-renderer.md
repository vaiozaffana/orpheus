---
status: accepted
date: 2026-12-04
supersedes: []
superseded_by: null
---

# Render validated scenes with a trusted local CLI

## Context

M1 needs a real offline video from a saved script before durable orchestration starts in M2. The renderer must receive bounded scene data and keep objects private to the project owner.

## Decision

Invoke a Node CLI from an operator command. The CLI validates USS v1 before rendering with pinned Remotion, Chromium and bundled assets. The browser loads a local bundle with external host resolution and network requests restricted. The CLI verifies the MP4 before writing through `@repo/storage`. The operator attaches the artifact to an immutable script revision, and FastAPI serves it after session and owner checks.

## Consequences

A local operator runs the render asynchronously from the web application. The API process stays responsive, and the Chromium subprocess receives render settings without database credentials. Local captions use estimated timing. Durable scheduling, cleanup and live R2 have their own acceptance gates. Verify Remotion license eligibility before commercial deployment. [Runbook](../RUNBOOK.md#render-a-local-project), [Remotion license](https://www.remotion.dev/docs/license)
