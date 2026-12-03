# PII detection measurement

A frozen synthetic sample (`pii_sample.json`, rebuilt and checked by `pii_sample.py`) and a runner that compares
today's detectors with Presidio on it (`pii_run.py`). Measurement only, outside the product: Presidio and the spaCy
models are not dependencies, the runner imports them from a separate site directory. From `backend/`:

    .venv/bin/python -m tests.pii_eval.pii_sample [--write]
    PYTHONPATH=<site with presidio-analyzer and the models> .venv/bin/python -m tests.pii_eval.pii_run \
        [--sizes md,lg] [--thresholds 0.3,0.5,0.7]

## Sample

200 texts, 100 German and 100 English. 150 are filled templates (tickets, HR notes, mails, invoices) with 370 labelled
values: person (a first name alone included), postal address, phone, email, IBAN (valid check digits), date of birth.
50 carry no personal data and hold what a detector may mistake for it: dates, order numbers, cities, library names.

Scoring: a prediction hits when it overlaps a labelled value of the same type (per type) or of any type (any PII).
`masked_share` counts the labelled characters a prediction covers, so a street found without its city still leaks.
A false alarm is a text without personal data that gets any finding.

## Results (P0, 2026-12-01)

presidio-analyzer 2.2.366, spaCy 3.8.18, `de_core_news_*` and `en_core_web_*` 3.8.0, threshold 0.5, Apple M-series
laptop. "Text language" analyses each text in its own language; "both" runs German and English on every text.

| Configuration | any precision | any recall | masked chars | false alarms |
|---|---|---|---|---|
| Today | 1.00 | 0.25 | 0.38 | 0 / 50 |
| Today + Presidio md, text language | 0.86 | 0.89 | 0.82 | 27 / 50 |
| Today + Presidio md, text language, no dates | 0.96 | 0.82 | 0.77 | 12 / 50 |
| Today + Presidio lg, text language, no dates | 0.96 | 0.84 | 0.80 | 13 / 50 |
| Today + Presidio md, both languages, no dates | 0.82 | 0.85 | 0.80 | 28 / 50 |

Per type (today + Presidio md, text language): person recall 0.93, address 0.80 (German 1.00, English 0.60; lg
reaches 1.00), phone 0.55 (all from today's detector; Presidio's phone recogniser validates numbers and finds none of
the invented Swiss or German ones), email and IBAN 1.00. Presidio's dates are not dates of birth: precision 0.29.

Cost: 38–44 ms per KB per language (today: under 0.5), 1.8 s for an 84 KB text in one language, 3.7–4.1 s in both.
The md models add about 0.7 GB peak memory per process for both languages, lg about 1.2 GB.

Every value is invented: names are random pairs of common given and family names; addresses have street number 0
and postal codes that cannot exist; Swiss and German numbers use area code 00 or 000; British and American numbers
are in the ranges reserved for fiction; emails use the reserved example domains; IBANs use bank code 0.
