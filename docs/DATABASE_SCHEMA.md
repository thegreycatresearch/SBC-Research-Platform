# SBC Research Platform - Database Schema

PostgreSQL 16 with PostGIS 3.4. Migration: `97a8ff112c27 core foundation`.
Conventions: UUID primary keys (`id`), `created_at` / `updated_at` with
`timestamptz`, JSONB for semi-structured `extra` payloads, native enum types in
schema `core`, constraint names generated from
`sbc.models.base.NAMING_CONVENTION` (`pk_`, `fk_`, `uq_`, `ck_`, `ix_`).

## Common column groups (mixins)

| Mixin | Columns |
| --- | --- |
| `UUIDPrimaryKeyMixin` | `id uuid PK default gen_random_uuid()` |
| `TimestampMixin` | `created_at`, `updated_at` |
| `AccessionMixin` | `accession varchar(32) UNIQUE NOT NULL default core.next_accession('<PREFIX>')` |
| `ProvenanceMixin` | `data_source_id → core.data_sources (NOT NULL, RESTRICT)`, `import_batch_id → core.import_batches (SET NULL)`, `raw_record_id → staging.raw_records (SET NULL)`, `source_record_id`, `source_url`, `retrieved_at`, `license`, `provenance_notes` |
| `ScientificRecordMixin` | UUID + timestamps + provenance + `version int NOT NULL default 1`; audited |

## Database objects outside tables

| Object | Purpose |
| --- | --- |
| extension `postgis` | geometry types and functions |
| schemas | `core`, `staging`, `audit`, `taxonomy`, `geo`, `biodiversity`, `genomics`, `sequences`, `literature`, `projects`, `analysis` |
| sequences `core.accession_<prefix>_seq` | one per accession prefix (`src`, `dset`, `tax`, `org`, `loc`, `occ`, `samp`, `gres`, `seq`, `pub`, `prj`, `anl`) |
| function `core.next_accession(prefix text) → text` | returns `SBC-<PREFIX>-<8+ digits>` |
| table `public.alembic_version` | Alembic bookkeeping |

## Enum types (schema `core`)

| Type | Values |
| --- | --- |
| `data_source_type` | taxonomic_authority, biodiversity_aggregator, sequence_database, literature_index, geospatial_provider, museum_collection, publication, internal_project, manual_curation, other |
| `import_status` | pending, running, completed, completed_with_errors, failed, cancelled |
| `raw_record_status` | received, normalized, rejected, superseded |
| `audit_action` | insert, update, delete |
| `taxon_rank` | domain, kingdom, phylum, class, order, superfamily, family, subfamily, tribe, genus, subgenus, species, subspecies, variety, form, unranked |
| `taxonomic_status` | accepted, synonym, doubtful, provisionally_accepted, misapplied |
| `taxon_name_type` | common_name, synonym, basionym, misspelling, historical |
| `iucn_category` | EX, EW, CR, EN, VU, NT, LC, DD, NE |
| `coordinate_sensitivity` | public, generalized, restricted |
| `basis_of_record` | HumanObservation, MachineObservation, PreservedSpecimen, FossilSpecimen, LivingSpecimen, MaterialSample, MaterialCitation, Occurrence (Darwin Core) |
| `occurrence_status` | present, absent |
| `evidence_type` | observed, inferred, predicted |
| `verification_status` | unverified, needs_review, verified, rejected |
| `sample_type` | tissue, blood, hair, scat, saliva, bone, skin, environmental_dna, whole_organism, dna_extract, rna_extract, other |
| `genetic_resource_type` | genome_assembly, gene, marker, mitogenome, variant_set, primer_set, transcriptome, other |
| `molecule_type` | genomic_dna, mitochondrial_dna, ribosomal_dna, rna, mrna, cds, protein, transcript, other |
| `sequence_storage_backend` | inline, file, object_store, external |
| `publication_type` | journal_article, book, book_chapter, report, thesis, preprint, dataset, conference_paper, other |
| `project_status` | planned, active, completed, archived |
| `analysis_status` | pending, running, succeeded, failed, cancelled |
| `link_role` | describes, cites, input, output, source_of, related |

