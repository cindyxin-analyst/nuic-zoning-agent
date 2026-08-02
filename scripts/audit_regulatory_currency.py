from __future__ import annotations

from src.document_resolver import load_registry
from src.regulatory_currency import current_rule_eligible


def main() -> None:
    print("Document | Classification | Retrieved | Version | Currency | Eligible | Diagnostic")
    for document_id, document in sorted(load_registry()["documents"].items()):
        currency = document.get("currency")
        try:
            eligible, diagnostic = current_rule_eligible(currency)
        except (TypeError, ValueError) as exc:
            eligible, diagnostic = False, f"invalid_currency:{exc}"
        classification = (document.get("classification") or {}).get("classification", "unknown")
        print(
            f"{document_id} | {classification} | "
            f"{(currency or {}).get('source_retrieved_at')} | "
            f"{(currency or {}).get('source_version')} | "
            f"{(currency or {}).get('currency_status', 'currency_unknown')} | "
            f"{eligible} | {diagnostic}"
        )


if __name__ == "__main__":
    main()
