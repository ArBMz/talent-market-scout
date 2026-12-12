# Talent Market Scout reporting rules

- Search for 20 relevant ads. Expand from 14 to 30 to 60 days, allowing broader titles. Each pass requests at most 50 ads. Transport retries are separate.
- Count skills once per accepted ad after case folding and alias merging. Rank employers by ad count. Measure recency against UTC using only valid dates.
- Interpret Adzuna salary bounds as annual local amounts. Explicit hourly and monthly periods use 2,080 hours or 12 months. Exclude predictions, incompatible currencies, missing or invalid bounds and unknown periods. Coverage means usable ranges divided by accepted ads. Use the median of midpoints and inclusive quartiles with at least four usable ranges for a band. No FX conversion.
- Confidence measures supporting sample size only. Low covers 0–4, Medium 5–19 and High 20 or more. Five recurring observations suggest a pattern. Twenty reaches the search target. For proportions the supporting count is the denominator. These thresholds do not measure statistical certainty.
- Hard to fill means at least 10 named employers and 15 recent ads. Favourable requires at least 10 ads, complete dates and employer names, fewer than four employers and fewer than three recent ads. Other cases default to Competitive. With no evidence this label is a placeholder only. Postings cannot establish candidate supply.
