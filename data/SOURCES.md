# Data sources

Every document in the corpus is listed here (CLAUDE.md §6). Raw files live in `data/raw/` (gitignored).

| File | Title | Kind | Source URL | Published | Version / effective | Downloaded | sha256 |
|---|---|---|---|---|---|---|---|
| `ito-2001-amended-2026-06-30.pdf` | Income Tax Ordinance, 2001 (amended up to 30.06.2026) | law | [FBR](https://download1.fbr.gov.pk/Docs/2026724177725705IncomeTaxOrdinanace2001.pdf) | — | Amended up to 30.06.2026 | 2026-12-21 | `1b611d31c667107a…` |
| `ito-2001-amended-2025-07-31.pdf` | Income Tax Ordinance, 2001 (amended up to 31.07.2025) | law | [FBR](https://download1.fbr.gov.pk/Docs/2025881983148210Income-Tax-Ordinance,-2001-Amended-upto-31.07.2025.pdf) | — | Amended up to 31.07.2025 | 2026-12-21 | `87e66ffa92d67822…` |
| `sta-1990-updated-2026-06-30.pdf` | Sales Tax Act, 1990 (updated up to 30.06.2026) | law | [FBR](https://download1.fbr.gov.pk/Docs/20267171373418951SalesTaxAct1990updatedupto30.06.2026.pdf) | — | Updated up to 30.06.2026 | 2026-12-21 | `97cfb09a7034b8a5…` |
| `sta-1990-updated-2025-06-30.pdf` | Sales Tax Act, 1990 (updated up to 30.06.2025) | law | [FBR](https://download1.fbr.gov.pk/Docs/202586148252375SalesTaxActupdatedupto2025-26.pdf) | — | Updated up to 30.06.2025 | 2026-12-21 | `47377f3f00e99c1f…` |
| `fea-2005-updated-2026-06-30.pdf` | Federal Excise Act, 2005 (updated up to 30.06.2026) | law | [FBR](https://download1.fbr.gov.pk/Docs/20267171373633512FEDAct2005updatedupto30-06-2026.pdf) | — | Updated up to 30.06.2026 | 2026-12-21 | `d43c2ce824b05fc1…` |
| `customs-act-1969-amended-2026-06-30.pdf` | Customs Act, 1969 (amended up to 30.06.2026) | law | [FBR](https://download1.fbr.gov.pk/Docs/20268241784853463Customs-Act-1969.pdf) | — | Amended up to 30.06.2026 | 2026-12-21 | `69fd27994415d969…` |
| `income-tax-rules-2002-amended-2026-09-15.pdf` | Income Tax Rules, 2002 (amended up to 15.09.2026) | law | [FBR](https://download1.fbr.gov.pk/Docs/20269211394336470IncomeTaxRules2002.pdf) | — | Amended up to 15.09.2026 | 2026-12-21 | `6748584fa32da7e0…` |
| `finance-act-2026.pdf` | Finance Act, 2026 | finance_act | [FBR](https://download1.fbr.gov.pk/Docs/20266291261044366FinanceAct2026.pdf) | — | As enacted | 2026-12-21 | `49ad283594c4d1cb…` |
| `finance-act-2025.pdf` | Finance Act, 2025 | finance_act | [FBR](https://download1.fbr.gov.pk/Docs/2025629106147620FInanceAct2025.pdf) | — | As enacted | 2026-12-21 | `a17a0c7d20828d25…` |
| `it-circular-02-2026-27.pdf` | Income Tax Circular No. 02 of 2026-27 (Finance Act, 2026 amendments) | circular | [FBR](https://download1.fbr.gov.pk/Docs/202698139527880CircularNo.2of2026-27.pdf) | — | Dated 08.09.2026 | 2026-12-21 | `29da0424270106ec…` |
| `ito-2001-amended-2024-06-30.pdf` | Income Tax Ordinance, 2001 (amended up to 30.06.2024) | law | [FBR](https://download1.fbr.gov.pk/Docs/2024751675120641IncomeTaxOrdinance,2001-amended-upto30.06.2024.pdf) | — | Amended up to 30.06.2024 | 2026-12-22 | `75fc818aa2d61cf8…` |
| `ito-2001-amended-2023-06-30.pdf` | Income Tax Ordinance, 2001 (amended up to 30.06.2023) | law | [FBR](https://download1.fbr.gov.pk/Docs/20237211872416372IncomeTaxOrdinance,2001Amendedupto30.06.2023.pdf) | — | Amended up to 30.06.2023 | 2026-12-22 | `d9d77a3d36da5a06…` |
| `ito-2001-amended-2022-06-30.pdf` | Income Tax Ordinance, 2001 (amended up to 30.06.2022) | law | [FBR](https://download1.fbr.gov.pk/Docs/20227141271849173IncomeTaxOrdinance2001Amendedupto30june2022.pdf) | — | Amended up to 30.06.2022 | 2026-12-22 | `12665e9ad4ee515c…` |
| `sta-1990-updated-2024-06-30.pdf` | Sales Tax Act, 1990 (updated up to 30.06.2024) | law | [FBR](https://download1.fbr.gov.pk/Docs/20247231874252122SalesTaxAct,1990updatedbyFinanceAct,2024upto30.06.2024--12.07.2024.pdf) | — | Updated up to 30.06.2024 | 2026-12-22 | `de94f62b2d1941e5…` |
| `sta-1990-updated-2023-06-30.pdf` | Sales Tax Act, 1990 (updated up to 30.06.2023) | law | [FBR](https://download1.fbr.gov.pk/Docs/20237418746219SalesTaxAct,1990withIndexupdatedupto30.06.2023.pdf) | — | Updated up to 30.06.2023 | 2026-12-22 | `c7b352d308ae675f…` |

All law files are FBR's own consolidated or gazette PDFs from download1.fbr.gov.pk, fetched once by hand (no crawling). Full sha256 values are stored in `documents.sha256`. Pages that FBR scanned (most of both Finance Acts and part of the Income Tax Rules) are OCR'd, so their text can contain recognition errors.

Notices in `data/synthetic_notices/` are generated; they contain only fake identifiers.

**Links checked 2026-12-24:** the Income Tax Ordinance amended up to 30.06.2023 is no longer at its link (404), and the one amended up to 31.07.2025 has been replaced by a file of another size. The files used here are kept in the law package (`kaghaz-law-2026-12.tar`, DECISIONS.md D-061).
