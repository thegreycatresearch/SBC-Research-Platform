"""core foundation

Revision ID: 97a8ff112c27
Revises:
Create Date: 2026-12-23 02:31:55.549081+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "97a8ff112c27"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMAS: tuple[str, ...] = (
    "core",
    "staging",
    "audit",
    "taxonomy",
    "geo",
    "biodiversity",
    "genomics",
    "sequences",
    "literature",
    "projects",
    "analysis",
)

ACCESSION_PREFIXES: tuple[str, ...] = (
    "SRC",
    "DSET",
    "TAX",
    "ORG",
    "LOC",
    "OCC",
    "SAMP",
    "GRES",
    "SEQ",
    "PUB",
    "PRJ",
    "ANL",
)

# Native PostgreSQL enum types (schema "core"). Created once here, referenced with
# create_type=False from the table definitions so shared types are not re-created.
ENUMS: dict[str, list[str]] = {
    "analysis_status": ["pending", "running", "succeeded", "failed", "cancelled"],
    "audit_action": ["insert", "update", "delete"],
    "basis_of_record": [
        "HumanObservation",
        "MachineObservation",
        "PreservedSpecimen",
        "FossilSpecimen",
        "LivingSpecimen",
        "MaterialSample",
        "MaterialCitation",
        "Occurrence",
    ],
    "coordinate_sensitivity": ["public", "generalized", "restricted"],
    "data_source_type": [
        "taxonomic_authority",
        "biodiversity_aggregator",
        "sequence_database",
        "literature_index",
        "geospatial_provider",
        "museum_collection",
        "publication",
        "internal_project",
        "manual_curation",
        "other",
    ],
    "evidence_type": ["observed", "inferred", "predicted"],
    "genetic_resource_type": [
        "genome_assembly",
        "gene",
        "marker",
        "mitogenome",
        "variant_set",
        "primer_set",
        "transcriptome",
        "other",
    ],
    "import_status": [
        "pending",
        "running",
        "completed",
        "completed_with_errors",
        "failed",
        "cancelled",
    ],
    "iucn_category": ["EX", "EW", "CR", "EN", "VU", "NT", "LC", "DD", "NE"],
    "link_role": ["describes", "cites", "input", "output", "source_of", "related"],
    "molecule_type": [
        "genomic_dna",
        "mitochondrial_dna",
        "ribosomal_dna",
        "rna",
        "mrna",
        "cds",
        "protein",
        "transcript",
        "other",
    ],
    "occurrence_status": ["present", "absent"],
    "project_status": ["planned", "active", "completed", "archived"],
    "publication_type": [
        "journal_article",
        "book",
        "book_chapter",
        "report",
        "thesis",
        "preprint",
        "dataset",
        "conference_paper",
        "other",
    ],
    "raw_record_status": ["received", "normalized", "rejected", "superseded"],
    "sample_type": [
        "tissue",
        "blood",
        "hair",
        "scat",
        "saliva",
        "bone",
        "skin",
        "environmental_dna",
        "whole_organism",
        "dna_extract",
        "rna_extract",
        "other",
    ],
    "sequence_storage_backend": ["inline", "file", "object_store", "external"],
    "taxon_name_type": ["common_name", "synonym", "basionym", "misspelling", "historical"],
    "taxon_rank": [
        "domain",
        "kingdom",
        "phylum",
        "class",
        "order",
        "superfamily",
        "family",
        "subfamily",
        "tribe",
        "genus",
        "subgenus",
        "species",
        "subspecies",
        "variety",
        "form",
        "unranked",
    ],
    "taxonomic_status": ["accepted", "synonym", "doubtful", "provisionally_accepted", "misapplied"],
    "verification_status": ["unverified", "needs_review", "verified", "rejected"],
}

NEXT_ACCESSION_FN = """
CREATE OR REPLACE FUNCTION core.next_accession(prefix text) RETURNS text
LANGUAGE plpgsql AS $$
DECLARE
    seq_name text := format('core.accession_%s_seq', lower(prefix));
    n bigint;
BEGIN
    n := nextval(seq_name);
    RETURN format('SBC-%s-%s', upper(prefix), lpad(n::text, 8, '0'));
