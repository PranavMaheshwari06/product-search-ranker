# Chunk R: whole-pipeline review

Measured numbers come from `reports/review.json` (blocks `benchmark`, `skew`, `cost`, `audit`) and
`reports/review_queries.parquet`. Published numbers are in `reports/review.json` `published`, each
with its source URL. R measures and reviews; fixes are chosen at the R STOP.

## Findings

(Filled at Checkpoint B, after the Phase 2 and 3 reviews.)

## R1: how far from the published baseline, on matched terms

Sources: the ESCI paper (arXiv:2206.06588, Table 4 and section 5) and the esci-data repository's
`ranking/` scripts and README (URLs in `reports/review.json` `published`). The published 0.83
(README) is the released test split, us + es + jp pooled, scored by terrier `trec_eval -c -J -m
'ndcg.1=0,2=0.01,3=0.1,4=1'`: the **whole judged list** (no cutoff), with Substitute 0.01 and
Complement 0.1 (swapped against the paper's S 0.1 / C 0.01). The model is a fine-tuned
query-product cross-encoder on query + title (ms-marco-MiniLM-L-12-v2 for us,
all-mpnet-base-v1 for es/jp). Our headline 0.742 is NDCG@10 with paper gains, us + es.

Re-scored on matched terms (`benchmark`, `all` = us + es, 11,373 test queries, 95% CIs):

| System | NDCG@10, paper gains | Full list, paper gains | Full list, script gains |
|---|---|---|---|
| random order (floor) | 0.5665 | 0.7445 | 0.7129 |
| bm25 | 0.6949 | 0.823 | 0.8042 |
| dense | 0.7307 | 0.8443 | 0.8257 |
| ltr | 0.742 [0.7383, 0.7458] | 0.8511 [0.8484, 0.8538] | 0.8339 [0.8308, 0.837] |
| ltr_open | 0.7373 | 0.849 | 0.8319 |

On the script's own convention `ltr` scores 0.8339 (us 0.8318, es 0.8417) against the README's
0.83, and with full list and paper gains 0.8511 against the KDD Cup 2022 baseline's 0.8503. **Most
of the 0.742 vs 0.83 gap is the convention, not the model**: scoring the whole judged list
compresses the scale (a random order already gets 0.7445). The comparison is still not exact: the
published figures include jp, which we do not use, and the paper's Table 4 does not fit either
convention cleanly (its BM25 us 0.675 is below our random floor under the full-list convention, so
Table 4 is likely a cutoff metric; if it is @10, the cross-encoder's us 0.857 is well above our
`ltr` us 0.7438). So: no "matches the baseline" claim in the repo; "on the esci-data script's
convention, our ranker scores 0.8339, us + es only" is supportable. What the published setup has
that we do not: a query-product cross-encoder fine-tuned on the ESCI train labels. Ours uses
BM25 fields, an off-the-shelf e5-small and 20 hand-made features. Reproducibility: bm25, `ltr` and
`ltr_open` re-scored to the saved runs exactly; dense differs on 121 queries (max 0.135, mean
1.6e-05) because the saved run's queries were encoded on GPU and these on CPU (`dense_note`).

## R2: visitor-eye audit (40 queries, demo index, Gemini judge)

40 queries from `tasks/review_queries.csv`, none of them in the train, val or test splits. Each
went through `DemoIndex` (the served 50,000-product sample); the top 5 of bm25 order, `ltr` and
`ltr_open` were labelled by the Gemini judge (a direction check: kappa 0.41 against humans in
`reports/judge.json`, not human labels). 40 judge calls, 1,241 labelled pairs, 0 missing labels.

Top-5 slots (200 per system), `reports/review.json` `audit`:

| System | Exact | Substitute | Complement | Irrelevant | Top-1 Exact |
|---|---|---|---|---|---|
| bm25 | 0.455 | 0.24 | 0.1 | 0.205 | 0.5 |
| ltr | 0.49 | 0.21 | 0.05 | 0.25 | 0.575 |
| ltr_open | 0.53 | 0.255 | 0.05 | 0.165 | 0.725 |

Exact share by query group (`by_group_exact_share`):

| Group | bm25 | ltr | ltr_open |
|---|---|---|---|
| common (10) | 0.76 | 0.76 | 0.8 |
| hard (8) | 0.175 | 0.25 | 0.25 |
| spanish (8) | 0.725 | 0.7 | 0.825 |
| long_tail (6) | 0.1 | 0.2333 | 0.2 |
| absent (4) | 0.15 | 0.25 | 0.25 |
| misspelled (4) | 0.55 | 0.5 | 0.6 |

Causes of the Irrelevant slots (`causes_of_I`): bm25 coverage 29 / ranking 12; `ltr` coverage 40 /
ranking 10; `ltr_open` coverage 27 / ranking 6; retrieval 0 for all three. How a cause is given
(`review.attribute`): *ranking* if the judge found an Exact product among the system's own top 15
that it did not show; else *retrieval* if one of up to 5 probes (sample products outside the
served 100 with the most query words in the title) is Exact; else *coverage*. Ranking and
retrieval are lower bounds, coverage an upper bound. The probes match on the query's own words, so
they miss what the retriever misses on a misspelling ("bluetoth headphnes": all 15 judged pairs
without an Exact, labelled coverage, yet 63 US sample titles contain both "bluetooth" and
"headphone"). Probes also favour the query's words, so "dog food no chicken" probes are chicken
dog foods, while 25 of 39 "dog food" titles in the US sample do not say chicken. Both are
retrieval failures counted as coverage (title counts by hand from `indexes/demo/products_us.parquet`,
not in a report). Retrieval 0 means "not found by a lexical probe", not "never happens".

Side by side: labels of the top 5 in rank order (E Exact, S Substitute, C Complement, I
Irrelevant), the `ltr_open` top result (cut to 50 characters), and the causes of each system's I
slots.

| id | group | query | bm25 | ltr | ltr_open | ltr_open #1 | causes of I |
|---|---|---|---|---|---|---|---|
| 1 | common | usb c cable | SEEIS | EESSE | EEESS | Apple Lightning to USB-C Cable (1 m) | bm25:ranking |
| 2 | common | wireless earbuds | EEEEE | EEEEE | EEEEE | Wireless Earbuds for Sports KL1 |  |
| 3 | common | running shoes men | EEEEE | EEEEE | EEEEE | ASICS Men's Gel-Venture 7 Running Shoes, 11.5, Ele |  |
| 4 | common | coffee maker | ECECE | EECEC | EECEE | Mr. Coffee 12-Cup Coffee Maker, Black |  |
| 5 | common | iphone 13 case | SECIC | ECSII | ECSII | Lex Altern Case Compatible with iPhone 13 Pro 12 M | bm25:coverage; ltr:coverage; ltr_open:coverage |
| 6 | common | yoga mat | EEEEE | EEEEE | EEEEE | Yoga Mat Eco Friendly TPE Non Slip Yoga Mats By SG |  |
| 7 | common | led desk lamp | EESSE | EEEES | EEEES | PHIVE LED Desk Lamp, Architect Clamp Task Table La |  |
| 8 | common | water bottle | EEEEE | EEEEE | EEEEE | #za - 20oz Hashtag Stainless Steel White Water Bot |  |
| 9 | common | laptop backpack | EEEEE | EEEEE | EEEEE | School Backpack Vintage Canvas Laptop Backpacks Me |  |
| 10 | common | bluetooth speaker | CEEEE | SEESC | EESES | Bluetooth Alexa Speaker for Smart Home - Wireless, |  |
| 11 | hard | shampoo without sulfates | EESSS | EEESE | EEEES | Curl Care by The Curl Company Sulphate-Free Shampo |  |
| 12 | hard | dog food no chicken | IIIII | IIIII | IIIII | Purina ONE Natural Dog Food, SmartBlend Chicken an | bm25:coverage; ltr:coverage; ltr_open:coverage |
| 13 | hard | 64gb micro sd card | CCCCS | SSSSS | SSSSS | HTONM 1TB Micro SD SDXC 1024GB Memory Card High Sp |  |
| 14 | hard | 2 inch binder | SSSSS | ISIII | SSSSS | Emraw Super Great 1/2" 3-Ring View Binder with 2-P | ltr:coverage |
| 15 | hard | 1/4 inch drill bit | ICIIS | IEIII | EIIII | Vermont American 13166 Black Oxide Fractional Exte | bm25:ranking; ltr:ranking; ltr_open:ranking |
| 16 | hard | 32 oz stainless steel water bottle | ECEEE | EEEES | EEEES | ALBOR Insulated Water Bottle with Straw - 32 oz Wa |  |
| 17 | hard | samsung galaxy s21 screen protector | EIIII | EIIII | EIIII | [2 Pack] Galaxy S21 Privacy Screen Protector Tempe | bm25:coverage; ltr:coverage; ltr_open:coverage |
| 18 | hard | anker power bank 20000mah | SSSSI | SSIII | SSISI | Anker PowerCore 13000 Portable Charger - Compact 1 | bm25:coverage; ltr:coverage; ltr_open:coverage |
| 19 | spanish | funda movil samsung | EEEES | EIIII | EIEEE | Reifen-Markt Hard Cover - Funda para teléfono móvi | ltr:ranking; ltr_open:ranking |
| 20 | spanish | zapatillas running mujer | ISSSE | SEEES | ESEEE | Zapatillas Deportivas Mujer Antideslizante Running | bm25:ranking |
| 21 | spanish | cafetera italiana | EEEES | EEEES | EEEES | Bialetti Moka Express Cafetera Italiana Espresso,  |  |
| 22 | spanish | auriculares inalambricos | EEEEE | EEESE | EEEEE | IMAXDR Auriculares-1 |  |
| 23 | spanish | mochila escolar | EEEES | EEEEE | EEEEE | WYCY Mochila escolar para niñas Mochilas escolares |  |
| 24 | spanish | lampara de escritorio led | EEEEE | EEEEE | EEEEE | Lámpara Escritorio LED TaoTronics Flexo Escritorio |  |
| 25 | spanish | botella de agua sin bpa | EEEEE | EEEEE | EEEEE | Grsta Botella Agua - Botella de Agua Deportes 1L B |  |
| 26 | spanish | cargador usb c rapido | SECSS | SCESC | ESCSS | BBABBT Enchufe del Cargador USB - Enchufe Adaptado |  |
| 27 | long_tail | replacement filter for brita pitcher | SIISS | SIISI | SIISS | Brita Longlast Everyday Water Filter Pitcher, Turq | bm25:coverage; ltr:coverage; ltr_open:coverage |
| 28 | long_tail | gift for dad who loves fishing | IIIII | SEEEC | ECISE | LED Flashlight Glove Gifts for Men Father Day Outd | bm25:ranking; ltr_open:ranking |
| 29 | long_tail | waterproof hiking boots wide toe box | SSSSI | ISIIS | SSSSS | Bearpaw Brock Men's Hiking Boots - 1875m Black/Gre | bm25:coverage; ltr:coverage |
| 30 | long_tail | dinosaur birthday party decorations for kids | CEICC | EESIC | ECSEI | HEETON Three Rex Cake Topper Dinosaur Birthday Cak | bm25:ranking; ltr:coverage; ltr_open:coverage |
| 31 | long_tail | ergonomic mouse for small hands | ESCCS | SSSES | SSSES | Perixx PERIMICE-713L, Wireless Ergonomic Left Hand |  |
| 32 | long_tail | 10 inch pre seasoned cast iron skillet | SSSES | SESSS | ESSSS | Uno Casa Cast Iron Skillet Set - 2-Piece Set 10 In |  |
| 33 | absent | tesla model 3 floor mats | EEESS | EEEEE | EEEEE | TeslaShields Custom Fit All-Weather Floor Mats Set |  |
| 34 | absent | harley davidson exhaust pipe | IIIII | IIIII | IICII | Harley-Davidson Men's Chase Athletic Motorcycle Hi | bm25:coverage; ltr:coverage; ltr_open:coverage |
| 35 | absent | steinway grand piano | SIIII | IIIII | IISII | Oval Keychain, Grand Piano, Personalized Engraving | bm25:coverage; ltr:coverage; ltr_open:coverage |
| 36 | absent | sourdough starter live culture | SISSS | IISSI | SSISS | Cultures for Health Kefir Starter Culture / No Mai | bm25:coverage; ltr:coverage; ltr_open:coverage |
| 37 | misspelled | bluetoth headphnes | IIIII | CSIIS | CSICI | Sunmns 6 Pairs Silicone Eartips Eargels Ear Tips G | bm25:coverage; ltr:coverage; ltr_open:coverage |
| 38 | misspelled | iphone chargr cable | EEEEE | EIEEI | EEEEE | SHARLLEN iPhone Charger Cable (3 Pack 3FT) Fast US | ltr:ranking |
| 39 | misspelled | wireles mouse | IEECE | ESCES | EESCC | Wireless Mouse, 2.4G Noiseless Mouse with USB Rece | bm25:ranking |
| 40 | misspelled | zapatilas deportivas | ECCEE | EEEEE | EEEEE | Nike Wearallday, Zapatillas Deportivas, Negro, 27  |  |

What the table shows:
- Common and Spanish queries are mostly fine in all three (Exact 0.7-0.83).
- **Negation is not understood**: "dog food no chicken" is IIIII in every system and the top hit is
  a chicken dog food. Units and model numbers are weak: "64gb micro sd card" returns 1 TB cards
  (Substitute), "anker power bank 20000mah" returns 13,000 mAh, "1/4 inch drill bit" has one
  Exact in five. Hard-query Exact share is 0.175-0.25.
- **Misspellings**: BM25 has no fuzzy matching; "bluetoth headphnes" is IIIII for bm25 and gets
  ear tips from the rankers (the dense side). "wireles mouse" and "zapatilas deportivas" recover
  through the dense side.
- **`ltr` has its own ranking failures that `ltr_open` mostly fixes**: "funda movil samsung"
  EIIII (`ltr`) vs EIEEE (`ltr_open`); "iphone chargr cable" EIEEI vs EEEEE. This is the
  train/serve skew found in M ("parque de bolas"), seen again on new queries.
- **Absent products**: "harley davidson exhaust pipe" and "steinway grand piano" are all I with
  no signal that nothing fits; the page shows five confident wrong results.

UI complaints mapped to the four causes:

| Complaint (source) | Cause | Evidence |
|---|---|---|
| L3b page shows the method before showing that search got better (Decision log 2026-12-14, recruiter-eye review) | UI | Layout order; the ranking is not involved. L3c "Design rules" already reorder the page. |
| "parque de bolas": two books at #4 and #5 under `ltr` (Decision log 2026-12-14) | ranking | Train/serve skew in rank and `n_candidates` features; R2 shows the same pattern on new queries (`ltr` I share 0.25, ranking 10 slots; `ltr_open` 0.165, ranking 6). |
| 49-56% of top-5 slots unjudged on the demo (M3) | not a bad result; measurement | Unjudged is not wrong: the judge labels them here, and only 0.165-0.25 of slots are I. The page should not show "Not judged" as if it were a miss. |
| Five confident wrong results for a product the sample does not have (R2 "absent") | coverage (and a UI gap) | No Exact in candidates or probes for "harley davidson exhaust pipe", "steinway grand piano"; the page has no "nothing close" state. |
| Misspellings and negation ("bluetoth headphnes", "dog food no chicken") | retrieval | Matching products are in the sample (title counts above) but not in the served 100; BM25 has no fuzzy match and no query understanding for "no". |
| Known breaks in L3c (decoration, fonts that never load, rotating cloud, `href="#"`) | UI | Styling and markup only; L3c removes them. |
| First call after a fresh image took 51 s (R.md, why) | UI / operations | Cold start; measured again in T-OPS2. |

## R3: train/serve skew and the cost of the full catalogue

**(i) BM25 statistics, demo vs full index** (`skew.bm25_demo_vs_full_index`, the 1,195 test
queries the demo covers, served candidates): median Spearman per field bm25_all 0.9993, title
0.9994, bullets 0.9997, brand 1.0, desc 0.9999; no query below 0.9 in any field. With full-index
BM25 features in place of the demo's, `ltr` keeps 0.9702 [0.966, 0.9742] of its top 5
(`ltr_top5_overlap_full_bm25`). The rebuilt features reproduced the served scores (0 mismatches).
The sample's own IDF and lengths are not what goes wrong.

**(ii) What a visitor gets: setting (b) on the demo** (`skew.setting_b_on_demo` vs
`setting_b_full_index_same_queries`, same 1,195 queries, top 5, `all`):

| System | Exact, demo | Exact, full index | Top-1 Exact, demo | Top-1 Exact, full | Unjudged, demo | Unjudged, full |
|---|---|---|---|---|---|---|
| bm25 | 0.4089 | 0.2671 | 0.5172 | 0.3766 | 0.322 | 0.5816 |
| ltr | 0.4624 | 0.3059 | 0.5925 | 0.4285 | 0.3028 | 0.5682 |
| ltr_open | 0.4924 | 0.3474 | 0.6226 | 0.4661 | 0.2382 | 0.4924 |

`ltr_open` minus `ltr`: on the demo Exact +0.03 [0.0214, 0.0387], top-1 Exact +0.0301 [0.01,
0.0502], Irrelevant +0.0134 [0.0087, 0.0182]; on the full index Exact +0.0415 [0.0331, 0.0497],
top-1 Exact +0.0377 [0.0184, 0.0569]. The skew that matters is the **sample's make-up**, not its
statistics: half of the 50,000 products are these queries' own judged candidates, so the demo
shows more Exact and fewer unjudged slots on them than the full catalogue would (Exact 0.4624 vs
0.3059 for `ltr`). The demo flatters the system on test queries; R2's new queries are the fairer
view of the page.

**(iii) Cost of serving the full catalogue** (`cost`, local WSL2 CPU, not deployed): on disk the
demo index is 156.6 MB; the full catalogue needs BM25 987.6 MB, dense 482.8 MB (fp16) and
products 261.2 MB. Load: demo 0.91 s, about 356 MB RSS; full 10.87 s, about 2,966 MB RSS (RSS is
approximate; the dense fp32 array alone is 952 MB). Retrieval without query encoding, 200
queries: demo p50 9.7 ms / p95 24.3 ms; full (482,105 us + 167,761 es products) p50 37.9 ms / p95
65.5 ms. Image: current Lambda image 4,001.1 MB, full-catalogue estimate 5,576.1 MB against the
10 GB limit. The deployed function peaked at 1,879 MB of its 3,008 MB (`reports/aws_live.json`),
so the full catalogue needs memory raised to roughly 5 GB or more, and about 10 s more load on
each cold start.

Options:
- **Global IDF on the sample.** Measured gain is close to nothing: features already correlate
  0.999 with the full index and `ltr` keeps 97% of its top 5. Not worth the work.
- **Full catalogue.** Removes the flattering sample and lets any query find any ESCI product. Cost:
  image +1.6 GB (estimate 5,576.1 MB, inside 10 GB), memory 3,008 MB to about 5 GB or more (Lambda
  cost per second rises with it), cold-start load about 11 s against under 1 s, retrieval p95 65.5
  ms against 24.3 ms. Not measured on Lambda.
- **Keep the sample and say so.** No cost. The page must say the demo is a 50,000-product sample
  and that test-query results there look better than the measured system (R2 and T-DOC cover the
  wording).
