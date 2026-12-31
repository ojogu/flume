# Flume docs

For anyone working on Flume's code, including me after a few months away. Docs for
people *using* the API are separate, in [`docs-site/`](../docs-site/content/docs).

## Start here

Coming back to the project? Read these in order:

1. [architecture.md](./architecture.md): what the system is and how a job moves through it
2. [design/pipeline.md](./design/pipeline.md): operations, validation and the workers
3. [design/yt-dlp-layer.md](./design/yt-dlp-layer.md): downloads, the part that breaks most
4. [postmortem/](./postmortem): what has gone wrong before
5. [deploy.md](./deploy.md): how to ship a change

## Find something

| I want to know… | Read |
|-----------------|------|
| How sign-in or API keys work | [design/auth.md](./design/auth.md) |
| Where logs and traces go | [design/observability.md](./design/observability.md) |
| How the UI should look | [design/design-system.md](./design/design-system.md) |
| Why we chose X over Y | [tradeoffs.md](./tradeoffs.md), then [ADRs/](./ADRs) |
| The original product vision | [prd.md](./prd.md) (May 2026, not a description of today) |
| What the project set out to teach | [learn.md](./learn.md) |

## Decisions

| ADR | Decision |
|-----|----------|
| [001](./ADRs/001-storage-vendor.md) | Cloudflare R2 for storage |
| [002](./ADRs/002-api-key-hierarchy.md) | One account, many keys |
| [004](./ADRs/004-internal-vs-public-docs.md) | Separate internal and public APIs |
| [005](./ADRs/005-upload.md) | Direct uploads to R2 |
| [006](./ADRs/006-scope-design.md) | No API key scopes for now |

## Postmortems

| # | Incident |
|---|----------|
| [001](./postmortem/001-x-quote-post-duplicate-jobs.md) | X quote posts created duplicate jobs |
| [002](./postmortem/002-first-web-job-reserved-key-name.md) | First web job failed on a reserved key name |
| [003](./postmortem/003-odd-video-dimensions-libx264-failure.md) | Odd video dimensions broke encoding |
| [004](./postmortem/004-youtube-no-formats-and-tiktok-private-error.md) | YouTube returned no formats, TikTok hid the real error |
| [005](./postmortem/005-deploy-image-pull-resets.md) | Deploys failed while pulling the backend image |

## Keeping this useful

| When | Do this |
|------|---------|
| You choose between real options | Add a section to `tradeoffs.md`. Use an [ADR](./ADRs/000-template.md) if the reasoning is long or needs revisiting. |
| Something breaks and teaches you something | Write a [postmortem](./postmortem/000-template.md). Blameless, with a specific root cause and owned action items. |
| A subsystem changes | Update its file in `design/`, in the same pull request |
| The public API changes | Update `docs-site/`, not this folder |

Three rules keep it from sprawling again:

- **One topic, one file.** Extend an existing doc before adding a new one.
- **The code is the truth.** Check claims against it, and link to files rather than
  copying code that will go stale.
- **Use Mermaid for new diagrams.** It lives in the text, so it can be edited and
  reviewed like code.