---

## Schema `core`

### `core.data_sources` (accession `SRC`)
Authorities and origins of data (NCBI, GBIF, a publication, an internal project).

| Column | Type | Notes |
| --- | --- | --- |
| `code` | varchar(64) | UNIQUE; `ck_code_lowercase`, `ck_code_format` `^[a-z0-9][a-z0-9_.-]{1,62}$` |
| `name` | varchar(255) | NOT NULL |
| `source_type` | `data_source_type` | NOT NULL |
| `description`, `homepage_url`, `api_url`, `citation` | text | |
| `license` | varchar(128) | |
| `contact` | varchar(255) | |
| `is_active` | boolean | default true |
| `extra` | jsonb | default `{}` |

### `core.import_batches`
One execution of an importer.

| Column | Type | Notes |
| --- | --- | --- |
| `data_source_id` | uuid → data_sources | NOT NULL, RESTRICT |
| `importer` | varchar(128) | NOT NULL |
| `importer_version` | varchar(64) | |
| `status` | `import_status` | default pending |
| `parameters` | jsonb | default `{}` |
| `started_at`, `finished_at` | timestamptz | `ck_finished_after_started` |
| `record_count`, `error_count` | int | default 0, `>= 0` |
| `source_snapshot_checksum` | varchar(128) | |
| `log` | text | |
| `initiated_by` | varchar(255) | |

Index: `ix_import_batches_source_started (data_source_id, started_at)`.

### `core.external_datasets` (accession `DSET`)
Named external datasets (a GBIF dataset, a WDPA release, a forest-cover product).

| Column | Type | Notes |
| --- | --- | --- |
| `data_source_id` | uuid → data_sources | NOT NULL, indexed |
| `external_key` | varchar(255) | NOT NULL |
| `title` | text | NOT NULL |
| `description` | text | |
| `dataset_type` | varchar(64) | |
| `version` | varchar(64) | default `unversioned` |
| `doi`, `landing_url`, `download_url`, `citation` | | |
| `license` | varchar(128) | |
| `release_date` | date | |
| `retrieved_at` | timestamptz | |
| `checksum` | varchar(128) | |
| `spatial_resolution` | varchar(64) | |
| `temporal_coverage` | varchar(128) | |
| `extra` | jsonb | |

Unique: `(data_source_id, external_key, version)`.

### `core.external_identifiers`
Cross-references from any SBC entity to identifiers issued by other authorities.

| Column | Type | Notes |
| --- | --- | --- |
| `entity_table` | varchar(128) | e.g. `taxonomy.taxa` |
| `entity_id` | uuid | |
| `data_source_id` | uuid → data_sources | NOT NULL |
| `identifier_type` | varchar(64) | e.g. `ncbi_taxid`, `gbif_key`, `doi` |
| `identifier_value` | varchar(255) | NOT NULL |
| `url` | text | |
| `is_primary` | boolean | default false |
| `retrieved_at` | timestamptz | |

Unique: `(entity_table, entity_id, data_source_id, identifier_type)`.
Indexes: `ix_external_identifiers_lookup (data_source_id, identifier_type, identifier_value)`, `ix_external_identifiers_entity (entity_table, entity_id)`.

## Schema `staging`

### `staging.raw_records`
Verbatim payloads as received from a source.

| Column | Type | Notes |
| --- | --- | --- |
| `import_batch_id` | uuid → core.import_batches | NOT NULL, CASCADE, indexed |
| `data_source_id` | uuid → core.data_sources | NOT NULL |
| `record_type` | varchar(64) | source-specific kind |
| `source_record_id` | varchar(255) | |
| `payload` | jsonb | NOT NULL |
| `payload_sha256` | varchar(64) | NOT NULL |
| `content_type` | varchar(64) | default `application/json` |
| `retrieved_at` | timestamptz | NOT NULL |
| `status` | `raw_record_status` | default received |
| `normalized_table`, `normalized_id` | | back-link to the normalised row |
| `rejection_reason` | text | |
| `processed_at` | timestamptz | |

