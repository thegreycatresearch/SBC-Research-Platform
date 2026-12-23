"""SQLAlchemy models. Import this package to register every table on ``Base.metadata``."""

from sbc.models.analysis import AnalysisEntityLink, AnalyticalResult
from sbc.models.audit import AuditLog, RecordVersion
from sbc.models.base import Base, Schema
from sbc.models.biodiversity import Occurrence
from sbc.models.core import DataSource, ExternalDataset, ExternalIdentifier, ImportBatch
from sbc.models.genomics import BiologicalSample, GeneticResource
from sbc.models.geo import Location
from sbc.models.literature import Publication, PublicationLink
from sbc.models.projects import ResearchProject
from sbc.models.sequences import SequenceRecord
from sbc.models.staging import RawRecord
from sbc.models.taxonomy import Organism, Taxon, TaxonName

__all__ = [
    "AnalysisEntityLink",
    "AnalyticalResult",
    "AuditLog",
    "Base",
    "BiologicalSample",
    "DataSource",
    "ExternalDataset",
    "ExternalIdentifier",
    "GeneticResource",
    "ImportBatch",
    "Location",
    "Occurrence",
    "Organism",
    "Publication",
    "PublicationLink",
    "RawRecord",
    "RecordVersion",
    "ResearchProject",
    "Schema",
    "SequenceRecord",
    "Taxon",
    "TaxonName",
]
