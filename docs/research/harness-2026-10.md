# Research: from workflow to vertical harness

Date: 2026-10-22 · Method: deep-research workflow (5 search angles, 22 sources fetched, 25 claims checked by 3 independent verifiers each, 22 confirmed, 3 refuted).

## The question

A newsletter claimed two things:

- Skill directories and plugin marketplaces are a new, mostly empty app store, so pick one profession and build about 10 skills for it.
- "Vertical agent harnesses" are the new GPT wrapper. A harness has four parts: connectors to the industry's data, evals written by experts, rules for what the agent may touch, and a clean screen where a human reviews the output.

This note asks what that means for DocuAI: which connectors to build, whether the four-part "harness" idea holds up, whether the app-store claim is true, and how hard a UI like the Claude desktop app is to build.

Labels used below:

- **Verified:** confirmed by at least 2 of the 3 verifiers, with sources.
- **Judgement:** inference, not checked in this run.

## Summary

DocuAI already has three of the four parts:

| Part | In DocuAI |
|---|---|
| Expert-written evals | The corpus and its `expected.json` files. They still need a broker's sign-off. |
| Rules for what the agent may touch | "Helper, not a gate", "LLMs perceive, code decides", and the agent never files. |
| A human review screen | The review screen, where every value links to its source. |

What's missing is connectors. Keep the fixed pipeline as the core and add an agent layer on top of it. Don't replace the pipeline with a free-roaming agent.

## 1. Connectors

### Verified

