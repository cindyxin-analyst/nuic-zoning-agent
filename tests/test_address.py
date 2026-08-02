import pytest

from src.agent.orchestrator import resolve_property


LIVE_NETWORK = pytest.mark.live_network
from src.tools.address_tool import (
    AddressResolutionError,
    resolve_address,
)

from src.agent.orchestrator import resolve_property


@LIVE_NETWORK
def test_address_variants_match_same_parcel():
    addresses = [
        "2859 Kennedy Blvd",
        "2859 Kennedy Boulevard",
        "2859 Kennedy Blvd, Jersey City, NJ",
    ]

    records = [
        resolve_property(address)
        for address in addresses
    ]

    parcel_ids = {
        (record.block, record.lot)
        for record in records
    }

    assert len(parcel_ids) == 1
    assert parcel_ids == {("10601", "48")}

def test_empty_address_rejected():
    with pytest.raises(ValueError):
        resolve_address("")

@LIVE_NETWORK
def test_invalid_address_rejected():
    with pytest.raises(AddressResolutionError):
        resolve_address(
            "THIS ADDRESS DEFINITELY DOES NOT EXIST XYZ123"
        )