Unique: `(import_batch_id, source_record_id, payload_sha256)`.
Indexes: `ix_raw_records_source_lookup (data_source_id, record_type, source_record_id)`, `ix_raw_records_normalized (normalized_table, normalized_id)`.

## Schema `audit`

### `audit.audit_log`

| Column | Type | Notes |
| --- | --- | --- |
| `entity_table` | varchar(128) | |
| `entity_id` | uuid | |
| `action` | `audit_action` | |
| `occurred_at` | timestamptz | default now() |
| `actor` | varchar(255) | null for anonymous/system |
| `request_id` | varchar(64) | indexed |
| `changes` | jsonb | diff `{col: {old,new}}` on update; full state on insert/delete |
| `reason` | text | |

Indexes: `ix_audit_log_entity (entity_table, entity_id, occurred_at)`, `ix_audit_log_occurred_at`.

### `audit.record_versions`

| Column | Type | Notes |
| --- | --- | --- |
| `entity_table`, `entity_id` | | |
| `version` | int | the superseded version number |
| `snapshot` | jsonb | full column state of that version |
| `valid_from`, `valid_to` | timestamptz | |
| `actor`, `request_id` | | |

Unique: `(entity_table, entity_id, version)`.

## Schema `taxonomy`

### `taxonomy.taxa` (accession `TAX`, scientific record)

| Column | Type | Notes |
| --- | --- | --- |
| `scientific_name` | varchar(255) | incl. authorship when known |
| `canonical_name` | varchar(255) | without authorship |
| `authorship` | varchar(255) | |
| `rank` | `taxon_rank` | NOT NULL |
| `status` | `taxonomic_status` | default accepted |
| `parent_id` | uuid → taxa | RESTRICT; `ck_not_own_parent` |
| `accepted_taxon_id` | uuid → taxa | RESTRICT; `ck_not_own_synonym`; `ck_synonym_has_accepted` (status = synonym ⇒ NOT NULL) |
| `name_published_in_year` | int | |
| `remarks` | text | |
| `extra` | jsonb | |

Unique: `(data_source_id, scientific_name, rank, parent_id) NULLS NOT DISTINCT`.
Indexes: `ix_taxa_canonical_name_lower (lower(canonical_name))`, `ix_taxa_parent`, `ix_taxa_rank_status`, FK indexes on provenance columns.

### `taxonomy.taxon_names`

| Column | Type | Notes |
| --- | --- | --- |
| `taxon_id` | uuid → taxa | CASCADE, indexed |
| `name` | varchar(255) | |
| `name_type` | `taxon_name_type` | |
| `language` | varchar(16) | BCP-47, default `und` |
| `is_preferred` | boolean | default false |
| `data_source_id` | uuid → core.data_sources | NOT NULL |
| `source_record_id` | varchar(255) | |

Unique: `(taxon_id, name, name_type, language)`. Index: `lower(name)`.

### `taxonomy.organisms` (accession `ORG`, scientific record)

| Column | Type | Notes |
| --- | --- | --- |
| `taxon_id` | uuid → taxa | NOT NULL, UNIQUE |
| `preferred_common_name` | varchar(255) | |
| `summary` | text | |
| `iucn_category` | `iucn_category` | |
| `iucn_assessment_year` | int | |
| `is_focal_species` | boolean | default false |
| `is_sensitive` | boolean | default false; drives default location sensitivity |
| `extra` | jsonb | |

## Schema `geo`

### `geo.locations` (accession `LOC`, scientific record)

| Column | Type | Notes |
| --- | --- | --- |
| `name` | varchar(255) | |
| `locality` | text | dwc:locality |
| `country_code` | varchar(2) | `ck_country_iso2` `^[A-Z]{2}$` |
| `state_province` | varchar(128) | |
| `geom` | geometry(Point, 4326) | exact position; GiST `ix_locations_geom` |
| `coordinate_uncertainty_m` | float | `>= 0` |
| `elevation_m` | float | between -500 and 9000 |
| `geodetic_datum` | varchar(32) | default `EPSG:4326` |
| `georeference_protocol` | text | |
| `sensitivity` | `coordinate_sensitivity` | default **generalized** |
| `extra` | jsonb | |

