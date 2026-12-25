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

## Judgments

40 files from FBR's [Stare Decisis](https://www.fbr.gov.pk/stare-decisis/142251/131422) pages, chosen by hand and downloaded once on 2026-12-25 from download1.fbr.gov.pk (no crawling). They live in `data/raw/judgments/` (gitignored). **38 are in the judgment library**; two are left out, as marked below. Court, case number, date, topics and the pages that are used are in [judgments.toml](judgments.toml), read from the pages by hand and not checked by a lawyer.

Files marked *scan* have no text and are read with OCR. Kaghaz stores a cleaned copy (D-071): ID, tax and phone numbers, emails and home addresses are blacked out in the text and in the picture, and pages that are not the court's own words (covering letters, petitions, address lists) are emptied. Names of parties stay, since these are public records. Publishers' headnotes are not used. The judgments are not part of the downloadable law package.

| File | Topic | Court | Source URL | Pages | sha256 |
|---|---|---|---|---|---|
| `202686148251780CA1443-1447of2018.pdf` | Sui Northern Gas, civil appeals 1443-1447/2018 | Supreme Court | [FBR](https://download1.fbr.gov.pk/Docs/202686148251780CA1443-1447of2018.pdf) | 12 | `1019b871f1a73303…` |
| `20267241574116314civilappeal.pdf` | Bawany Sugar Mills, civil appeal 939/2018 | Supreme Court | [FBR](https://download1.fbr.gov.pk/Docs/20267241574116314civilappeal.pdf) | 13 | `6a3a0d521bb27a4e…` |
| `20249131694032862SC-Judgement.pdf` | Penalty for filing a return late | Supreme Court | [FBR](https://download1.fbr.gov.pk/Docs/20249131694032862SC-Judgement.pdf) | 4 | `73fe7198552f136a…` |
| `202211811115941918CivilPetitionNo.2006of2022..pdf` | Civil petition 2006/2022 | Supreme Court | [FBR](https://download1.fbr.gov.pk/Docs/202211811115941918CivilPetitionNo.2006of2022..pdf) | 4 | `25e2382a5da1a72d…` |
| `201332212314338091.pdf` | Commissioner calling for records, s.177 | Supreme Court | [FBR](https://download1.fbr.gov.pk/Docs/201332212314338091.pdf) | 10 (*scan*) | `6f6fc4d4a2884346…` |
| `2025828148348478CivilPetitionNo312-2025.pdf` | Chaudhary Steel Furnace, sales tax | Supreme Court | [FBR](https://download1.fbr.gov.pk/Docs/2025828148348478CivilPetitionNo312-2025.pdf) | 5 | `25430b97c5ba12f9…` |
| `202110299102737793CivilPetition3272-Lof2016.pdf` | Crescent Textile Mills, sales tax | Supreme Court | [FBR](https://download1.fbr.gov.pk/Docs/202110299102737793CivilPetition3272-Lof2016.pdf) | 2 | `06b55af223433961…` |
| `202110299102531393CivilPetition165-Lof2015.pdf` | Ishaq Polypropylene, sales tax | Supreme Court | [FBR](https://download1.fbr.gov.pk/Docs/202110299102531393CivilPetition165-Lof2015.pdf) | 2 | `235dba17b20b898f…` |
| `2019112812115110404Zak.pdf` | ZAK Re-rolling Mills, sales tax | Supreme Court | [FBR](https://download1.fbr.gov.pk/Docs/2019112812115110404Zak.pdf) | 2 (*scan*) | `f63afbb0e5c87dcf…` |
| `202677107228384Appealno2721of2026.pdf` | Civil petitions 2721, 2727, 2728/2025 | Federal Constitutional Court | [FBR](https://download1.fbr.gov.pk/Docs/202677107228384Appealno2721of2026.pdf) | 7 | `b925b0d77a5b333f…` |
| `2026771071520257AppealNo2736-2026.pdf` | Rawalpindi Chamber of Commerce: **not loaded, same order as the file above** | Federal Constitutional Court | [FBR](https://download1.fbr.gov.pk/Docs/2026771071520257AppealNo2736-2026.pdf) | 7 | `60f699016cbc0b98…` |
| `20267710719644FCA366TO370OF2026.pdf` | Civil appeals 366-370/2026 | Federal Constitutional Court | [FBR](https://download1.fbr.gov.pk/Docs/20267710719644FCA366TO370OF2026.pdf) | 9 | `1556aa36c75e7868…` |
| `2024823188136639Order.pdf` | Section 7E struck down | Balochistan High Court | [FBR](https://download1.fbr.gov.pk/Docs/2024823188136639Order.pdf) | 11 | `31ce1f5cf38feb2a…` |
| `202277157536588BalochistanHighCourtsOrder.pdf` | Jurisdiction order of FBR Operations Wing quashed | Balochistan High Court | [FBR](https://download1.fbr.gov.pk/Docs/202277157536588BalochistanHighCourtsOrder.pdf) | 12 | `52e945d77274d4d7…` |
| `2024919129551889KarachiJugementCPNo3642.pdf` | State-owned firms: recovery and dispute committee | Sindh High Court | [FBR](https://download1.fbr.gov.pk/Docs/2024919129551889KarachiJugementCPNo3642.pdf) | 9 | `cd0d111fcc8417fb…` |
| `20248221581132812CPNo.4669-2022.pdf` | Provident and gratuity funds, clause 47B | Sindh High Court | [FBR](https://download1.fbr.gov.pk/Docs/20248221581132812CPNo.4669-2022.pdf) | 5 | `95a77cbbf9a85778…` |
| `2022112912112028649verdictSHCCP461420227Ecases.pdf` | Section 7E upheld | Sindh High Court | [FBR](https://download1.fbr.gov.pk/Docs/2022112912112028649verdictSHCCP461420227Ecases.pdf) | 30 | `c71f62be2726876a…` |
| `20159171791549399schuPHOLDSTAXINGBONUSSHARES.pdf` | Tax on bonus shares | Sindh High Court | [FBR](https://download1.fbr.gov.pk/Docs/20159171791549399schuPHOLDSTAXINGBONUSSHARES.pdf) | 30 (*scan*) | `995d53b362b600ac…` |
| `2013612116363386courtDecision.pdf` | Minimum tax, s.113(2)(c) | Sindh High Court | [FBR](https://download1.fbr.gov.pk/Docs/2013612116363386courtDecision.pdf) | 8 (*scan*) | `7553623de8142503…` |
| `202492119255335JudgementIslamabadHighCourtIncomeTax.pdf` | Super tax s.4C not for past years | Islamabad High Court | [FBR](https://download1.fbr.gov.pk/Docs/202492119255335JudgementIslamabadHighCourtIncomeTax.pdf) | 42 | `b905a8ff15dfb159…` |
| `20224161441959725ihcwp1768of2021telenorpakistanpvtltd64403.pdf` | Recovery, s.138 (Telenor) | Islamabad High Court | [FBR](https://download1.fbr.gov.pk/Docs/20224161441959725ihcwp1768of2021telenorpakistanpvtltd64403.pdf) | 12 | `1cc7a114f0b52eeb…` |
| `20224271344318844ihcwp4600of2021ictadministration63795.pdf` | Recovery proceedings, s.140 | Islamabad High Court | [FBR](https://download1.fbr.gov.pk/Docs/20224271344318844ihcwp4600of2021ictadministration63795.pdf) | 5 | `75667457ddb63538…` |
| `20136121163338717Highcourtdecision.pdf` | Notice under s.122(5A) and 122(9) | Islamabad High Court | [FBR](https://download1.fbr.gov.pk/Docs/20136121163338717Highcourtdecision.pdf) | 11 (*scan*) | `f8ab7d1666cf3cf9…` |
| `201332212325155502.pdf` | Calling for records for audit, s.177(1) | Islamabad High Court | [FBR](https://download1.fbr.gov.pk/Docs/201332212325155502.pdf) | 20 (*scan*) | `3e11f3886c6e80a9…` |
| `202176137529528wpno886of2015.pdf` | Sales tax on crude oil | Islamabad High Court | [FBR](https://download1.fbr.gov.pk/Docs/202176137529528wpno886of2015.pdf) | 35 | `19001ff4b4c4a6d5…` |
| `202011151142731PetitionIssuanceMoneyLaunderingPeshawarHighCourt.pdf` | Notice under s.176(1)(b): **not to be indexed, only FBR's covering letter** | Peshawar High Court | [FBR](https://download1.fbr.gov.pk/Docs/202011151142731PetitionIssuanceMoneyLaunderingPeshawarHighCourt.pdf) | 1 (*scan*) | `febfa3b3ed4f28fe…` |
| `20241071410232735W.Pno1343-2020.pdf` | AK Tariq Foundry, sales tax | Peshawar High Court | [FBR](https://download1.fbr.gov.pk/Docs/20241071410232735W.Pno1343-2020.pdf) | 23 | `76687616df5c8662…` |
| `20249101694840937Audit-Clause-105.pdf` | Audit and clause 105, Second Schedule | Lahore High Court | [FBR](https://download1.fbr.gov.pk/Docs/20249101694840937Audit-Clause-105.pdf) | 5 | `3b5002074bacbca3…` |
| `202412614127156572023LHC7605kashffoundationnonprofitorganizationNPORule217ITRules2002.pdf` | Non-profit status refused (Kashf Foundation) | Lahore High Court | [FBR](https://download1.fbr.gov.pk/Docs/202412614127156572023LHC7605kashffoundationnonprofitorganizationNPORule217ITRules2002.pdf) | 14 | `c3ec94eaf1d056a4…` |
| `202277157542290W.PNo42254of2021LahoreHighCourt.pdf` | Unexplained income, s.111 with s.122 | Lahore High Court | [FBR](https://download1.fbr.gov.pk/Docs/202277157542290W.PNo42254of2021LahoreHighCourt.pdf) | 14 | `eb9816c6a70f39be…` |
| `202176137832982wpno39256of2021.pdf` | Notice under s.122(9) with s.122(4) (Ramzan Sugar Mills) | Lahore High Court | [FBR](https://download1.fbr.gov.pk/Docs/202176137832982wpno39256of2021.pdf) | 13 | `a21d8eaa90c76036…` |
| `2021571253912885WP17135.pdf` | Attaching bank accounts, s.140 | Lahore High Court | [FBR](https://download1.fbr.gov.pk/Docs/2021571253912885WP17135.pdf) | 2 | `c0b017f92f540fa0…` |
| `20156221363714682LHCIncomeTaxWPNo4691of2010.pdf` | Calling for records for audit, s.177(1) | Lahore High Court | [FBR](https://download1.fbr.gov.pk/Docs/20156221363714682LHCIncomeTaxWPNo4691of2010.pdf) | 47 (*scan*) | `20ebdf701e6162f8…` |
| `2022451144814849JudgementLahoreHighCourtW.PNo10432-22.pdf` | Extra sales tax, flour mills | Lahore High Court | [FBR](https://download1.fbr.gov.pk/Docs/2022451144814849JudgementLahoreHighCourtW.PNo10432-22.pdf) | 5 | `920bbf4091ce155c…` |
| `2020101311105149339ICA48.pdf` | Point of Sale machines, sales tax | Lahore High Court | [FBR](https://download1.fbr.gov.pk/Docs/2020101311105149339ICA48.pdf) | 5 | `d4c20c3e1041e5e7…` |
| `201672015775600W.P.NO16407of2016punjabbeverages.pdf` | Punjab Beverages, sales tax | Lahore High Court | [FBR](https://download1.fbr.gov.pk/Docs/201672015775600W.P.NO16407of2016punjabbeverages.pdf) | 3 (*scan*) | `5aec1e0ec1b2174d…` |
| `2013451545458791LegalWingImportantJudgment.pdf` | Bank attachment, excise s.14-A | Lahore High Court | [FBR](https://download1.fbr.gov.pk/Docs/2013451545458791LegalWingImportantJudgment.pdf) | 4 (*scan*) | `20c6cf0eff58c9f7…` |
| `202372114756100ImportantDecisionLearnedATIR.pdf` | Tribunal decision, AEOI Zone, LTO Islamabad | Appellate Tribunal | [FBR](https://download1.fbr.gov.pk/Docs/202372114756100ImportantDecisionLearnedATIR.pdf) | 12 | `ea8c644808dfbda8…` |
| `20127301273736356JudgementofAppellate.pdf` | New assessment after first was annulled | Appellate Tribunal | [FBR](https://download1.fbr.gov.pk/Docs/20127301273736356JudgementofAppellate.pdf) | 6 (*scan*) | `5f27c825035c47be…` |
| `20122911243989ITANO193.1998.pdf` | Kashmir Estate, ITA 193/1998 | Lahore High Court | [FBR](https://download1.fbr.gov.pk/Docs/20122911243989ITANO193.1998.pdf) | 7 (*scan*) | `2e8880a0fcb7ea43…` |
