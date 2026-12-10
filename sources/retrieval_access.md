# Source access for references [12] and [20]

Checked 4 December 2026.

## [12] Cabral et al. (2023)

**Access.** The publisher provides the abstract and selected excerpts. The complete journal article requires institutional access or purchase. An openly available copy of the full article was not located in this check. [Publisher page and abstract](https://www.sciencedirect.com/science/article/pii/S0306437923000017)

**Method and limitation.** In the **Abstract**, the authors describe writing a retrieval query against an entity–relationship model and generating the MongoDB query for a chosen storage layout. The generated queries return results in the same structure across layouts. The database designer must create a mapping between the model and the collections and revise that mapping when the layout changes. This supports checking that the same order query returns equivalent data under each layout in our study. [Abstract](https://www.sciencedirect.com/science/article/pii/S0306437923000017)

## [20] Gupta et al. (2023)

**Access.** PubMed Central provides the complete public author manuscript. The architecture and conclusion were checked directly. [Full author manuscript](https://pmc.ncbi.nlm.nih.gov/articles/PMC10236925/)

**Method and limitation.** In **§3.1.2, Alternative Architecture Designs**, the authors describe a proxy between the client and MongoDB. For a read, it can apply access rules before forwarding the request or after receiving the response. For a write, it must check before forwarding. In **§7, Conclusions**, the authors say the implementation supports restrictions based on a document field’s name. They leave rules based on the value stored in that field for future work. This paper describes a separate access-control system. Our study’s MongoDB role checks do not evaluate that system. [Author manuscript, §§3.1.2 and 7](https://pmc.ncbi.nlm.nih.gov/articles/PMC10236925/)