- **EU TARIC on CIRCABC (DG TAXUD).**
  - Monthly Excel extractions show the database as of the 1st of the month and are published on the first Commission working day.
  - Daily update zips fill the gap. They are xlsx tables: Add_Codes, Certificates, Footnotes, Goods_Nomenclature, Measure_Conditions, Measure_Footnotes and Measures. DG TAXUD says they are still in development and may change.
  - Free and public, with no password.
  - A connector built only on the monthly files can be up to a month out of date.
  - Sources: [extraction guide (PDF)](https://circabc.europa.eu/sd/a/3d892b27-176f-4b8c-bbf5-4e0ee63f7e5a/Explanation%20for%20the%20Taric%20database%20extractions.pdf), [DG TAXUD TARIC page](https://taxation-customs.ec.europa.eu/customs-4/calculation-customs-duties/customs-tariff/eu-customs-tariff-taric_en)
- **Swedish Customs (Tullverket) Tariff File Distribution.**
  - Free. TARIC is updated each night from the Commission's data.
  - One full file plus daily diff files: XML, PGP-encrypted and ZIP-compressed.
  - XSD schemas and a PGP public key are published. Downloads come over HTTPS from `distr.tullverket.se/tulltaxan`.
  - Trade-offs: you build the download, decryption and parsing yourself, and there is no support.
  - The files include Swedish national measures. They do not include Bulgarian national data.
  - Source: [Tullverket TF service](https://www.tullverket.se/en/business/taricthecustomstariff/tarifffiledistributiontf.4.7df61c5915510cfe9e760d4.html)

### Recommended order (judgement)

| # | Connector | Why | Access |
|---|---|---|---|
| 1 | EU TARIC feed, replacing the UK XI stand-in | Covers measures, conditions, certificates, footnotes and supplementary units. | Tullverket nightly diffs, or CIRCABC monthly files plus daily updates (verified) |
| 2 | Intake from an email inbox or shared folder | Packets arrive by email. | Microsoft Graph or Gmail API |
| 3 | EORI validation (EOS) | Checks the parties' trader IDs. | The Commission's public EORI check (not verified) |
| 4 | EU consolidated sanctions list | Screens the parties. | EU Financial Sanctions Files (not verified) |
| 5 | Company memory and the importer's product master | Past classifications are the best hint for new ones. | ERP export files, or our own database |
| 6 | MISV/BICIS | Stays an XML export, not a live connector the agent can submit to. | This matches how Digicust hands off to filing software. |

Later candidates, each raised as a finding and never as a blocker: EBTI, CBAM, EUDR and dual-use screening.

## 2. The "vertical harness" idea and the market

### Verified

- **Competitors are preparation layers with a human in the loop, not autonomous filers.**
  - Digicust produces a payload that existing customs software (ATLAS, DAKOSY and similar) files. The customer's authorisations stay unchanged.
  - Amari (US) sells itself as "an extra set of hands" for brokers.
  - Gaia Dynamics calls itself an "AI operating system for global trade" but describes workflow features.
  - Sources (secondary or vendor marketing): [Vestbee on Digicust](https://www.vestbee.com/insights/articles/digicust-secures-2-3-m), [TechCrunch, 2026-02-19](https://techcrunch.com/2026/02/19/this-former-big-tech-engineers-are-using-ai-to-navigate-trumps-trade-chaos/feed), [Pulse 2.0 on Gaia](https://pulse2.com/gaia-dynamics-raises-7-million-seed-round-led-by-corazon-capital)
- **EU AI Act.** Whether the tool is high-risk depends on the intended purpose the provider states (Art. 3(12)). That purpose is drawn from the instructions for use, the marketing material and the technical documentation.
  - The Annex I route (safety components and products) doesn't apply to a drafting tool.
  - Annex III point 7 (border control) is the category to check. That check was not verified.
  - So state the intended purpose the same way in every one of those materials, for example: "a drafting helper for a licensed customs representative, with human review, that never submits."
  - Source: [AI Act Service Desk](https://ai-act-service-desk.ec.europa.eu/de/node/471). This is not legal advice.
- **Claude Agent SDK permissions** are checked in this order: hooks → deny rules → ask rules → permission mode → allow rules → `canUseTool`.
  - A deny rule on a tool name blocks the call even in `bypassPermissions` mode, and hides the tool from the model.
  - Calls that are approved automatically never reach `canUseTool`, so checks that must always run belong in a `PreToolUse` hook.
  - Model each risky action, such as `submit_declaration`, as its own tool.
  - Pattern-based Bash deny rules can be bypassed by rewording the command.
  - Source: [Agent SDK permissions](https://code.claude.com/docs/en/agent-sdk/permissions)

## 3. Skills and plugin marketplaces

### Verified

- **The app store isn't empty for generic classification.** Avalara offers MCP servers (announced in October 2025) that expose its HS classification and Trade & Tariff Library APIs to AI agents. Its managed service pairs AI with 260+ human classifiers. Source: [Avalara](https://www.avalara.com/gb/en-gb/products/tariff-code-classification.html)
- iCustoms has published an MCP server for Claude: [iCustoms blog](https://www.icustoms.ai/blogs/icustoms-mcp-server-claude-customs-compliance/). It was fetched as a source; its details were not verified.
- No connector or skill was found for EU broker workflows (TARIC measures, EUCDM, national declaration formats). That is the open niche.

### Ten skills for a customs professional (judgement)

1. Classify goods to a CN code, with citations.
2. Look up the TARIC measures for a code and an origin.
3. Check whether the proof of origin supports the preference claimed.
4. Calculate the customs value (UCC Art. 70–71).
5. Convert currency at the customs exchange rate.
6. Validate an EORI number.
7. Screen parties against the sanctions list.
8. Build the BG415A draft.
9. Explain a finding.
10. Draft a BTI application.

## 4. A UI like the Claude desktop app

### Verified

- **open-claude-cowork** (MIT licence, about 4.3k stars): an Electron desktop chat on the Claude Agent SDK and the Opencode SDK, with a Node/Express backend, SSE streaming and Composio/MCP tools.
  - It covers chat and showing tool calls.
  - It has no file, browser or artifact panes and no approval prompts.
  - Its dependency on Composio, an external SaaS, is a GDPR concern.
  - Source: [GitHub](https://github.com/composio-community/open-claude-cowork)
- **assistant-ui** has a documented, mostly frontend tutorial for an agent chat on LangGraph. Approval prompts out of the box were **refuted** (0–3). Source: [assistant-ui tutorial](https://www.assistant-ui.com/docs/runtimes/langgraph/tutorial/introduction.mdx)
- **AG-UI (the CopilotKit protocol)** lets a React app define tools in the frontend, such as a `confirmAction` dialog, and pass them to the agent. This fits approval workflows. Source: [AG-UI tools](https://docs.ag-ui.com/concepts/tools)

### Effort (judgement)

- An agent side panel inside the existing React review screen: about 2–4 weeks for one person. It reuses the source viewer and the findings list.
- A full clone of the Claude desktop app: several months, and most of that work doesn't help a broker.

## Recommendation

1. Keep the deterministic pipeline.
2. Replace the UK XI stand-in with an EU TARIC feed.
3. Add an agent side panel whose tools are DocuAI's existing functions. "Submit" is a deny-listed tool.
4. Later, offer the same functions as an MCP server or as skills.

## Not covered, or refuted

**Not verified in this run:** EBTI, EOS/EORI and AEO, sanctions lists, dual-use, REX, CBAM, EUDR, ICS2, CERTEX, the EU Customs Data Hub, national systems (BICIS/MISV, ATLAS, AGS), commercial tariff vendors, GDPR, UCC Art. 18–19 liability, marketplace dynamics and effort estimates.

**Refuted (0–3):**
- assistant-ui has approval prompts out of the box.
- The Vestbee article describes Digicust as rule-based and ML automation rather than an agent.
- The Pulse 2.0 article lists Gaia's features as classification, tariff calculation, entry audit and so on.

**Open questions:**
- Can Bulgarian national measures be obtained in bulk, or only through a declarant's system-to-system access?
- What are the access terms and reuse licences for EBTI and EOS, and are there official APIs for them?
- Are there EU-specific customs MCP servers or skills in public registries?
- Does a drafting assistant that is not high-risk still carry AI Act duties (Art. 50 transparency, AI literacy)?
- How does representative liability (UCC Art. 18–19) shape the audit trail DocuAI needs?