END;
$$;
"""


def _enum(*values: str, name: str, schema: str = "core") -> postgresql.ENUM:
    return postgresql.ENUM(*values, name=name, schema=schema, create_type=False)


def _create_foundation() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    for schema in SCHEMAS:
        op.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
    for prefix in ACCESSION_PREFIXES:
        op.execute(f"CREATE SEQUENCE IF NOT EXISTS core.accession_{prefix.lower()}_seq START 1")
    op.execute(NEXT_ACCESSION_FN)
    bind = op.get_bind()
    for name, values in ENUMS.items():
        postgresql.ENUM(*values, name=name, schema="core").create(bind, checkfirst=True)


def _drop_foundation() -> None:
    bind = op.get_bind()
    for name, values in ENUMS.items():
        postgresql.ENUM(*values, name=name, schema="core").drop(bind, checkfirst=True)
    op.execute("DROP FUNCTION IF EXISTS core.next_accession(text)")
    for prefix in ACCESSION_PREFIXES:
        op.execute(f"DROP SEQUENCE IF EXISTS core.accession_{prefix.lower()}_seq")
    for schema in reversed(SCHEMAS):
        op.execute(f"DROP SCHEMA IF EXISTS {schema}")


def upgrade() -> None:
    _create_foundation()
    op.create_table(
        "audit_log",
        sa.Column("entity_table", sa.String(length=128), nullable=False),
        sa.Column("entity_id", sa.UUID(), nullable=False),
        sa.Column(
            "action",
            _enum("insert", "update", "delete", name="audit_action", schema="core"),
            nullable=False,
        ),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "actor",
            sa.String(length=255),
            nullable=True,
            comment="User/service principal; null for anonymous or system actions",
        ),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("changes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_log")),
        schema="audit",
    )
    op.create_index(
        op.f("ix_audit_audit_log_request_id"),
        "audit_log",
        ["request_id"],
        unique=False,
        schema="audit",
    )
    op.create_index(
        "ix_audit_log_entity",
        "audit_log",
        ["entity_table", "entity_id", "occurred_at"],
        unique=False,
        schema="audit",
    )
    op.create_index(
        "ix_audit_log_occurred_at", "audit_log", ["occurred_at"], unique=False, schema="audit"
    )
    op.create_table(
        "record_versions",
        sa.Column("entity_table", sa.String(length=128), nullable=False),
        sa.Column("entity_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "valid_from",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actor", sa.String(length=255), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_record_versions")),
        sa.UniqueConstraint(
            "entity_table",
            "entity_id",
            "version",
            name=op.f("uq_record_versions_entity_table_entity_id_version"),
        ),
        schema="audit",
    )
    op.create_table(
        "data_sources",
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column(
            "source_type",
            _enum(
                "taxonomic_authority",
                "biodiversity_aggregator",
                "sequence_database",
                "literature_index",
                "geospatial_provider",
                "museum_collection",
                "publication",
                "internal_project",
                "manual_curation",
                "other",
                name="data_source_type",
                schema="core",
            ),
            nullable=False,
        ),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("homepage_url", sa.Text(), nullable=True),
        sa.Column("api_url", sa.Text(), nullable=True),
        sa.Column("license", sa.String(length=128), nullable=True),
        sa.Column("citation", sa.Text(), nullable=True),
        sa.Column("contact", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "extra",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "accession",
            sa.String(length=32),
            server_default=sa.text("core.next_accession('SRC'::text)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "code ~ '^[a-z0-9][a-z0-9_.-]{1,62}$'", name=op.f("ck_data_sources_code_format")
        ),
        sa.CheckConstraint("code = lower(code)", name=op.f("ck_data_sources_code_lowercase")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_data_sources")),
        sa.UniqueConstraint("accession", name=op.f("uq_data_sources_accession")),
        sa.UniqueConstraint("code", name=op.f("uq_data_sources_code")),
        schema="core",
    )
    op.create_table(
        "research_projects",
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "status",
            _enum(
                "planned", "active", "completed", "archived", name="project_status", schema="core"
            ),
            server_default="planned",
            nullable=False,
        ),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("principal_investigator", sa.String(length=255), nullable=True),
        sa.Column("institution", sa.String(length=255), nullable=True),
        sa.Column("funding", sa.Text(), nullable=True),
        sa.Column(
            "permits", sa.Text(), nullable=True, comment="Research/collection permit references"
        ),
        sa.Column("data_license", sa.String(length=128), nullable=True),
        sa.Column("homepage_url", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "extra",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "accession",
            sa.String(length=32),
            server_default=sa.text("core.next_accession('PRJ'::text)"),
            nullable=False,
        ),
        sa.CheckConstraint("code = lower(code)", name=op.f("ck_research_projects_code_lowercase")),
        sa.CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
            name=op.f("ck_research_projects_dates_ordered"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_research_projects")),
        sa.UniqueConstraint("accession", name=op.f("uq_research_projects_accession")),
        sa.UniqueConstraint("code", name=op.f("uq_research_projects_code")),
        schema="projects",
    )
    op.create_table(
        "external_datasets",
        sa.Column("data_source_id", sa.UUID(), nullable=False),
        sa.Column(
            "external_key",
            sa.String(length=255),
            nullable=False,
            comment="Dataset key/identifier at the source",
        ),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("dataset_type", sa.String(length=64), nullable=True),
        sa.Column("version", sa.String(length=64), server_default="unversioned", nullable=False),
        sa.Column("doi", sa.String(length=255), nullable=True),
        sa.Column("landing_url", sa.Text(), nullable=True),
        sa.Column("download_url", sa.Text(), nullable=True),
        sa.Column("license", sa.String(length=128), nullable=True),
        sa.Column("citation", sa.Text(), nullable=True),
        sa.Column("release_date", sa.Date(), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checksum", sa.String(length=128), nullable=True),
        sa.Column("spatial_resolution", sa.String(length=64), nullable=True),
        sa.Column("temporal_coverage", sa.String(length=128), nullable=True),
        sa.Column(
            "extra",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "accession",
            sa.String(length=32),
            server_default=sa.text("core.next_accession('DSET'::text)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["data_source_id"],
            ["core.data_sources.id"],
            name=op.f("fk_external_datasets_data_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_external_datasets")),
        sa.UniqueConstraint("accession", name=op.f("uq_external_datasets_accession")),
        sa.UniqueConstraint(
            "data_source_id",
            "external_key",
            "version",
            name=op.f("uq_external_datasets_data_source_id_external_key_version"),
        ),
        schema="core",
    )
    op.create_index(
        op.f("ix_core_external_datasets_data_source_id"),
        "external_datasets",
        ["data_source_id"],
        unique=False,
        schema="core",
    )
    op.create_table(
        "external_identifiers",
        sa.Column(
            "entity_table",
            sa.String(length=128),
            nullable=False,
            comment="Qualified table name, e.g. taxonomy.taxa",
        ),
        sa.Column("entity_id", sa.UUID(), nullable=False),
        sa.Column("data_source_id", sa.UUID(), nullable=False),
        sa.Column(
            "identifier_type",
            sa.String(length=64),
            nullable=False,
            comment="e.g. ncbi_taxid, gbif_key, doi, genbank_accession",
        ),
        sa.Column("identifier_value", sa.String(length=255), nullable=False),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("is_primary", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["data_source_id"],
            ["core.data_sources.id"],
            name=op.f("fk_external_identifiers_data_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_external_identifiers")),
        sa.UniqueConstraint(
            "entity_table",
            "entity_id",
            "data_source_id",
            "identifier_type",
            name=op.f(
                "uq_external_identifiers_entity_table_entity_id_data_source_id_identifier_type"
            ),
        ),
        schema="core",
    )
    op.create_index(
        "ix_external_identifiers_entity",
        "external_identifiers",
        ["entity_table", "entity_id"],
        unique=False,
        schema="core",
    )
    op.create_index(
        "ix_external_identifiers_lookup",
        "external_identifiers",
        ["data_source_id", "identifier_type", "identifier_value"],
        unique=False,
        schema="core",
    )
    op.create_table(
        "import_batches",
        sa.Column("data_source_id", sa.UUID(), nullable=False),
        sa.Column(
            "importer",
            sa.String(length=128),
            nullable=False,
            comment="Dotted path / name of the importer implementation",
        ),
        sa.Column("importer_version", sa.String(length=64), nullable=True),
        sa.Column(
            "status",
            _enum(
                "pending",
                "running",
                "completed",
                "completed_with_errors",
                "failed",
                "cancelled",
                name="import_status",
                schema="core",
            ),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "parameters",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("record_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "source_snapshot_checksum",
            sa.String(length=128),
            nullable=True,
            comment="Checksum of the source file/API payload, when applicable",
        ),
        sa.Column("log", sa.Text(), nullable=True),
        sa.Column("initiated_by", sa.String(length=255), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("error_count >= 0", name=op.f("ck_import_batches_error_count_nonneg")),
        sa.CheckConstraint(
            "finished_at IS NULL OR started_at IS NULL OR finished_at >= started_at",
            name=op.f("ck_import_batches_finished_after_started"),
        ),
        sa.CheckConstraint("record_count >= 0", name=op.f("ck_import_batches_record_count_nonneg")),
        sa.ForeignKeyConstraint(
            ["data_source_id"],
            ["core.data_sources.id"],
            name=op.f("fk_import_batches_data_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_batches")),
        schema="core",
    )
    op.create_index(
        "ix_import_batches_source_started",
        "import_batches",
        ["data_source_id", "started_at"],
        unique=False,
        schema="core",
    )
    op.create_table(
        "raw_records",
        sa.Column("import_batch_id", sa.UUID(), nullable=False),
        sa.Column("data_source_id", sa.UUID(), nullable=False),
        sa.Column(
            "record_type",
            sa.String(length=64),
            nullable=False,
            comment="Source-specific record kind, e.g. gbif_occurrence",
        ),
        sa.Column("source_record_id", sa.String(length=255), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("payload_sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "content_type", sa.String(length=64), server_default="application/json", nullable=False
        ),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            _enum(
                "received",
                "normalized",
                "rejected",
                "superseded",
                name="raw_record_status",
                schema="core",
            ),
            server_default="received",
            nullable=False,
        ),
        sa.Column("normalized_table", sa.String(length=128), nullable=True),
        sa.Column("normalized_id", sa.UUID(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["data_source_id"],
            ["core.data_sources.id"],
            name=op.f("fk_raw_records_data_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["import_batch_id"],
            ["core.import_batches.id"],
            name=op.f("fk_raw_records_import_batch_id_import_batches"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_raw_records")),
        sa.UniqueConstraint(
            "import_batch_id",
            "source_record_id",
            "payload_sha256",
            name=op.f("uq_raw_records_import_batch_id_source_record_id_payload_sha256"),
        ),
        schema="staging",
    )
    op.create_index(
        "ix_raw_records_normalized",
        "raw_records",
        ["normalized_table", "normalized_id"],
        unique=False,
        schema="staging",
    )
    op.create_index(
        "ix_raw_records_source_lookup",
        "raw_records",
        ["data_source_id", "record_type", "source_record_id"],
        unique=False,
        schema="staging",
    )
    op.create_index(
        op.f("ix_staging_raw_records_import_batch_id"),
        "raw_records",
        ["import_batch_id"],
        unique=False,
        schema="staging",
    )
    op.create_table(
        "analytical_results",
        sa.Column("project_id", sa.UUID(), nullable=True),
        sa.Column(
            "analysis_type",
            sa.String(length=64),
            nullable=False,
            comment="e.g. blast_search, alignment, phylogeny",
        ),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "status",
            _enum(
                "pending",
                "running",
                "succeeded",
                "failed",
                "cancelled",
                name="analysis_status",
                schema="core",
            ),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("tool_name", sa.String(length=128), nullable=True),
        sa.Column("tool_version", sa.String(length=64), nullable=True),
        sa.Column(
            "parameters",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "input_checksums",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
            comment="{input_name: sha256} for every input file",
        ),
        sa.Column(
            "execution_environment",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "summary",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("output_uri", sa.Text(), nullable=True),
        sa.Column("log_uri", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("executed_by", sa.String(length=255), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "source_record_id",
            sa.String(length=255),
            nullable=True,
            comment="Identifier of this record in the source system",
        ),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column(
            "retrieved_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="When the record was obtained",
        ),
        sa.Column("license", sa.String(length=128), nullable=True),
        sa.Column("provenance_notes", sa.Text(), nullable=True),
        sa.Column("data_source_id", sa.UUID(), nullable=False),
        sa.Column("import_batch_id", sa.UUID(), nullable=True),
        sa.Column("raw_record_id", sa.UUID(), nullable=True),
        sa.Column(
            "accession",
            sa.String(length=32),
            server_default=sa.text("core.next_accession('ANL'::text)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status <> 'succeeded' OR finished_at IS NOT NULL",
            name=op.f("ck_analytical_results_succeeded_has_finished_at"),
        ),
        sa.CheckConstraint(
            "finished_at IS NULL OR started_at IS NULL OR finished_at >= started_at",
            name=op.f("ck_analytical_results_finished_after_started"),
        ),
        sa.ForeignKeyConstraint(
            ["data_source_id"],
            ["core.data_sources.id"],
            name=op.f("fk_analytical_results_data_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["import_batch_id"],
            ["core.import_batches.id"],
            name=op.f("fk_analytical_results_import_batch_id_import_batches"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.research_projects.id"],
            name=op.f("fk_analytical_results_project_id_research_projects"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["raw_record_id"],
            ["staging.raw_records.id"],
            name=op.f("fk_analytical_results_raw_record_id_raw_records"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analytical_results")),
        sa.UniqueConstraint("accession", name=op.f("uq_analytical_results_accession")),
        schema="analysis",
    )
    op.create_index(
        op.f("ix_analysis_analytical_results_data_source_id"),
        "analytical_results",
        ["data_source_id"],
        unique=False,
        schema="analysis",
    )
    op.create_index(
        op.f("ix_analysis_analytical_results_import_batch_id"),
        "analytical_results",
        ["import_batch_id"],
        unique=False,
        schema="analysis",
    )
    op.create_index(
        "ix_analytical_results_project_status",
        "analytical_results",
        ["project_id", "status"],
        unique=False,
        schema="analysis",
    )
    op.create_index(
        "ix_analytical_results_type",
        "analytical_results",
        ["analysis_type"],
        unique=False,
        schema="analysis",
    )
    op.create_table(
        "locations",
        sa.Column("name", sa.String(length=255), nullable=True),
        sa.Column(
            "locality",
            sa.Text(),
            nullable=True,
            comment="Darwin Core 'locality': free-text place description",
        ),
        sa.Column("country_code", sa.String(length=2), nullable=True, comment="ISO 3166-1 alpha-2"),
        sa.Column("state_province", sa.String(length=128), nullable=True),
        sa.Column(
            "geom",
            geoalchemy2.types.Geometry(
                geometry_type="POINT",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
            ),
            nullable=True,
            comment="Exact position (WGS84). Never exposed directly for sensitive records",
        ),
        sa.Column("coordinate_uncertainty_m", sa.Float(), nullable=True),
        sa.Column("elevation_m", sa.Float(), nullable=True),
        sa.Column(
            "geodetic_datum", sa.String(length=32), server_default="EPSG:4326", nullable=False
        ),
        sa.Column("georeference_protocol", sa.Text(), nullable=True),
        sa.Column(
            "sensitivity",
            _enum(
                "public", "generalized", "restricted", name="coordinate_sensitivity", schema="core"
            ),
            server_default="generalized",
            nullable=False,
            comment="Defaults to generalized: exposing exact coordinates is an explicit decision",
        ),
        sa.Column(
            "extra",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "source_record_id",
            sa.String(length=255),
            nullable=True,
            comment="Identifier of this record in the source system",
        ),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column(
            "retrieved_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="When the record was obtained",
        ),
        sa.Column("license", sa.String(length=128), nullable=True),
        sa.Column("provenance_notes", sa.Text(), nullable=True),
        sa.Column("data_source_id", sa.UUID(), nullable=False),
        sa.Column("import_batch_id", sa.UUID(), nullable=True),
        sa.Column("raw_record_id", sa.UUID(), nullable=True),
        sa.Column(
            "accession",
            sa.String(length=32),
            server_default=sa.text("core.next_accession('LOC'::text)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "country_code IS NULL OR country_code ~ '^[A-Z]{2}$'",
            name=op.f("ck_locations_country_iso2"),
        ),
        sa.CheckConstraint(
            "coordinate_uncertainty_m IS NULL OR coordinate_uncertainty_m >= 0",
            name=op.f("ck_locations_uncertainty_nonneg"),
        ),
        sa.CheckConstraint(
            "elevation_m IS NULL OR (elevation_m BETWEEN -500 AND 9000)",
            name=op.f("ck_locations_elevation_plausible"),
        ),
        sa.ForeignKeyConstraint(
            ["data_source_id"],
            ["core.data_sources.id"],
            name=op.f("fk_locations_data_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["import_batch_id"],
            ["core.import_batches.id"],
            name=op.f("fk_locations_import_batch_id_import_batches"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["raw_record_id"],
            ["staging.raw_records.id"],
            name=op.f("fk_locations_raw_record_id_raw_records"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_locations")),
        sa.UniqueConstraint("accession", name=op.f("uq_locations_accession")),
        schema="geo",
    )
    op.create_index(
        op.f("ix_geo_locations_data_source_id"),
        "locations",
        ["data_source_id"],
        unique=False,
        schema="geo",
    )
    op.create_index(
        op.f("ix_geo_locations_import_batch_id"),
        "locations",
        ["import_batch_id"],
        unique=False,
        schema="geo",
    )
    op.create_index(
        "ix_locations_country_region",
        "locations",
        ["country_code", "state_province"],
        unique=False,
        schema="geo",
    )
    op.create_index(
        "ix_locations_geom",
        "locations",
        ["geom"],
        unique=False,
        schema="geo",
        postgresql_using="gist",
    )
    op.create_table(
        "publications",
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("abstract", sa.Text(), nullable=True),
        sa.Column(
            "publication_type",
            _enum(
                "journal_article",
                "book",
                "book_chapter",
                "report",
                "thesis",
                "preprint",
                "dataset",
                "conference_paper",
                "other",
                name="publication_type",
                schema="core",
            ),
            server_default="journal_article",
            nullable=False,
        ),
        sa.Column("doi", sa.String(length=255), nullable=True),
        sa.Column("pmid", sa.String(length=16), nullable=True),
        sa.Column("pmcid", sa.String(length=16), nullable=True),
        sa.Column(
            "authors",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
            comment="[{family, given, orcid?, affiliations?: []}] in author order",
        ),
        sa.Column("journal", sa.String(length=255), nullable=True),
        sa.Column("journal_issn", sa.String(length=16), nullable=True),
        sa.Column("volume", sa.String(length=32), nullable=True),
        sa.Column("issue", sa.String(length=32), nullable=True),
        sa.Column("pages", sa.String(length=64), nullable=True),
        sa.Column("publication_year", sa.Integer(), nullable=True),
        sa.Column("publication_date", sa.Date(), nullable=True),
        sa.Column("publisher", sa.String(length=255), nullable=True),
        sa.Column("language", sa.String(length=16), nullable=True),
        sa.Column(
            "keywords",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("open_access", sa.Boolean(), nullable=True),
        sa.Column(
            "extra",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "source_record_id",
            sa.String(length=255),
            nullable=True,
            comment="Identifier of this record in the source system",
        ),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column(
            "retrieved_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="When the record was obtained",
        ),
        sa.Column("license", sa.String(length=128), nullable=True),
        sa.Column("provenance_notes", sa.Text(), nullable=True),
        sa.Column("data_source_id", sa.UUID(), nullable=False),
        sa.Column("import_batch_id", sa.UUID(), nullable=True),
        sa.Column("raw_record_id", sa.UUID(), nullable=True),
        sa.Column(
            "accession",
            sa.String(length=32),
            server_default=sa.text("core.next_accession('PUB'::text)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "doi IS NULL OR doi ~ '^10\\.[0-9]{4,9}/\\S+$'", name=op.f("ck_publications_doi_format")
        ),
        sa.CheckConstraint(
            "pmid IS NULL OR pmid ~ '^[0-9]+$'", name=op.f("ck_publications_pmid_numeric")
        ),
        sa.CheckConstraint(
            "doi IS NULL OR doi = lower(doi)", name=op.f("ck_publications_doi_lowercase")
        ),
        sa.CheckConstraint(
            "publication_year IS NULL OR publication_year BETWEEN 1500 AND 2100",
            name=op.f("ck_publications_year_plausible"),
        ),
        sa.ForeignKeyConstraint(
            ["data_source_id"],
            ["core.data_sources.id"],
            name=op.f("fk_publications_data_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["import_batch_id"],
            ["core.import_batches.id"],
            name=op.f("fk_publications_import_batch_id_import_batches"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["raw_record_id"],
            ["staging.raw_records.id"],
            name=op.f("fk_publications_raw_record_id_raw_records"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_publications")),
        sa.UniqueConstraint("accession", name=op.f("uq_publications_accession")),
        schema="literature",
    )
    op.create_index(
        op.f("ix_literature_publications_data_source_id"),
        "publications",
        ["data_source_id"],
        unique=False,
        schema="literature",
    )
    op.create_index(
        op.f("ix_literature_publications_import_batch_id"),
        "publications",
        ["import_batch_id"],
        unique=False,
        schema="literature",
    )
    op.create_index(
        "ix_publications_doi",
        "publications",
        ["doi"],
        unique=True,
        schema="literature",
        postgresql_where=sa.text("doi IS NOT NULL"),
    )
    op.create_index(
        "ix_publications_pmid",
        "publications",
        ["pmid"],
        unique=True,
        schema="literature",
        postgresql_where=sa.text("pmid IS NOT NULL"),
    )
    op.create_index(
        "ix_publications_title_lower",
        "publications",
        [sa.literal_column("lower(title)")],
        unique=False,
        schema="literature",
    )
    op.create_index(
        "ix_publications_year",
        "publications",
        ["publication_year"],
        unique=False,
        schema="literature",
    )
    op.create_table(
        "taxa",
        sa.Column(
            "scientific_name",
            sa.String(length=255),
            nullable=False,
            comment="Full name incl. authorship if known",
        ),
        sa.Column(
            "canonical_name",
            sa.String(length=255),
            nullable=False,
            comment="Name without authorship, e.g. 'Catopuma badia'",
        ),
        sa.Column("authorship", sa.String(length=255), nullable=True),
        sa.Column(
            "rank",
            _enum(
                "domain",
                "kingdom",
                "phylum",
                "class",
                "order",
                "superfamily",
                "family",
                "subfamily",
                "tribe",
                "genus",
                "subgenus",
                "species",
                "subspecies",
                "variety",
                "form",
                "unranked",
                name="taxon_rank",
                schema="core",
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            _enum(
                "accepted",
                "synonym",
                "doubtful",
                "provisionally_accepted",
                "misapplied",
                name="taxonomic_status",
                schema="core",
            ),
            server_default="accepted",
            nullable=False,
        ),
        sa.Column("parent_id", sa.UUID(), nullable=True),
        sa.Column("accepted_taxon_id", sa.UUID(), nullable=True),
        sa.Column("name_published_in_year", sa.Integer(), nullable=True),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column(
            "extra",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "source_record_id",
            sa.String(length=255),
            nullable=True,
            comment="Identifier of this record in the source system",
        ),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column(
            "retrieved_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="When the record was obtained",
        ),
        sa.Column("license", sa.String(length=128), nullable=True),
        sa.Column("provenance_notes", sa.Text(), nullable=True),
        sa.Column("data_source_id", sa.UUID(), nullable=False),
        sa.Column("import_batch_id", sa.UUID(), nullable=True),
        sa.Column("raw_record_id", sa.UUID(), nullable=True),
        sa.Column(
            "accession",
            sa.String(length=32),
            server_default=sa.text("core.next_accession('TAX'::text)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(status = 'synonym' AND accepted_taxon_id IS NOT NULL) OR status <> 'synonym'",
            name=op.f("ck_taxa_synonym_has_accepted"),
        ),
        sa.CheckConstraint("id <> accepted_taxon_id", name=op.f("ck_taxa_not_own_synonym")),
        sa.CheckConstraint("id <> parent_id", name=op.f("ck_taxa_not_own_parent")),
        sa.ForeignKeyConstraint(
            ["accepted_taxon_id"],
            ["taxonomy.taxa.id"],
            name=op.f("fk_taxa_accepted_taxon_id_taxa"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["data_source_id"],
            ["core.data_sources.id"],
            name=op.f("fk_taxa_data_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["import_batch_id"],
            ["core.import_batches.id"],
            name=op.f("fk_taxa_import_batch_id_import_batches"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["taxonomy.taxa.id"],
            name=op.f("fk_taxa_parent_id_taxa"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["raw_record_id"],
            ["staging.raw_records.id"],
            name=op.f("fk_taxa_raw_record_id_raw_records"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_taxa")),
        sa.UniqueConstraint("accession", name=op.f("uq_taxa_accession")),
        sa.UniqueConstraint(
            "data_source_id",
            "scientific_name",
            "rank",
            "parent_id",
            name=op.f("uq_taxa_data_source_id_scientific_name_rank_parent_id"),
            postgresql_nulls_not_distinct=True,
        ),
        schema="taxonomy",
    )
    op.create_index(
        "ix_taxa_canonical_name_lower",
        "taxa",
        [sa.literal_column("lower(canonical_name)")],
        unique=False,
        schema="taxonomy",
    )
    op.create_index("ix_taxa_parent", "taxa", ["parent_id"], unique=False, schema="taxonomy")
    op.create_index(
        "ix_taxa_rank_status", "taxa", ["rank", "status"], unique=False, schema="taxonomy"
    )
    op.create_index(
        op.f("ix_taxonomy_taxa_data_source_id"),
        "taxa",
        ["data_source_id"],
        unique=False,
        schema="taxonomy",
    )
    op.create_index(
        op.f("ix_taxonomy_taxa_import_batch_id"),
        "taxa",
        ["import_batch_id"],
        unique=False,
        schema="taxonomy",
    )
    op.create_table(
        "analysis_entity_links",
        sa.Column("result_id", sa.UUID(), nullable=False),
        sa.Column("entity_table", sa.String(length=128), nullable=False),
        sa.Column("entity_id", sa.UUID(), nullable=False),
        sa.Column(
            "role",
            _enum(
                "describes",
                "cites",
                "input",
                "output",
                "source_of",
                "related",
                name="link_role",
                schema="core",
            ),
            nullable=False,
        ),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["result_id"],
            ["analysis.analytical_results.id"],
            name=op.f("fk_analysis_entity_links_result_id_analytical_results"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analysis_entity_links")),
        schema="analysis",
    )
    op.create_index(
        "ix_analysis_entity_links_entity",
        "analysis_entity_links",
        ["entity_table", "entity_id"],
        unique=False,
        schema="analysis",
    )
    op.create_table(
        "biological_samples",
        sa.Column("taxon_id", sa.UUID(), nullable=False),
        sa.Column("location_id", sa.UUID(), nullable=True),
        sa.Column("project_id", sa.UUID(), nullable=True),
        sa.Column(
            "parent_sample_id",
            sa.UUID(),
            nullable=True,
            comment="Derived samples (e.g. DNA extract from a tissue sample)",
        ),
        sa.Column(
            "sample_type",
            _enum(
                "tissue",
                "blood",
                "hair",
                "scat",
                "saliva",
                "bone",
                "skin",
                "environmental_dna",
                "whole_organism",
                "dna_extract",
                "rna_extract",
                "other",
                name="sample_type",
                schema="core",
            ),
            nullable=False,
        ),
        sa.Column("field_number", sa.String(length=128), nullable=True),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("collected_by", sa.String(length=255), nullable=True),
        sa.Column("preservation_method", sa.String(length=128), nullable=True),
        sa.Column("storage_location", sa.String(length=255), nullable=True),
        sa.Column(
            "individual_identifier",
            sa.String(length=128),
            nullable=True,
            comment="Identifier for the individual animal, if known",
        ),
        sa.Column("sex", sa.String(length=32), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "extra",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "source_record_id",
            sa.String(length=255),
            nullable=True,
            comment="Identifier of this record in the source system",
        ),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column(
            "retrieved_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="When the record was obtained",
        ),
        sa.Column("license", sa.String(length=128), nullable=True),
        sa.Column("provenance_notes", sa.Text(), nullable=True),
        sa.Column("data_source_id", sa.UUID(), nullable=False),
        sa.Column("import_batch_id", sa.UUID(), nullable=True),
        sa.Column("raw_record_id", sa.UUID(), nullable=True),
        sa.Column(
            "accession",
            sa.String(length=32),
            server_default=sa.text("core.next_accession('SAMP'::text)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "collected_at IS NULL OR collected_at <= now() + interval '1 day'",
            name=op.f("ck_biological_samples_collected_not_in_future"),
        ),
        sa.ForeignKeyConstraint(
            ["data_source_id"],
            ["core.data_sources.id"],
            name=op.f("fk_biological_samples_data_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["import_batch_id"],
            ["core.import_batches.id"],
            name=op.f("fk_biological_samples_import_batch_id_import_batches"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["location_id"],
            ["geo.locations.id"],
            name=op.f("fk_biological_samples_location_id_locations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["parent_sample_id"],
            ["genomics.biological_samples.id"],
            name=op.f("fk_biological_samples_parent_sample_id_biological_samples"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.research_projects.id"],
            name=op.f("fk_biological_samples_project_id_research_projects"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["raw_record_id"],
            ["staging.raw_records.id"],
            name=op.f("fk_biological_samples_raw_record_id_raw_records"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["taxon_id"],
            ["taxonomy.taxa.id"],
            name=op.f("fk_biological_samples_taxon_id_taxa"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_biological_samples")),
        sa.UniqueConstraint("accession", name=op.f("uq_biological_samples_accession")),
        schema="genomics",
    )
    op.create_index(
        "ix_biological_samples_project",
        "biological_samples",
        ["project_id"],
        unique=False,
        schema="genomics",
    )
    op.create_index(
        "ix_biological_samples_taxon",
        "biological_samples",
        ["taxon_id"],
        unique=False,
        schema="genomics",
    )
    op.create_index(
        op.f("ix_genomics_biological_samples_data_source_id"),
        "biological_samples",
        ["data_source_id"],
        unique=False,
        schema="genomics",
    )
    op.create_index(
        op.f("ix_genomics_biological_samples_import_batch_id"),
        "biological_samples",
        ["import_batch_id"],
        unique=False,
        schema="genomics",
    )
    op.create_table(
        "publication_links",
        sa.Column("publication_id", sa.UUID(), nullable=False),
        sa.Column("entity_table", sa.String(length=128), nullable=False),
        sa.Column("entity_id", sa.UUID(), nullable=False),
        sa.Column(
            "role",
            _enum(
                "describes",
                "cites",
                "input",
                "output",
                "source_of",
                "related",
                name="link_role",
                schema="core",
            ),
            server_default="describes",
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["publication_id"],
            ["literature.publications.id"],
            name=op.f("fk_publication_links_publication_id_publications"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_publication_links")),
        sa.UniqueConstraint(
            "publication_id",
            "entity_table",
            "entity_id",
            "role",
            name=op.f("uq_publication_links_publication_id_entity_table_entity_id_role"),
        ),
        schema="literature",
    )
    op.create_index(
        "ix_publication_links_entity",
        "publication_links",
        ["entity_table", "entity_id"],
        unique=False,
        schema="literature",
    )
    op.create_table(
        "organisms",
        sa.Column("taxon_id", sa.UUID(), nullable=False),
        sa.Column("preferred_common_name", sa.String(length=255), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column(
            "iucn_category",
            _enum(
                "EX",
                "EW",
                "CR",
                "EN",
                "VU",
                "NT",
                "LC",
                "DD",
                "NE",
                name="iucn_category",
                schema="core",
            ),
            nullable=True,
        ),
        sa.Column("iucn_assessment_year", sa.Integer(), nullable=True),
        sa.Column(
            "is_focal_species", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "is_sensitive",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
            comment="If true, locations of this organism default to generalized/restricted",
        ),
        sa.Column(
            "extra",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "source_record_id",
            sa.String(length=255),
            nullable=True,
            comment="Identifier of this record in the source system",
        ),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column(
            "retrieved_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="When the record was obtained",
        ),
        sa.Column("license", sa.String(length=128), nullable=True),
        sa.Column("provenance_notes", sa.Text(), nullable=True),
        sa.Column("data_source_id", sa.UUID(), nullable=False),
        sa.Column("import_batch_id", sa.UUID(), nullable=True),
        sa.Column("raw_record_id", sa.UUID(), nullable=True),
        sa.Column(
            "accession",
            sa.String(length=32),
            server_default=sa.text("core.next_accession('ORG'::text)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["data_source_id"],
            ["core.data_sources.id"],
            name=op.f("fk_organisms_data_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["import_batch_id"],
            ["core.import_batches.id"],
            name=op.f("fk_organisms_import_batch_id_import_batches"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["raw_record_id"],
            ["staging.raw_records.id"],
            name=op.f("fk_organisms_raw_record_id_raw_records"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["taxon_id"],
            ["taxonomy.taxa.id"],
            name=op.f("fk_organisms_taxon_id_taxa"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organisms")),
        sa.UniqueConstraint("accession", name=op.f("uq_organisms_accession")),
        sa.UniqueConstraint("taxon_id", name=op.f("uq_organisms_taxon_id")),
        schema="taxonomy",
    )
    op.create_index(
        op.f("ix_taxonomy_organisms_data_source_id"),
        "organisms",
        ["data_source_id"],
        unique=False,
        schema="taxonomy",
    )
    op.create_index(
        op.f("ix_taxonomy_organisms_import_batch_id"),
        "organisms",
        ["import_batch_id"],
        unique=False,
        schema="taxonomy",
    )
    op.create_table(
        "taxon_names",
        sa.Column("taxon_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column(
            "name_type",
            _enum(
                "common_name",
                "synonym",
                "basionym",
                "misspelling",
                "historical",
                name="taxon_name_type",
                schema="core",
            ),
            nullable=False,
        ),
        sa.Column(
            "language",
            sa.String(length=16),
            server_default="und",
            nullable=False,
            comment="BCP-47 tag; 'und' if n/a",
        ),
        sa.Column("is_preferred", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("data_source_id", sa.UUID(), nullable=False),
        sa.Column("source_record_id", sa.String(length=255), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["data_source_id"],
            ["core.data_sources.id"],
            name=op.f("fk_taxon_names_data_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["taxon_id"],
            ["taxonomy.taxa.id"],
            name=op.f("fk_taxon_names_taxon_id_taxa"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_taxon_names")),
        sa.UniqueConstraint(
            "taxon_id",
            "name",
            "name_type",
            "language",
            name=op.f("uq_taxon_names_taxon_id_name_name_type_language"),
        ),
        schema="taxonomy",
    )
    op.create_index(
        "ix_taxon_names_name_lower",
        "taxon_names",
        [sa.literal_column("lower(name)")],
        unique=False,
        schema="taxonomy",
    )
    op.create_index(
        op.f("ix_taxonomy_taxon_names_taxon_id"),
        "taxon_names",
        ["taxon_id"],
        unique=False,
        schema="taxonomy",
    )
    op.create_table(
        "occurrences",
        sa.Column("taxon_id", sa.UUID(), nullable=False),
        sa.Column("location_id", sa.UUID(), nullable=True),
        sa.Column("project_id", sa.UUID(), nullable=True),
        sa.Column("sample_id", sa.UUID(), nullable=True),
        sa.Column(
            "occurrence_id",
            sa.String(length=255),
            nullable=True,
            comment="dwc:occurrenceID from the source, if any",
        ),
        sa.Column(
            "basis_of_record",
            _enum(
                "HumanObservation",
                "MachineObservation",
                "PreservedSpecimen",
                "FossilSpecimen",
                "LivingSpecimen",
                "MaterialSample",
                "MaterialCitation",
                "Occurrence",
                name="basis_of_record",
                schema="core",
            ),
            nullable=False,
        ),
        sa.Column(
            "scientific_name_verbatim",
            sa.String(length=255),
            nullable=True,
            comment="dwc:scientificName exactly as given by the source",
        ),
        sa.Column("event_date_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("event_date_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("event_date_verbatim", sa.String(length=128), nullable=True),
        sa.Column("recorded_by", sa.Text(), nullable=True),
        sa.Column("identified_by", sa.Text(), nullable=True),
        sa.Column("date_identified", sa.DateTime(timezone=True), nullable=True),
        sa.Column("institution_code", sa.String(length=64), nullable=True),
        sa.Column("collection_code", sa.String(length=64), nullable=True),
        sa.Column("catalog_number", sa.String(length=128), nullable=True),
        sa.Column("individual_count", sa.Integer(), nullable=True),
        sa.Column("sex", sa.String(length=32), nullable=True),
        sa.Column("life_stage", sa.String(length=64), nullable=True),
        sa.Column(
            "occurrence_status",
            _enum("present", "absent", name="occurrence_status", schema="core"),
            server_default="present",
            nullable=False,
        ),
        sa.Column("occurrence_remarks", sa.Text(), nullable=True),
        sa.Column("associated_references", sa.Text(), nullable=True),
        sa.Column("associated_media", sa.Text(), nullable=True),
        sa.Column(
            "evidence_type",
            _enum("observed", "inferred", "predicted", name="evidence_type", schema="core"),
            server_default="observed",
            nullable=False,
        ),
        sa.Column(
            "verification_status",
            _enum(
                "unverified",
                "needs_review",
                "verified",
                "rejected",
                name="verification_status",
                schema="core",
            ),
            server_default="unverified",
            nullable=False,
        ),
        sa.Column("verified_by", sa.String(length=255), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "quality_flags",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
            comment="Results of validation checks (duplicates, coordinate issues, ...)",
        ),
        sa.Column(
            "extra",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "source_record_id",
            sa.String(length=255),
            nullable=True,
            comment="Identifier of this record in the source system",
        ),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column(
            "retrieved_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="When the record was obtained",
        ),
        sa.Column("license", sa.String(length=128), nullable=True),
        sa.Column("provenance_notes", sa.Text(), nullable=True),
        sa.Column("data_source_id", sa.UUID(), nullable=False),
        sa.Column("import_batch_id", sa.UUID(), nullable=True),
        sa.Column("raw_record_id", sa.UUID(), nullable=True),
        sa.Column(
            "accession",
            sa.String(length=32),
            server_default=sa.text("core.next_accession('OCC'::text)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "event_date_start IS NULL OR event_date_start <= now() + interval '1 day'",
            name=op.f("ck_occurrences_event_not_in_future"),
        ),
        sa.CheckConstraint(
            "event_date_end IS NULL OR event_date_start IS NULL OR event_date_end >= event_date_start",
            name=op.f("ck_occurrences_event_dates_ordered"),
        ),
        sa.CheckConstraint(
            "individual_count IS NULL OR individual_count >= 0",
            name=op.f("ck_occurrences_individual_count_nonneg"),
        ),
        sa.ForeignKeyConstraint(
            ["data_source_id"],
            ["core.data_sources.id"],
            name=op.f("fk_occurrences_data_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["import_batch_id"],
            ["core.import_batches.id"],
            name=op.f("fk_occurrences_import_batch_id_import_batches"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["location_id"],
            ["geo.locations.id"],
            name=op.f("fk_occurrences_location_id_locations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.research_projects.id"],
            name=op.f("fk_occurrences_project_id_research_projects"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["raw_record_id"],
            ["staging.raw_records.id"],
            name=op.f("fk_occurrences_raw_record_id_raw_records"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["sample_id"],
            ["genomics.biological_samples.id"],
            name=op.f("fk_occurrences_sample_id_biological_samples"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["taxon_id"],
            ["taxonomy.taxa.id"],
            name=op.f("fk_occurrences_taxon_id_taxa"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_occurrences")),
        sa.UniqueConstraint("accession", name=op.f("uq_occurrences_accession")),
        sa.UniqueConstraint("occurrence_id", name=op.f("uq_occurrences_occurrence_id")),
        schema="biodiversity",
    )
    op.create_index(
        op.f("ix_biodiversity_occurrences_data_source_id"),
        "occurrences",
        ["data_source_id"],
        unique=False,
        schema="biodiversity",
    )
    op.create_index(
        op.f("ix_biodiversity_occurrences_import_batch_id"),
        "occurrences",
        ["import_batch_id"],
        unique=False,
        schema="biodiversity",
    )
    op.create_index(
        "ix_occurrences_catalog",
        "occurrences",
        ["institution_code", "collection_code", "catalog_number"],
        unique=False,
        schema="biodiversity",
    )
    op.create_index(
        "ix_occurrences_location",
        "occurrences",
        ["location_id"],
        unique=False,
        schema="biodiversity",
    )
    op.create_index(
        "ix_occurrences_project", "occurrences", ["project_id"], unique=False, schema="biodiversity"
    )
    op.create_index(
        "ix_occurrences_taxon_date",
        "occurrences",
        ["taxon_id", "event_date_start"],
        unique=False,
        schema="biodiversity",
    )
    op.create_index(
        "ix_occurrences_verification",
        "occurrences",
        ["verification_status", "evidence_type"],
        unique=False,
        schema="biodiversity",
    )
    op.create_table(
        "genetic_resources",
        sa.Column("taxon_id", sa.UUID(), nullable=False),
        sa.Column("sample_id", sa.UUID(), nullable=True),
        sa.Column("project_id", sa.UUID(), nullable=True),
        sa.Column(
            "resource_type",
            _enum(
                "genome_assembly",
                "gene",
                "marker",
                "mitogenome",
                "variant_set",
                "primer_set",
                "transcriptome",
                "other",
                name="genetic_resource_type",
                schema="core",
            ),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "is_externally_published",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
            comment="True if obtained from a public database; false for internal SBC results",
        ),
        sa.Column(
            "extra",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "source_record_id",
            sa.String(length=255),
            nullable=True,
            comment="Identifier of this record in the source system",
        ),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column(
            "retrieved_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="When the record was obtained",
        ),
        sa.Column("license", sa.String(length=128), nullable=True),
        sa.Column("provenance_notes", sa.Text(), nullable=True),
        sa.Column("data_source_id", sa.UUID(), nullable=False),
        sa.Column("import_batch_id", sa.UUID(), nullable=True),
        sa.Column("raw_record_id", sa.UUID(), nullable=True),
        sa.Column(
            "accession",
            sa.String(length=32),
            server_default=sa.text("core.next_accession('GRES'::text)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["data_source_id"],
            ["core.data_sources.id"],
            name=op.f("fk_genetic_resources_data_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["import_batch_id"],
            ["core.import_batches.id"],
            name=op.f("fk_genetic_resources_import_batch_id_import_batches"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.research_projects.id"],
            name=op.f("fk_genetic_resources_project_id_research_projects"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["raw_record_id"],
            ["staging.raw_records.id"],
            name=op.f("fk_genetic_resources_raw_record_id_raw_records"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["sample_id"],
            ["genomics.biological_samples.id"],
            name=op.f("fk_genetic_resources_sample_id_biological_samples"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["taxon_id"],
            ["taxonomy.taxa.id"],
            name=op.f("fk_genetic_resources_taxon_id_taxa"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_genetic_resources")),
        sa.UniqueConstraint("accession", name=op.f("uq_genetic_resources_accession")),
        schema="genomics",
    )
    op.create_index(
        "ix_genetic_resources_taxon_type",
        "genetic_resources",
        ["taxon_id", "resource_type"],
        unique=False,
        schema="genomics",
    )
    op.create_index(
        op.f("ix_genomics_genetic_resources_data_source_id"),
        "genetic_resources",
        ["data_source_id"],
        unique=False,
        schema="genomics",
    )
    op.create_index(
        op.f("ix_genomics_genetic_resources_import_batch_id"),
        "genetic_resources",
        ["import_batch_id"],
        unique=False,
        schema="genomics",
    )
    op.create_table(
        "sequence_records",
        sa.Column("taxon_id", sa.UUID(), nullable=False),
        sa.Column("sample_id", sa.UUID(), nullable=True),
        sa.Column("genetic_resource_id", sa.UUID(), nullable=True),
        sa.Column(
            "sequence_version",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
            comment="Version of the sequence content itself (like GenBank .1, .2)",
        ),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column(
            "molecule_type",
            _enum(
                "genomic_dna",
                "mitochondrial_dna",
                "ribosomal_dna",
                "rna",
                "mrna",
                "cds",
                "protein",
                "transcript",
                "other",
                name="molecule_type",
                schema="core",
            ),
            nullable=False,
        ),
        sa.Column("length_bp", sa.BigInteger(), nullable=False),
        sa.Column(
            "sha256",
            sa.String(length=64),
            nullable=False,
            comment="SHA-256 of the uppercase sequence string",
        ),
        sa.Column("md5", sa.String(length=32), nullable=True),
        sa.Column("gc_content", sa.Double(), nullable=True),
        sa.Column(
            "storage_backend",
            _enum(
                "inline",
                "file",
                "object_store",
                "external",
                name="sequence_storage_backend",
                schema="core",
            ),
            nullable=False,
        ),
        sa.Column("storage_uri", sa.Text(), nullable=True),
        sa.Column("inline_sequence", sa.Text(), nullable=True),
        sa.Column("gene_symbol", sa.String(length=64), nullable=True),
        sa.Column("product", sa.String(length=255), nullable=True),
        sa.Column("is_circular", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "extra",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "source_record_id",
            sa.String(length=255),
            nullable=True,
            comment="Identifier of this record in the source system",
        ),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column(
            "retrieved_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="When the record was obtained",
        ),
        sa.Column("license", sa.String(length=128), nullable=True),
        sa.Column("provenance_notes", sa.Text(), nullable=True),
        sa.Column("data_source_id", sa.UUID(), nullable=False),
        sa.Column("import_batch_id", sa.UUID(), nullable=True),
        sa.Column("raw_record_id", sa.UUID(), nullable=True),
        sa.Column(
            "accession",
            sa.String(length=32),
            server_default=sa.text("core.next_accession('SEQ'::text)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(storage_backend = 'inline' AND inline_sequence IS NOT NULL) OR (storage_backend <> 'inline' AND inline_sequence IS NULL)",
            name=op.f("ck_sequence_records_inline_consistency"),
        ),
        sa.CheckConstraint(
            "sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_sequence_records_sha256_format")
        ),
        sa.CheckConstraint(
            "storage_backend IN ('inline', 'external') OR storage_uri IS NOT NULL",
            name=op.f("ck_sequence_records_external_storage_has_uri"),
        ),
        sa.CheckConstraint(
            "inline_sequence IS NULL OR length(inline_sequence) <= 100000",
            name=op.f("ck_sequence_records_inline_max_length"),
        ),
        sa.CheckConstraint("length_bp >= 0", name=op.f("ck_sequence_records_length_nonneg")),
        sa.CheckConstraint(
            "sequence_version >= 1", name=op.f("ck_sequence_records_version_positive")
        ),
        sa.ForeignKeyConstraint(
            ["data_source_id"],
            ["core.data_sources.id"],
            name=op.f("fk_sequence_records_data_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["genetic_resource_id"],
            ["genomics.genetic_resources.id"],
            name=op.f("fk_sequence_records_genetic_resource_id_genetic_resources"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["import_batch_id"],
            ["core.import_batches.id"],
            name=op.f("fk_sequence_records_import_batch_id_import_batches"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["raw_record_id"],
            ["staging.raw_records.id"],
            name=op.f("fk_sequence_records_raw_record_id_raw_records"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["sample_id"],
            ["genomics.biological_samples.id"],
            name=op.f("fk_sequence_records_sample_id_biological_samples"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["taxon_id"],
            ["taxonomy.taxa.id"],
            name=op.f("fk_sequence_records_taxon_id_taxa"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sequence_records")),
        sa.UniqueConstraint(
            "accession",
            "sequence_version",
            name=op.f("uq_sequence_records_accession_sequence_version"),
        ),
        sa.UniqueConstraint("accession", name=op.f("uq_sequence_records_accession")),
        schema="sequences",
    )
    op.create_index(
        "ix_sequence_records_sha256",
        "sequence_records",
        ["sha256"],
        unique=False,
        schema="sequences",
    )
    op.create_index(
        "ix_sequence_records_taxon_molecule",
        "sequence_records",
        ["taxon_id", "molecule_type"],
        unique=False,
        schema="sequences",
    )
    op.create_index(
        op.f("ix_sequences_sequence_records_data_source_id"),
        "sequence_records",
        ["data_source_id"],
        unique=False,
        schema="sequences",
    )
    op.create_index(
        op.f("ix_sequences_sequence_records_gene_symbol"),
        "sequence_records",
        ["gene_symbol"],
        unique=False,
        schema="sequences",
    )
    op.create_index(
        op.f("ix_sequences_sequence_records_import_batch_id"),
        "sequence_records",
        ["import_batch_id"],
        unique=False,
        schema="sequences",
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_sequences_sequence_records_import_batch_id"),
        table_name="sequence_records",
        schema="sequences",
    )
    op.drop_index(
        op.f("ix_sequences_sequence_records_gene_symbol"),
        table_name="sequence_records",
        schema="sequences",
    )
    op.drop_index(
        op.f("ix_sequences_sequence_records_data_source_id"),
        table_name="sequence_records",
        schema="sequences",
    )
    op.drop_index(
        "ix_sequence_records_taxon_molecule", table_name="sequence_records", schema="sequences"
    )
    op.drop_index("ix_sequence_records_sha256", table_name="sequence_records", schema="sequences")
    op.drop_table("sequence_records", schema="sequences")
    op.drop_index(
        op.f("ix_genomics_genetic_resources_import_batch_id"),
        table_name="genetic_resources",
        schema="genomics",
    )
    op.drop_index(
        op.f("ix_genomics_genetic_resources_data_source_id"),
        table_name="genetic_resources",
        schema="genomics",
    )
    op.drop_index(
        "ix_genetic_resources_taxon_type", table_name="genetic_resources", schema="genomics"
    )
    op.drop_table("genetic_resources", schema="genomics")
    op.drop_index("ix_occurrences_verification", table_name="occurrences", schema="biodiversity")
    op.drop_index("ix_occurrences_taxon_date", table_name="occurrences", schema="biodiversity")
    op.drop_index("ix_occurrences_project", table_name="occurrences", schema="biodiversity")
    op.drop_index("ix_occurrences_location", table_name="occurrences", schema="biodiversity")
    op.drop_index("ix_occurrences_catalog", table_name="occurrences", schema="biodiversity")
    op.drop_index(
        op.f("ix_biodiversity_occurrences_import_batch_id"),
        table_name="occurrences",
        schema="biodiversity",
    )
    op.drop_index(
        op.f("ix_biodiversity_occurrences_data_source_id"),
        table_name="occurrences",
        schema="biodiversity",
    )
    op.drop_table("occurrences", schema="biodiversity")
    op.drop_index(
        op.f("ix_taxonomy_taxon_names_taxon_id"), table_name="taxon_names", schema="taxonomy"
    )
    op.drop_index("ix_taxon_names_name_lower", table_name="taxon_names", schema="taxonomy")
    op.drop_table("taxon_names", schema="taxonomy")
    op.drop_index(
        op.f("ix_taxonomy_organisms_import_batch_id"), table_name="organisms", schema="taxonomy"
    )
    op.drop_index(
        op.f("ix_taxonomy_organisms_data_source_id"), table_name="organisms", schema="taxonomy"
    )
    op.drop_table("organisms", schema="taxonomy")
    op.drop_index(
        "ix_publication_links_entity", table_name="publication_links", schema="literature"
    )
    op.drop_table("publication_links", schema="literature")
    op.drop_index(
        op.f("ix_genomics_biological_samples_import_batch_id"),
        table_name="biological_samples",
        schema="genomics",
    )
    op.drop_index(
        op.f("ix_genomics_biological_samples_data_source_id"),
        table_name="biological_samples",
        schema="genomics",
    )
    op.drop_index("ix_biological_samples_taxon", table_name="biological_samples", schema="genomics")
    op.drop_index(
        "ix_biological_samples_project", table_name="biological_samples", schema="genomics"
    )
    op.drop_table("biological_samples", schema="genomics")
    op.drop_index(
        "ix_analysis_entity_links_entity", table_name="analysis_entity_links", schema="analysis"
    )
    op.drop_table("analysis_entity_links", schema="analysis")
    op.drop_index(op.f("ix_taxonomy_taxa_import_batch_id"), table_name="taxa", schema="taxonomy")
    op.drop_index(op.f("ix_taxonomy_taxa_data_source_id"), table_name="taxa", schema="taxonomy")
    op.drop_index("ix_taxa_rank_status", table_name="taxa", schema="taxonomy")
    op.drop_index("ix_taxa_parent", table_name="taxa", schema="taxonomy")
    op.drop_index("ix_taxa_canonical_name_lower", table_name="taxa", schema="taxonomy")
    op.drop_table("taxa", schema="taxonomy")
    op.drop_index("ix_publications_year", table_name="publications", schema="literature")
    op.drop_index("ix_publications_title_lower", table_name="publications", schema="literature")
    op.drop_index(
        "ix_publications_pmid",
        table_name="publications",
        schema="literature",
        postgresql_where=sa.text("pmid IS NOT NULL"),
    )
    op.drop_index(
        "ix_publications_doi",
        table_name="publications",
        schema="literature",
        postgresql_where=sa.text("doi IS NOT NULL"),
    )
    op.drop_index(
        op.f("ix_literature_publications_import_batch_id"),
        table_name="publications",
        schema="literature",
    )
    op.drop_index(
        op.f("ix_literature_publications_data_source_id"),
        table_name="publications",
        schema="literature",
    )
    op.drop_table("publications", schema="literature")
    op.drop_index(
        "ix_locations_geom", table_name="locations", schema="geo", postgresql_using="gist"
    )
    op.drop_index("ix_locations_country_region", table_name="locations", schema="geo")
    op.drop_index(op.f("ix_geo_locations_import_batch_id"), table_name="locations", schema="geo")
    op.drop_index(op.f("ix_geo_locations_data_source_id"), table_name="locations", schema="geo")
    op.drop_table("locations", schema="geo")
    op.drop_index("ix_analytical_results_type", table_name="analytical_results", schema="analysis")
    op.drop_index(
        "ix_analytical_results_project_status", table_name="analytical_results", schema="analysis"
    )
    op.drop_index(
        op.f("ix_analysis_analytical_results_import_batch_id"),
        table_name="analytical_results",
        schema="analysis",
    )
    op.drop_index(
        op.f("ix_analysis_analytical_results_data_source_id"),
        table_name="analytical_results",
        schema="analysis",
    )
    op.drop_table("analytical_results", schema="analysis")
    op.drop_index(
        op.f("ix_staging_raw_records_import_batch_id"), table_name="raw_records", schema="staging"
    )
    op.drop_index("ix_raw_records_source_lookup", table_name="raw_records", schema="staging")
    op.drop_index("ix_raw_records_normalized", table_name="raw_records", schema="staging")
    op.drop_table("raw_records", schema="staging")
    op.drop_index("ix_import_batches_source_started", table_name="import_batches", schema="core")
    op.drop_table("import_batches", schema="core")
    op.drop_index(
        "ix_external_identifiers_lookup", table_name="external_identifiers", schema="core"
    )
    op.drop_index(
        "ix_external_identifiers_entity", table_name="external_identifiers", schema="core"
    )
    op.drop_table("external_identifiers", schema="core")
    op.drop_index(
        op.f("ix_core_external_datasets_data_source_id"),
        table_name="external_datasets",
        schema="core",
    )
    op.drop_table("external_datasets", schema="core")
    op.drop_table("research_projects", schema="projects")
    op.drop_table("data_sources", schema="core")
    op.drop_table("record_versions", schema="audit")
    op.drop_index("ix_audit_log_occurred_at", table_name="audit_log", schema="audit")
    op.drop_index("ix_audit_log_entity", table_name="audit_log", schema="audit")
    op.drop_index(op.f("ix_audit_audit_log_request_id"), table_name="audit_log", schema="audit")
    op.drop_table("audit_log", schema="audit")
    _drop_foundation()