Index: `ix_locations_country_region (country_code, state_province)`.

## Schema `biodiversity`

### `biodiversity.occurrences` (accession `OCC`, scientific record)
Darwin Core aligned.

| Column | Type | Notes |
| --- | --- | --- |
| `taxon_id` | uuid → taxonomy.taxa | NOT NULL, RESTRICT |
| `location_id` | uuid → geo.locations | RESTRICT |
| `project_id` | uuid → projects.research_projects | SET NULL |
| `sample_id` | uuid → genomics.biological_samples | SET NULL |
| `occurrence_id` | varchar(255) | UNIQUE; dwc:occurrenceID |
| `basis_of_record` | `basis_of_record` | NOT NULL |
| `scientific_name_verbatim` | varchar(255) | as given by source |
| `event_date_start`, `event_date_end` | timestamptz | `ck_event_dates_ordered`, `ck_event_not_in_future` |
| `event_date_verbatim` | varchar(128) | |
| `recorded_by`, `identified_by` | text | |
| `date_identified` | timestamptz | |
| `institution_code`, `collection_code` | varchar(64) | |
| `catalog_number` | varchar(128) | |
| `individual_count` | int | `>= 0` |
| `sex` | varchar(32) | |
| `life_stage` | varchar(64) | |
| `occurrence_status` | `occurrence_status` | default present |
| `occurrence_remarks`, `associated_references`, `associated_media` | text | |
| `evidence_type` | `evidence_type` | default observed |
| `verification_status` | `verification_status` | default unverified |
| `verified_by` | varchar(255) | |
| `verified_at` | timestamptz | |
| `quality_flags` | jsonb | validation results |
| `extra` | jsonb | |

Indexes: `(taxon_id, event_date_start)`, `location_id`, `project_id`, `(verification_status, evidence_type)`, `(institution_code, collection_code, catalog_number)`.

## Schema `genomics`

### `genomics.biological_samples` (accession `SAMP`, scientific record)

| Column | Type | Notes |
| --- | --- | --- |
| `taxon_id` | uuid → taxonomy.taxa | NOT NULL |
| `location_id` | uuid → geo.locations | RESTRICT |
| `project_id` | uuid → projects.research_projects | SET NULL |
| `parent_sample_id` | uuid → biological_samples | derived samples |
| `sample_type` | `sample_type` | NOT NULL |
| `field_number` | varchar(128) | |
| `collected_at` | timestamptz | `ck_collected_not_in_future` |
| `collected_by` | varchar(255) | |
| `preservation_method` | varchar(128) | |
| `storage_location` | varchar(255) | |
| `individual_identifier` | varchar(128) | |
| `sex` | varchar(32) | |
| `description` | text | |
| `extra` | jsonb | |

Indexes: `taxon_id`, `project_id`.

### `genomics.genetic_resources` (accession `GRES`, scientific record)

| Column | Type | Notes |
| --- | --- | --- |
| `taxon_id` | uuid → taxonomy.taxa | NOT NULL |
| `sample_id` | uuid → biological_samples | SET NULL |
| `project_id` | uuid → projects.research_projects | SET NULL |
| `resource_type` | `genetic_resource_type` | NOT NULL |
| `name` | varchar(255) | NOT NULL |
| `description` | text | |
| `is_externally_published` | boolean | default true |
| `extra` | jsonb | |

Index: `(taxon_id, resource_type)`.

## Schema `sequences`

### `sequences.sequence_records` (accession `SEQ`, scientific record)

| Column | Type | Notes |
| --- | --- | --- |
| `taxon_id` | uuid → taxonomy.taxa | NOT NULL |
| `sample_id` | uuid → genomics.biological_samples | SET NULL |
| `genetic_resource_id` | uuid → genomics.genetic_resources | SET NULL |
| `sequence_version` | int | default 1, `>= 1` |
| `title` | text | NOT NULL |
| `molecule_type` | `molecule_type` | NOT NULL |
| `length_bp` | bigint | `>= 0` |
| `sha256` | varchar(64) | `^[0-9a-f]{64}$`, indexed |
| `md5` | varchar(32) | |
| `gc_content` | float | |
| `storage_backend` | `sequence_storage_backend` | NOT NULL |
| `storage_uri` | text | required unless backend ∈ {inline, external} |
| `inline_sequence` | text | required iff backend = inline; ≤ 100 000 chars |
| `gene_symbol` | varchar(64) | indexed |
| `product` | varchar(255) | |
| `is_circular` | boolean | default false |
| `extra` | jsonb | |

