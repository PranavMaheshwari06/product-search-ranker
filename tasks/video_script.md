# Demo video script (2 minutes)

Screen recording of the live demo page, then the repo. Voice: plain and calm, no hype. Audience:
engineers and hiring managers who know search and ML basics. Every number below is copied from
`reports/*.json`.

| Time | On screen | Voice-over |
|---|---|---|
| 0:00-0:10 | Demo page top: hero heading and search box. No action yet. | Product search can fail two ways. Keywords miss the meaning, and meaning misses the exact word. This project uses both, re-ranks the result, and measures whether that helped. |
| 0:10-0:30 | Click the chip "thick socks" (locale US). Let the results list load, scroll slightly so the first rows show. Then click the "ES" toggle and click the chip "sofa piel blanco (ES)". | Searching "thick socks". Each row shows where keyword search and meaning search ranked the product, and where the ranker put it. Now the ES toggle, with "sofa piel blanco". Same pipeline, English and Spanish. |
| 0:30-0:45 | On the first "sofa piel blanco" row, click "Why here?". Hover or point at the two largest factors. Say their names only: the values are live, not report numbers. | "Why here?" splits the score into what each signal added or removed. For this row, the two biggest are: (name the first factor shown), and (name the second factor shown). |
| 0:45-1:00 | Scroll up to the hero. Drag the 3D cloud once, so it turns and the numbered result points are visible. | Behind the search is a cloud of 900 products. It is a PCA down to three dimensions that keeps a 0.1066 share of the variance, so it is rough. Treat it as a picture, not as evidence. |
| 1:00-1:15 | Click "How it ranks" in the nav. Pause on the four steps. | BM25 matches the words. A multilingual e5 model matches the meaning. Each returns up to 200 products. Reciprocal rank fusion keeps 100, and LightGBM re-ranks those 100. |
| 1:15-1:35 | Click "Measured". Point at the BM25 row, then "Fused, no ranker", "Meaning (e5)" and "Ranker (this demo)". Rest on the note under the plot. | On the 11,373 test queries, NDCG@10 is 0.742 for the ranker and 0.6949 for BM25. The 95 percent intervals, 0.7383 to 0.7458 and 0.6909 to 0.699, do not overlap. One weak result: fusion alone scored 0.7227, below meaning alone at 0.7307. Fusing did not help the ordering. |
| 1:35-1:48 | Click "Limits". Point at the first card (0.599), then the second (0.4111). | It still struggles. Queries with "not" or "without" are the weakest group, at 0.599. I also tried an LLM as judge. Its agreement with human labels is only moderate, kappa 0.4111, so human labels stay the reference. |
| 1:48-1:54 | Cut to the repo on GitHub, `deploy/` folder, or the README top. | The demo runs on AWS Lambda, with a 10 dollar budget alert and a kill switch that stops traffic if compute spikes. |
| 1:54-2:00 | README top with the data notice, then the link text. | This is an offline evaluation on ESCI, a public dataset under Apache-2.0. Code and reports: [REPO URL]. |

## Before recording

- Warm the function with one search first. The first call after a quiet spell loads the model and
  can take many seconds; do not record it.
- Reduced motion off in the OS setting, so the cloud turns. The page button should read "Pause
  motion", not "Resume motion".
- Browser zoom at 100%.
- Window 1280 pixels wide.
- Run the first "Why here?" once off camera, so you know which two factors you will read.
- Keep the page at the top before 0:00; the nav links do the scrolling.
