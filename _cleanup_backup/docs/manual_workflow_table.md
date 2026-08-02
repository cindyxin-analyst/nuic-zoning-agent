# NUIC Zoning Feasibility Agent
# Manual Workflow Table

| Step | Human Action | Input | Data Needed | Output | Main Risk / Judgment Point | Future Tool |
|---|---|---|---|---|---|---|
| 1 | Enter and resolve property address | Raw address | Address search result | Normalized address and location | Wrong nearby result or address mismatch | Address Resolver |
| 2 | Select parcel | Resolved location | Parcel layer | Parcel address, Block, Lot, lot description | Wrong parcel selection | Parcel Resolver |
| 3 | Cross-check parcel identity | Parcel record | Tax Assessor / Tax Map / parcel source | Verified Address ↔ Block ↔ Lot | Conflicting parcel records | Parcel Validator |
| 4 | Evaluate parcel geometry | Lot description + parcel shape | Dimensions, geometry, area | Rectangular / irregular / unknown geometry status | Width × depth may be unreliable | Parcel Geometry Resolver |
| 5 | Identify regulatory framework | Verified parcel | Zoning / redevelopment map layers | Base Zoning or Redevelopment Plan | Wrong regulatory framework | Zoning Framework Resolver |
| 6 | Identify internal plan zone | Redevelopment Plan + parcel location | District layer / Land Use Map | Internal regulatory district and Zone | Plan identification mistaken for final zoning result | Internal Zone Resolver |
| 7 | Locate governing document | Framework and Zone | Official ordinance or plan source | Governing document | Wrong document | Document Resolver |
| 8 | Verify current version | Governing document | Adoption and amendment history | Current applicable version | Outdated regulation | Version Checker |
| 9 | Identify applicable sections and maps | Document + Zone | TOC, headings, regulatory maps | Applicable text sections and map dependencies | Missing general provisions or map conditions | Document Resolver |
| 10 | Extract use regulations | Applicable section | Permitted, conditional, prohibited use text | Structured use rules | Ground-floor or location-specific exceptions | Regulation Retriever |
| 11 | Extract dimensional rules | Applicable section | Height, yards, coverage, stepbacks, floor depth | Structured dimensional rules | Multiple conditional branches | Regulation Retriever |
| 12 | Extract parking rules | Parcel + use + Zone | Width, area, frontage, curb-cut conditions | Parking required / not required / prohibited / unresolved | Different rules for minimum, maximum, and access | Parking Rule Resolver |
| 13 | Identify conditional dependencies | Structured rules | Threshold clauses and exceptions | Required input list | Rule cannot yet be applied | Conditional Rule Analyzer |
| 14 | Resolve spatial conditions | Parcel geometry | Transit maps, zone maps, bonus maps, sidewalk maps | Spatial eligibility findings | Manual map matching uncertainty | Spatial Rule Resolver |
| 15 | Resolve physical site context | Parcel + surroundings | Adjacent building lines, sidewalk width, curb, access | Site-context inputs | Photos insufficient for dimensions | Site Context Resolver |
| 16 | Select applicable rule branch | Rules + verified inputs | Area, width, depth, transit, context | Applicable regulatory branch | Wrong threshold or unresolved alternative branch | Rules Engine |
| 17 | Calculate parcel metrics | Verified geometry | Width, depth, polygon area | Parcel area and geometric values | False precision for irregular parcels | Geometry Calculator |
| 18 | Perform zoning calculations | Parcel + applicable rules | Percentages, thresholds, tables | Rear yard, coverage, height category, parking status | Approximate inputs treated as exact | Deterministic Calculator |
| 19 | Construct floor-specific envelope | Parcel + resolved dimensional rules | Setbacks, stepbacks, floor-depth limits, height | Full or partial envelope | Ground and upper floors may differ | Envelope Calculator |
| 20 | Identify constraints and opportunities | Envelope + rules | Rule impacts and conditions | Structured feasibility findings | Conditional opportunity presented as confirmed | Feasibility Reasoner |
| 21 | Detect missing information | Dependency graph | Missing inputs | Open-item list and stop conditions | Agent continues despite missing required inputs | Gap Detector |
| 22 | Build evidence chain | Findings + calculations + sources | Source references and calculation logic | Evidence-backed result package | Unsupported conclusion | Evidence Packager |
| 23 | Assign confidence | Evidence + ambiguity | Source quality and unresolved items | High / Medium / Low confidence | Confidence inconsistent with evidence | Confidence Evaluator |
| 24 | Conduct human review | Complete preliminary report | Evidence package and open items | Approved preliminary feasibility assessment | Automated result used without review | Human Review Gate |

## Validation Case Comparison

| Workflow Component | Case A — 285 Liberty | Case B — 127–129 Warner | Case C — 2859 Kennedy |
|---|---|---|---|
| Exact Address Input | Yes | Yes | Yes |
| Exact Parcel Identified | Yes | Yes | Yes |
| Base Zoning | Yes | No | No |
| Redevelopment Plan | No | Yes | Yes |
| Internal Zone Resolution | N/A | Yes | Yes |
| Parcel Geometry Issue | Limited | Irregular | Basic dimension-based area |
| Exact Area Confidence | High | Medium / approximate | High for screening calculation |
| Lot-Area Height Branch | Resolved | Conditional / approximate | Resolved |
| Transit Proximity Dependency | No | Yes | No major dependency in current case |
| Adjacent Site Context | Yes | Limited | Sidewalk / frontage context |
| Regulatory Map Dependency | Limited | Land Use + Transit Map | Multiple Plan Maps |
| Floor-Specific Envelope | Limited | Yes | Yes |
| Parking Logic | No minimum parking | Threshold + access conditions | Parking prohibited by width |
| Exact Front Setback | Unresolved | Unresolved | Unresolved |
| Exact Final Footprint | Unresolved | Unresolved | Unresolved |
| Final GFA | Unresolved | Unresolved | Unresolved |
| Result Type | Partial Envelope | Partial Conditional Envelope | Partial Parcel-Specific Envelope |
| Main Lesson | Site context matters even in base zoning | Parcel geometry + spatial condition can change rule branch | Parcel analysis may depend on text rules + map layers + physical context |

## Tool Requirements Discovered Through Validation

| Capability | Case A | Case B | Case C |
|---|---|---|---|
| Address Resolver | Yes | Yes | Yes |
| Parcel Resolver | Yes | Yes | Yes |
| Parcel Validator | Yes | Yes | Yes |
| Parcel Geometry Resolver | Limited | Critical | Useful |
| Base Zoning Resolver | Yes | No | No |
| Redevelopment Plan Resolver | No | Yes | Yes |
| Internal Zone Resolver | No | Yes | Yes |
| Document Resolver | Yes | Yes | Yes |
| Version Checker | Yes | Yes | Yes |
| Regulation Retriever | Yes | Yes | Yes |
| Conditional Rule Analyzer | Yes | Yes | Yes |
| Spatial Rule Resolver | Limited | Critical | Critical |
| Site Context Resolver | Critical | Useful | Critical |
| Rules Engine | Yes | Yes | Yes |
| Deterministic Calculator | Yes | Yes | Yes |
| Floor-Specific Envelope Calculator | Limited | Yes | Yes |
| Gap Detector | Yes | Yes | Yes |
| Evidence Packager | Yes | Yes | Yes |
| Confidence Evaluator | Yes | Yes | Yes |

