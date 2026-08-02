from src.schemas.financial import FinancialRiskItem


def derive_financial_risk_items(environmental_constraints=None, approval_path=None, utility_review=None):
    risks = []
    text = f"{environmental_constraints} {approval_path} {utility_review}".casefold()
    mapping = (
        ("contaminat", "environmental_remediation", "Environmental remediation allowance may be needed.", "Environmental consultant and remediation estimate"),
        ("flood", "flood_engineering", "Flood engineering and permitting allowance may be needed.", "Engineer and agency confirmation"),
        ("wetland", "environmental_permitting", "Environmental permitting allowance may be needed.", "NJDEP confirmation"),
        ("historic", "historic_premium", "Historic restoration cost premium may be needed.", "Historic specialist estimate"),
        ("planning board", "board_approval", "Legal and professional fees may increase.", "Land-use professional proposal"),
        ("zoning board", "board_approval", "Legal and professional fees may increase.", "Land-use professional proposal"),
        ("capacity is not verified", "utility_uncertainty", "Utility connection or upgrade allowance may be needed.", "Utility-provider confirmation"),
    )
    for token, kind, description, confirmation in mapping:
        if token in text:
            risks.append(FinancialRiskItem(
                risk_type=kind, description=description, cost_status="Unpriced",
                source_trigger=token, scenario_impact="May increase cost or timing",
                required_confirmation=confirmation,
            ))
    return risks
