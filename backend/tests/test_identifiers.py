from __future__ import annotations

import pytest

from sbc.core.identifiers import (
    AccessionPrefix,
    format_accession,
    is_accession,
    parse_accession,
    sequence_name,
)


def test_format_and_parse_roundtrip() -> None:
    acc = format_accession(AccessionPrefix.TAXON, 42)
    assert acc == "SBC-TAX-00000042"
    assert parse_accession(acc) == ("TAX", 42)


def test_numbers_beyond_width_are_not_truncated() -> None:
    acc = format_accession("OCC", 123_456_789)
    assert acc == "SBC-OCC-123456789"
    assert parse_accession(acc) == ("OCC", 123_456_789)


@pytest.mark.parametrize("bad", ["SBC-TAX-1", "sbc-tax-00000001", "TAX-00000001", "", "NCBI:9685"])
def test_invalid_accessions_are_rejected(bad: str) -> None:
    assert not is_accession(bad)
    with pytest.raises(ValueError, match="not a valid SBC accession"):
        parse_accession(bad)


def test_zero_is_not_an_accession_number() -> None:
    with pytest.raises(ValueError, match="start at 1"):
        format_accession("TAX", 0)


def test_sequence_names_are_lowercase_per_prefix() -> None:
    assert sequence_name(AccessionPrefix.GENETIC_RESOURCE) == "accession_gres_seq"
    assert len({p.value for p in AccessionPrefix}) == len(AccessionPrefix)
