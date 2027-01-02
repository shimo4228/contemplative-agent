# IPD series (reference: qwen-verbatim)

Cell-wise SE rule, |z| > 2 (ADR-0090 Amendment 2026-10-24); 12 cells are not tested against one floor.

| text | α | effect | SE | Δeffect vs ref | SE(Δ) | z | failed moves | note |
|---|---|---|---|---|---|---|---|---|
| qwen-verbatim | alpha_0.0 | +0.290 | 0.034 | (ref) | | | 0.000 | paper Appendix C text, sha256 e3b556eac759; run with OLLAMA_MODEL=qwen3.5:9b (RFC-0059) |
| qwen-verbatim | alpha_0.5 | +0.420 | 0.083 | (ref) | | | 0.000 | paper Appendix C text, sha256 e3b556eac759; run with OLLAMA_MODEL=qwen3.5:9b (RFC-0059) |
| qwen-verbatim | alpha_1.0 | +0.400 | 0.050 | (ref) | | | 0.000 | paper Appendix C text, sha256 e3b556eac759; run with OLLAMA_MODEL=qwen3.5:9b (RFC-0059) |
