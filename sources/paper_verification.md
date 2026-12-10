# Primary-text checks for the SEG2102 source register

The reference numbers below match `source_register.csv`. Each status describes the sections actually examined. The links identify the readings without including copies of the papers.

## [6] Bansal et al., 2024

**Suggested reading status:** Full text uploaded by lead author Neha Bansal. Verified Algorithm 3, §4.2.1 and Table 10.

The authors use the data model, the expected workload and estimated data volumes to decide when to embed or reference records. Their e-commerce comparison ran each of 15 queries three times. Table 10 reports geometric mean speedups of 1.2× against the conventional design, 1.1× against the optimized design and 1.3× against QPG. The result varies by query. For read Q11, the proposed schema took 1,842.3 ms and QPG took 1,675.7 ms. The experiment supports measuring individual operations as well as the workload average. Its aggregate speedups apply to its own queries, layouts and data. [Article DOI](https://doi.org/10.1007/s11227-023-05613-5) · [Author-uploaded full text](https://www.researchgate.net/publication/373773137_Schema_generation_for_document_stores_using_workload-driven_approach)

## [11] Roy-Hubara, Sturm and Shoval, 2023

**Suggested reading status:** Published article inspected in a public university-hosted copy. Verified §5.5.2–5.5.4, Table 10 and §6. The copy uses the publisher’s typesetting and is hosted on a University of Cantabria teaching site.

The authors compare a MongoDB design based on data requirements with one that also uses the actions the application must support. In the IMDb example, the eight queries in Table 10 took a total of 416 ms on the baseline and 70 ms on the proposed design. Their aggregation pipelines used 49 and 33 stages in total. Only the difference in stages was statistically significant in the authors’ paired tests (stages *p* = .016, time *p* = .118). The authors flag the small query sample. This distinction matters when using the paper to justify measuring response time alongside query plans. [Article DOI](https://doi.org/10.1016/j.datak.2023.102149) · [Published article, Table 10 on p. 19](https://personales.unican.es/crespoj/informacion/nosql/1-s2.0-S0169023X23000095-main.pdf#page=19)

## [15] Hewasinghage et al., 2021

**Suggested reading status:** Full paper checked in the first author’s doctoral dissertation. The reprint notice on printed p. 60 identifies the journal article by DOI, records permission and explains the revised layout. Verified chapter 4, §1 and §5, especially pp. 80–82.

The authors estimate the relative cost of indexed document reads using storage and cache information. They tested synthetic flat documents in MongoDB and Couchbase. For each configuration, they measured 50,000 reads after the cache stabilized. They normalized the predicted and measured costs before plotting them. The reported 91% average precision describes estimated memory distribution. Their experiment explains why document size, frequency of access and cache state matter when comparing layouts. A claim about p95 for mixed read/write workloads would require additional evidence. [Article DOI](https://doi.org/10.1007/s00778-021-00660-x) · [Author’s reprint and provenance, printed p. 60](https://upcommons.upc.edu/server/api/core/bitstreams/8f0b3085-e808-49a3-ba64-b4c1def2b8d8/content#page=82) · [University article record](https://hdl.handle.net/2117/346433)
