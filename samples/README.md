All companies, transactions and figures are fictional. Regenerate the PDFs offline with `python scripts/generate_samples.py` from the repository root.

Use labelled facts and annual rows as in the logistics teaser. Amounts are AUD. Ratios use reported EBITDA and the latest financial year. Growth and margin trends compare the last two periods. A missing figure or a non-positive denominator leaves the ratio unknown.

The default mandate uses inclusive limits in `criteria/search_fund_criteria.yaml`. Independent flags include a largest customer above 25%, adjusted EBITDA more than 20% above reported EBITDA, falling revenue or EBITDA margin, missing revenue or EBITDA and risk keywords. Mentions require manual verification.

Two or more failed checks give **Pass** (decline the deal). One failure, an unknown or any flag gives **Review further**. Otherwise the draft recommends **Proceed to NDA**.
