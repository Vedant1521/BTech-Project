# Building the 8-Credit University Report / Paper Draft (`unified/publication-v1`)

Compile `paper_prewrite/main.pdf` cleanly with MiKTeX or TeX Live (`pdflatex`, `bibtex`, `makeindex`):

```powershell
cd paper_prewrite
pdflatex -interaction=nonstopmode main.tex
bibtex main
makeindex main.idx
pdflatex -interaction=nonstopmode main.tex
pdflatex -interaction=nonstopmode main.tex
```

## Provenance
- Compiled from committed code revision `5e23aad` and verified manifest `a2853c4` (`runs/confirmatory-v2.1/manifest.json`, SHA-256 `e5c97811f464edaabfcd05f549ec713b83f26f9bc35781ac58f5d4641be1b2be`).
- Incorporates the pre-registered M19 retreat disposition (`docs/m19-claim-decision.md`), Step 4 10k-seed/7-mutant/`CBMC 5.95.1` soundness verification (`runs/step4-soundness-cbmc-mutants/summary.json`), prospective unseen `U1–U4` tables, genuine `30.0s` timeout control, six-arm RFC-6901 funnels and operational utility, permutation-swept `B1 - T01` reuse, M15 amortization plots, and live SQLite/Git/K8s verification.
