# Meridian | D1 Global E-Commerce Sales

**Deep Learning · Masters in CSE · 25 December 2026**

| Student | ID |
|---|---|
| Md Zafor Iqbal | 262-25-022 |
| Sanjida Rahman | 262-25-018 |
| Mst. Hossaina Kabir | 262-25-002 |

[GitHub](https://github.com/zafor4/data-analytics-platform) · [Local demo](http://127.0.0.1:5073) · [One-page PDF](scope.pdf)

## Purpose

Identify where revenue grows without a corresponding increase in profit. Give analysts a way to inspect geography, product mix, discounts, freight and outliers, then export findings with the filters used.

## Selection and scope

Global Superstore contains 51,290 lines from 25,035 distinct orders across 147 countries in 2011–2014. The analytical import omits customer names and postal codes and replaces direct identifiers. The 17 retained input columns become 22 fields after cleaning.

- **A** loads and profiles the CSV, stores typed Parquet, extracts a schema and provides direct and filtered DuckDB queries.
- **B** connects to a model over HTTP, generates restricted pandas expressions and interprets the results. Three briefings and five exchanges of context support follow-ups.
- **C** provides a custom Flask and React dashboard with global controls, eight chart families, automatic chart selection and four export formats.
- **D** covers anomaly detection with model explanations and a four-tool ReAct agent.

## Milestones

The project plan covers registration and dataset approval in week 2, schema and five sample queries in week 4, ten live questions in week 7, deployment in week 10, the report in week 12 and a 15-minute demo with five minutes of Q&A in week 13. See the [verification checklist](assessment.md) for evidence and open items.