Unique: `(accession, sequence_version)`. Index: `(taxon_id, molecule_type)`.

## Schema `literature`

### `literature.publications` (accession `PUB`, scientific record)

| Column | Type | Notes |
| --- | --- | --- |
| `title` | text | NOT NULL; index `lower(title)` |
| `abstract` | text | |
| `publication_type` | `publication_type` | default journal_article |
| `doi` | varchar(255) | lowercase, `^10\.[0-9]{4,9}/\S+$`; partial UNIQUE index |
| `pmid` | varchar(16) | numeric; partial UNIQUE index |
| `pmcid` | varchar(16) | |
| `authors` | jsonb | `[{family, given, orcid?, affiliations?}]` |
| `journal` | varchar(255) | |
| `journal_issn` | varchar(16) | |
| `volume`, `issue` | varchar(32) | |
| `pages` | varchar(64) | |
| `publication_year` | int | 1500..2100, indexed |
| `publication_date` | date | |
| `publisher` | varchar(255) | |
| `language` | varchar(16) | |
| `keywords` | jsonb | list |
| `url` | text | |
| `open_access` | boolean | |
| `extra` | jsonb | |

### `literature.publication_links`

| Column | Type | Notes |
| --- | --- | --- |
| `publication_id` | uuid → publications | CASCADE |
| `entity_table`, `entity_id` | | any SBC entity |
| `role` | `link_role` | default describes |
| `notes` | text | |

Unique: `(publication_id, entity_table, entity_id, role)`. Index: `(entity_table, entity_id)`.

## Schema `projects`

### `projects.research_projects` (accession `PRJ`, audited)

| Column | Type | Notes |
| --- | --- | --- |
| `code` | varchar(64) | UNIQUE, lowercase |
| `title` | text | NOT NULL |
| `description` | text | |
| `status` | `project_status` | default planned |
| `start_date`, `end_date` | date | `ck_dates_ordered` |
| `principal_investigator`, `institution` | varchar(255) | |
| `funding`, `permits` | text | |
| `data_license` | varchar(128) | |
| `homepage_url` | text | |
| `version` | int | default 1 |
| `extra` | jsonb | |

## Schema `analysis`

### `analysis.analytical_results` (accession `ANL`, scientific record)

| Column | Type | Notes |
| --- | --- | --- |
| `project_id` | uuid → projects.research_projects | SET NULL |
| `analysis_type` | varchar(64) | indexed |
| `title` | text | NOT NULL |
| `description` | text | |
| `status` | `analysis_status` | default pending; `ck_succeeded_has_finished_at` |
| `tool_name` | varchar(128) | |
| `tool_version` | varchar(64) | |
| `parameters`, `input_checksums`, `execution_environment`, `summary` | jsonb | |
| `started_at`, `finished_at` | timestamptz | `ck_finished_after_started` |
| `output_uri`, `log_uri` | text | |
| `error_message` | text | |
| `executed_by` | varchar(255) | |

Index: `(project_id, status)`.

### `analysis.analysis_entity_links`

| Column | Type | Notes |
| --- | --- | --- |
| `result_id` | uuid → analytical_results | CASCADE |
| `entity_table`, `entity_id` | | input/output entity |
| `role` | `link_role` | NOT NULL |

Index: `(entity_table, entity_id)`.

---

## Changing the schema

1. Edit the models.
2. `cd backend && uv run alembic revision --autogenerate -m "describe change"`.
3. Review the generated file: enum changes, `NULLS NOT DISTINCT`, PostGIS
   columns and data migrations are **not** fully handled by autogenerate.
4. `uv run pytest tests/test_migrations.py` - the drift test must pass.
5. Update this document.
