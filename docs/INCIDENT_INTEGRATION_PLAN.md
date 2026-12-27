# Incident integration audit and plan

| Repository | Main baseline | Open pull requests reviewed | Reuse |
|---|---|---|---|
| Avyentra | `95f35c3682ffdf667218e992032da252e5679c58` | #1 offline quality gates, #3 draft industrial validation | Format loaders, chunking, SQLite versions and tenant filters, BM25 and optional CPU dense and rerank, legacy workspace and regression gates |
| AgentShield | `c1e1f718701cf1899cf20f7cfed476cdba9a62ab` | #1 draft multilingual research | Scoped agent credentials, deterministic policy, approval and correction, fixture CI MCP, audit, dispatch journal and independent ticket receipts |

Avyentra main passed 40 tests in the existing Linux image. AgentShield main passed 63 backend tests after the temporary database path was corrected, and its frontend build passed. The existing SDK and read-only CI MCP suites were rerun with the integration. [Verification results](INCIDENT_VERIFICATION.md)

Avyentra V3's layout/OCR work improved document coverage but widened retrieval of plausible unsupported passages. Its later recovery candidate got 32/94 complete held-out answers against a 38-case gate and 18/108 unsupported answers. Its pgvector prototype got 0.294 Recall@5 in the 30,000-vector probe. The public PDF pipeline, cloud templates, retrieval prototype and verification remain on the existing experimental branch. This slice uses main's bounded ingestion and adopts V3's current-source provenance and metadata-only telemetry ideas. Main's existing roles are sufficient for the fixture; V3's finer user/group grants still need separate adoption and regression review. [V3 release assessment](https://github.com/chirayukapoor5/Avyentra-AI-Powered-Enterprise-Platform/blob/codex/avyentra-v3-industrial-validation/docs/V3_RELEASE_ASSESSMENT.md)

1. Add Avyentra's read-only evidence contract to its existing app and publish a stdio adapter backed by the same API. A provisioned reader token determines organizational and document visibility.
2. Resolve a failed fixture test via AgentShield's existing CI tools. Use a server-owned mapping from fixture run to required knowledge categories. Retrieve and bind exact passages and version references to an immutable proposal.
3. Keep the existing AgentShield decision engine and add a review requirement for evidence-bound writes. Revalidate the snapshot before approval and immediately before every new delivery. Reconciliation may inspect a previously committed receipt even when new writes are blocked.
4. Extend the approval inbox with evidence and version display for reviewers. Keep excerpts out of persistent audit logs. Reuse proposal correction, delivery and the independent sandbox.
5. Replay a frozen development and held-out workflow dataset against the same isolated ticket implementation. Record scripted and model-driven results separately. Validate the browser and prepare draft PRs from main without changing existing experiment branches.
