# Stefab planning demo

Use a test database or branch with no real orders. These files contain synthetic sales for Delhi (DEL). Import **one** file through **Data Import → Sales Orders History Import**. The files overlap. Uploading several can inflate demand even when duplicate-file detection is enabled.

| File | Machines | Monthly records | Period |
|---|---:|---:|---|
| [Full comparison](Stefab_DEL_10_Machines_24_Months.csv) | 10 | 240 | Dec 2024–Nov 2026 |
| [AXS15 only](Stefab_Chronos_Demo_AXS15.csv) | 1 | 24 | Dec 2024–Nov 2026 |
| [Four-machine demo](Stefab_Demo_Sales_DEL.csv) | 4 | 96 | Jan 2025–Dec 2026 |

## Read the forecasts

1. Wait for the import to finish. Check **System Status** for forecast jobs and errors.
2. Open **Demand Forecast** and select a machine. The blue line shows historical monthly quantities. The dashed teal line shows the primary forecast. Purple shows the other model when available. The shaded band shows the primary model’s 10th to 90th percentiles.
3. Compare the five monthly predictions and validation errors in the model table. The three-month summary stores one planning model per machine to prevent double-counting.
4. If you see **Limited History**, check for four completed months with nonzero sales for that machine. The current month is excluded from inference. Gaps after the last recorded sale count as zero demand, so update the dates in older demo files before using them to simulate a recent trading period.

The hosted backend runs Hugging Face ONNX exports of Amazon Chronos Bolt Tiny and Chronos-2 (INT8) on CPU. Both receive the same monthly series. Bolt Tiny is the default primary model. The app does not automatically select the lowest-error model. Prophet and Random Forest are legacy modules outside the active hosted workflow.

MAPE measures average absolute percentage error over up to three held-out months, with actual quantities floored at one in the denominator. Lower is better. The displayed confidence score is 100 minus MAPE, floored at zero. It is not a probability. Synthetic results cannot establish superiority over older models.

## Operations

- **Dashboard** compares stock plus ongoing production against three months of forecast demand. Below 50% coverage signals shortage risk. Above 120% signals excess stock. Historical charts can be branch-filtered while forecasts are company-wide.
- **Production Planning** compares available stock, work in progress, recommended quantity and forecast demand. Below 50% coverage the minimum recommendation is ten units. From 50% to under 80% it is five. Both use the demand gap plus safety stock. At 80–120% the suggestion is roughly one month of demand. Above 120% it is zero. A manager decision records intent, not completed production.
- **Inventory Planning** shows components, suppliers, spare parts and stock movements. Divide stock by daily usage to estimate days of supply. The target is 1.5 times supplier lead time. Multiply missing days by daily usage and round to estimate purchases. Supplier reliability is a heuristic based on reorder counts.
- **AI Insights** applies rules to operational data and forecasts. **History** records sales and operational actions.
- **Reports** covers executive figures, forecast, regional demand, production, purchasing and savings. Revenue projections multiply forecast units by unit price. Estimated savings use a 10% assumption. Regional projections use a separate growth formula.
- **Settings** includes branch administration and prototype preferences. A legacy Prophet label does not select the live model.

The frontend runs on Vercel and forwards /api requests to Render. Supabase hosts PostgreSQL. On a cold start, allow the login screen to wait for API readiness. Keep credentials and local database files outside Git.
