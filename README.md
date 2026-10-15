# DocuAI

Drop a customs document packet and get an import declaration draft in under a minute. Every value is linked to its source document, and the few things that need a human are highlighted.

It is a helper for customs brokers and trade compliance officers, not a compliance gate.

**Status:** foundations (M0), not runnable yet. Repository folder: `customs-draft`, the working name before the product was named.

- [ARCHITECTURE.md](ARCHITECTURE.md): product principles, engineering rules, domain model, pipeline, milestones
- [DESIGN.md](DESIGN.md): design system (tokens, status meanings, components, formatting, voice)
- [CLAUDE.md](CLAUDE.md): rules for coding agents
- [docs/porting.md](docs/porting.md): what we take from the previous app (`customs_automation`) and what we leave behind
- [docs/test-packets.md](docs/test-packets.md): the corpus format and how it is scored

Successor to `customs_automation`. That repo stays frozen as a read-only reference until this one passes it on the corpus (milestone M3).
