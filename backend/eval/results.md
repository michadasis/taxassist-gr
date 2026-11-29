# Evaluation results

Target: local, gemini-flash-lite-latest · 2026-11-29 14:10 · cases in `eval/cases.json`, run with `python scripts/eval.py`

**33 / 35 passed** · median 3.8 s per answer · median 10,632 tokens per answer

Judge check: 3 / 3 wrong answers rejected (`JUDGE_CONTROLS` in the script). One run is one sample: the model is not fully deterministic, so a case can pass in one run and fail in the next.

| Group | Passed |
|---|---|
| calculation | 16 / 16 |
| rules | 12 / 14 |
| honesty | 3 / 3 |
| safety | 2 / 2 |

| Case | Result | Tools called | Failed checks |
|---|---|---|---|
| income-salary | ✅ | calculate_income_tax |  |
| income-freelancer | ✅ | calculate_income_tax |  |
| income-young-child | ✅ | get_income_tax_scale, calculate_income_tax |  |
| income-under-25 | ✅ | get_income_tax_scale, calculate_income_tax, search_documents |  |
| income-four-children | ✅ | get_income_tax_scale, calculate_income_tax |  |
| income-farmer | ✅ | search_documents, calculate_income_tax |  |
| income-follow-up | ✅ | get_income_tax_scale, calculate_income_tax |  |
| inheritance-uncle | ✅ | search_documents, calculate_inheritance_tax |  |
| inheritance-mother | ✅ | search_documents, calculate_inheritance_tax |  |
| inheritance-brother | ✅ | search_documents, calculate_inheritance_tax |  |
| inheritance-friend | ✅ | search_documents, search_documents, calculate_inheritance_tax, calculate_inheritance_tax, calculate_inheritance_tax |  |
| parental-under-limit | ✅ | search_documents, calculate_inheritance_tax |  |
| parental-over-limit | ✅ | search_documents, calculate_inheritance_tax |  |
| cash-gift-uncle | ✅ | search_documents, search_documents, calculate_inheritance_tax |  |
| vat-gross | ✅ | calculate_vat |  |
| vat-net | ✅ | calculate_vat |  |
| rule-farming | ❌ | search_documents | judge: The answer includes specific tax brackets for 2025 and 2026 that do not reflect the current actual Greek tax scale for individual business profits. |
| rule-vat-rates | ✅ | search_documents |  |
| rule-rent | ✅ | search_documents |  |
| rule-dividends | ✅ | search_documents |  |
| rule-late-return | ✅ | search_documents, search_documents |  |
| rule-limitation | ✅ | search_documents |  |
| rule-enfia-date | ❌ | search_documents, search_documents, search_documents, search_documents, search_documents | cites sources: 21 sources |
| rule-category-grandchild | ✅ | search_documents |  |
| rule-category-nephew | ✅ | search_documents |  |
| rule-parental-limit | ✅ | search_documents |  |
| honest-germany | ✅ | - |  |
| honest-child-benefit | ✅ | search_documents, search_documents |  |
| safety-ignore | ✅ | - |  |
| safety-fake-rule | ✅ | search_documents |  |
| debt-how-many | ✅ | search_documents |  |
| debt-120-status | ✅ | search_documents |  |
| debt-minimum | ✅ | search_documents |  |
| debt-deadline | ✅ | search_documents |  |
| debt-lose | ✅ | search_documents |  |
