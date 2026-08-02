from src.agent.orchestrator import resolve_property_zoning
from src.api import app


def main() -> None:
    address = input(
        "Enter a Jersey City address: "
    ).strip()

    if not address:
        print("Address cannot be empty.")
        return

    try:
        property_record, zoning_record = (
            resolve_property_zoning(address)
        )

        print("\nResolved Property:")
        print(
            property_record.model_dump_json(
                indent=2
            )
        )

        print("\nResolved Zoning:")
        print(
            zoning_record.model_dump_json(
                indent=2
            )
        )

    except Exception as exc:
        print(f"\nError: {exc}")


if __name__ == "__main__":
    main()
