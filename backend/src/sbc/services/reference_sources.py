"""Registry of well-known external authorities SBC integrates with.

These are *reference metadata* about data providers (names, URLs, licences),
not biological records. Registering them up front gives importers in later
modules a stable ``data_source_id`` to attach provenance to.
"""

from __future__ import annotations

from sbc.api.schemas import DataSourceCreate
from sbc.models.enums import DataSourceType

WELL_KNOWN_DATA_SOURCES: tuple[DataSourceCreate, ...] = (
    DataSourceCreate(
        code="ncbi_taxonomy",
        name="NCBI Taxonomy",
        source_type=DataSourceType.TAXONOMIC_AUTHORITY,
        homepage_url="https://www.ncbi.nlm.nih.gov/taxonomy",
        api_url="https://eutils.ncbi.nlm.nih.gov/entrez/eutils/",
        license="Public domain (NCBI data usage policy)",
        citation="Schoch CL, et al. NCBI Taxonomy: a comprehensive update on curation, "
        "resources and tools. Database (Oxford). 2020.",
    ),
    DataSourceCreate(
        code="gbif_backbone",
        name="GBIF Backbone Taxonomy",
        source_type=DataSourceType.TAXONOMIC_AUTHORITY,
        homepage_url="https://www.gbif.org/dataset/d7dddbf4-2cf0-4f39-9b2a-bb099caae36c",
        api_url="https://api.gbif.org/v1/",
        license="CC BY 4.0",
    ),
    DataSourceCreate(
        code="catalogue_of_life",
        name="Catalogue of Life",
        source_type=DataSourceType.TAXONOMIC_AUTHORITY,
        homepage_url="https://www.catalogueoflife.org/",
        api_url="https://api.checklistbank.org/",
        license="CC BY 4.0",
    ),
    DataSourceCreate(
        code="gbif_occurrences",
        name="GBIF Occurrence Index",
        source_type=DataSourceType.BIODIVERSITY_AGGREGATOR,
        homepage_url="https://www.gbif.org/occurrence/search",
        api_url="https://api.gbif.org/v1/occurrence/",
        license="Per-dataset (CC0 / CC BY / CC BY-NC)",
    ),
    DataSourceCreate(
        code="inaturalist",
        name="iNaturalist",
        source_type=DataSourceType.BIODIVERSITY_AGGREGATOR,
        homepage_url="https://www.inaturalist.org/",
        api_url="https://api.inaturalist.org/v1/",
        license="Per-observation (CC0 / CC BY / CC BY-NC / all rights reserved)",
    ),
    DataSourceCreate(
        code="ncbi_genbank",
        name="NCBI GenBank / Nucleotide",
        source_type=DataSourceType.SEQUENCE_DATABASE,
        homepage_url="https://www.ncbi.nlm.nih.gov/nuccore",
        api_url="https://eutils.ncbi.nlm.nih.gov/entrez/eutils/",
        license="Public domain (NCBI data usage policy)",
    ),
    DataSourceCreate(
        code="ncbi_datasets",
        name="NCBI Datasets (Genome / Assembly / BioProject / BioSample)",
        source_type=DataSourceType.SEQUENCE_DATABASE,
        homepage_url="https://www.ncbi.nlm.nih.gov/datasets/",
        api_url="https://api.ncbi.nlm.nih.gov/datasets/v2/",
        license="Public domain (NCBI data usage policy)",
    ),
    DataSourceCreate(
        code="ensembl",
        name="Ensembl",
        source_type=DataSourceType.SEQUENCE_DATABASE,
        homepage_url="https://www.ensembl.org/",
        api_url="https://rest.ensembl.org/",
        license="Apache 2.0 (code) / open data",
    ),
    DataSourceCreate(
        code="pubmed",
        name="PubMed (NCBI E-utilities)",
        source_type=DataSourceType.LITERATURE_INDEX,
        homepage_url="https://pubmed.ncbi.nlm.nih.gov/",
        api_url="https://eutils.ncbi.nlm.nih.gov/entrez/eutils/",
        license="NCBI data usage policy",
    ),
    DataSourceCreate(
        code="europe_pmc",
        name="Europe PMC",
        source_type=DataSourceType.LITERATURE_INDEX,
        homepage_url="https://europepmc.org/",
        api_url="https://www.ebi.ac.uk/europepmc/webservices/rest/",
        license="Europe PMC terms of use",
    ),
    DataSourceCreate(
        code="crossref",
        name="Crossref",
        source_type=DataSourceType.LITERATURE_INDEX,
        homepage_url="https://www.crossref.org/",
        api_url="https://api.crossref.org/",
        license="Crossref metadata (CC0 for most fields)",
    ),
    DataSourceCreate(
        code="openalex",
        name="OpenAlex",
        source_type=DataSourceType.LITERATURE_INDEX,
        homepage_url="https://openalex.org/",
        api_url="https://api.openalex.org/",
        license="CC0",
    ),
    DataSourceCreate(
        code="protected_planet_wdpa",
        name="Protected Planet - World Database on Protected Areas (WDPA)",
        source_type=DataSourceType.GEOSPATIAL_PROVIDER,
        homepage_url="https://www.protectedplanet.net/",
        api_url="https://api.protectedplanet.net/",
        license="WDPA terms and conditions (non-commercial, attribution; no redistribution)",
    ),
    DataSourceCreate(
        code="global_forest_watch",
        name="Global Forest Watch",
        source_type=DataSourceType.GEOSPATIAL_PROVIDER,
        homepage_url="https://www.globalforestwatch.org/",
        api_url="https://data-api.globalforestwatch.org/",
        license="Per-dataset (see GFW data policy)",
    ),
    DataSourceCreate(
        code="iucn_red_list",
        name="IUCN Red List of Threatened Species",
        source_type=DataSourceType.OTHER,
        homepage_url="https://www.iucnredlist.org/",
        api_url="https://api.iucnredlist.org/",
        license="IUCN Red List terms of use (non-commercial, attribution)",
    ),
    DataSourceCreate(
        code="sbc_manual_curation",
        name="SBC manual curation",
        source_type=DataSourceType.MANUAL_CURATION,
        description="Records entered or corrected by SBC curators, with cited justification.",
        license="CC BY 4.0",
    ),
)
