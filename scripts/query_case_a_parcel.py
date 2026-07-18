import json

import requests


PARCEL_URL = (
    "https://data.jerseycitynj.gov/"
    "api/explore/v2.1/catalog/datasets/"
    "jersey-city-parcels/records"
)


def main() -> None:
    params = {
        "where": 'block = "3304" AND lot = "46"',
        "limit": 10,
    }

    response = requests.get(
        PARCEL_URL,
        params=params,
        timeout=30,
    )

    response.raise_for_status()

    data = response.json()

    print("Request URL:")
    print(response.url)

    print("\nTotal count:")
    print(data.get("total_count"))

    print("\nResults:")
    print(
        json.dumps(
            data.get("results", []),
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()

