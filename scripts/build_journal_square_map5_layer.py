from scripts.plan_map_layer_builder import build


def main() -> None:
    build(5, "Required Sidewalk Width Map", 95, "LineString")


if __name__ == "__main__":
    main()
