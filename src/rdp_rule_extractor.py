from __future__ import annotations

import re
from typing import Any
from src.schemas.rdp_rules import RdpDevelopmentRule, RdpRuleExtractionResult, RdpRuleTopic

HEIGHT_ROW=re.compile(r"(\d[\d,]*\s+to\s+[\d,]+|\d[\d,]*\s+and up)\s*\|\s*\d+\s*/\s*\d+'\s*\|\s*(\d+)\s*/\s*(\d+)'",re.I)
MAX_ONLY_HEIGHT_ROW=re.compile(r"(\d[\d,]*\s+to\s+[\d,]+|\d[\d,]*\s+and up)\s*\|\s*(\d+)\s*/\s*(\d+)['’]",re.I)

def extract_rdp_rules(*, topic: str, evidence: list[dict[str,Any]], internal_zone: str | None) -> RdpRuleExtractionResult:
    rule_topic=RdpRuleTopic(topic); rules=[]; diagnostics=[]
    if not internal_zone and rule_topic not in {RdpRuleTopic.SITE_PLAN_REVIEW,RdpRuleTopic.PLANNING_BOARD_REVIEW,RdpRuleTopic.VARIANCE_OR_DEVIATION,RdpRuleTopic.OTHER_PROCEDURES}:
        return RdpRuleExtractionResult(topic=rule_topic,diagnostics=["internal_zone_unresolved"])
    for item in evidence:
        text=" ".join(str(item.get("text") or "").split()); index=str(item.get("chunk_id") or ""); page=_page(item)
        if not text or not index or page is None: diagnostics.append("missing_text_source_index_or_page"); continue
        base=dict(topic=rule_topic,zone_scope=internal_zone,subdistrict_scope=internal_zone,document_id=str(item.get("document_id")),page_number=page,section_or_heading=str(item.get("section") or item.get("section_title") or "") or None,source_indexes=[index])
        if rule_topic in {RdpRuleTopic.MAXIMUM_BUILDING_HEIGHT,RdpRuleTopic.MAXIMUM_STORIES}:
            heading=str(item.get("section") or item.get("section_title") or "").casefold()
            if heading and not any(value in heading for value in ("height","density","bulk","zone ")): continue
            for match_row in HEIGHT_ROW.finditer(text):
                condition,stories,feet=match_row.groups()
                value,number,units=(f"{feet} feet",float(feet),"feet") if rule_topic is RdpRuleTopic.MAXIMUM_BUILDING_HEIGHT else (f"{stories} stories",float(stories),"stories")
                context=text[max(0,match_row.start()-500):match_row.start()].casefold(); conditions=[f"Lot area {condition}"]
                if "transit proximity bonus" in context: conditions.append("Transit proximity bonus; lot partly or wholly within 1,000 feet of an HBLR station")
                rules.append(RdpDevelopmentRule(**base,value=value,normalized_value=number,units=units,minimum_or_maximum="maximum",conditions=conditions,extraction_method="deterministic_table_text"))
            if "minimum building |" not in text.casefold():
                for match_row in MAX_ONLY_HEIGHT_ROW.finditer(text):
                    condition,stories,feet=match_row.groups(); value,number,units=(f"{feet} feet",float(feet),"feet") if rule_topic is RdpRuleTopic.MAXIMUM_BUILDING_HEIGHT else (f"{stories} stories",float(stories),"stories")
                    rules.append(RdpDevelopmentRule(**base,value=value,normalized_value=number,units=units,minimum_or_maximum="maximum",conditions=[f"Lot area {condition}"],extraction_method="deterministic_table_text"))
            if not rules:
                label="height" if rule_topic is RdpRuleTopic.MAXIMUM_BUILDING_HEIGHT else "stories"
                match=re.search(rf"maximum[^.;|]{{0,50}}?(\d+(?:\.\d+)?)\s*(feet|ft\.?|stories|story)",text,re.I)
                if match and (("stor" in match.group(2).lower()) == (rule_topic is RdpRuleTopic.MAXIMUM_STORIES)):
                    units="stories" if "stor" in match.group(2).lower() else "feet"; rules.append(RdpDevelopmentRule(**base,value=f"{match.group(1)} {units}",normalized_value=float(match.group(1)),units=units,minimum_or_maximum="maximum"))
        elif rule_topic is RdpRuleTopic.MINIMUM_FRONT_YARD:
            for condition,value in re.findall(r"(5 Stories or less|6 Stories or more(?: along)?)\s*\|\s*(Prevailing or minimum of \d+ feet|\d+ feet)",text,re.I):
                rules.append(RdpDevelopmentRule(**base,value=value.strip(),units="feet" if "feet" in value else None,minimum_or_maximum="minimum",conditions=[condition],extraction_method="deterministic_table_text"))
            if not rules:
                rules.extend(_explicit_numeric_rule(rule_topic, text, base, r"(?:minimum\s+)?front(?:-yard|\s+yard)(?:\s+setback)?", "feet", "minimum"))
        elif rule_topic is RdpRuleTopic.MINIMUM_SIDE_YARD and re.search(r"minimum side yard setback:\s*no requirement",text,re.I):
            rules.append(RdpDevelopmentRule(**base,value="No requirement",minimum_or_maximum="minimum"))
        elif rule_topic is RdpRuleTopic.MINIMUM_SIDE_YARD:
            rules.extend(_explicit_numeric_rule(rule_topic, text, base, r"(?:minimum\s+)?side(?:-yard|\s+yard)(?:\s+setback)?", "feet", "minimum"))
        elif rule_topic is RdpRuleTopic.MINIMUM_REAR_YARD:
            match=re.search(r"ground floor level shall not extend greater than\s*(\d+)\s*feet",text,re.I)
            if match: rules.append(RdpDevelopmentRule(**base,value=f"Ground floor may extend no more than {match.group(1)} feet from the fronting right-of-way",normalized_value=float(match.group(1)),units="feet",minimum_or_maximum="conditional",conditions=["Rear-yard/building-stepback provision; lot configuration exceptions apply"]))
            if not rules:
                rules.extend(_explicit_numeric_rule(rule_topic, text, base, r"(?:minimum\s+)?rear(?:-yard|\s+yard)(?:\s+setback)?", "feet", "minimum"))
        elif rule_topic is RdpRuleTopic.MAXIMUM_BUILDING_COVERAGE:
            rules.extend(_explicit_numeric_rule(rule_topic, text, base, r"(?:maximum\s+)?building\s+coverage", "percent", "maximum", value_suffix=r"%"))
        elif rule_topic in {RdpRuleTopic.FLOOR_AREA_RATIO,RdpRuleTopic.RESIDENTIAL_DENSITY} and re.search(r"density is not regulated by floor area ratio or units per acre",text,re.I):
            label="Floor area ratio is not the regulating density standard" if rule_topic is RdpRuleTopic.FLOOR_AREA_RATIO else "Residential density is not regulated by units per acre"
            rules.append(RdpDevelopmentRule(**base,value=label,minimum_or_maximum="not_regulated"))
        elif rule_topic is RdpRuleTopic.FLOOR_AREA_RATIO:
            rules.extend(_explicit_numeric_rule(rule_topic, text, base, r"(?:floor\s+area\s+ratio|FAR)", "ratio", "maximum"))
        elif rule_topic is RdpRuleTopic.RESIDENTIAL_DENSITY:
            rules.extend(_explicit_numeric_rule(rule_topic, text, base, r"(?:residential\s+)?density", "dwelling units per acre", "maximum", value_suffix=r"(?:dwelling\s+units?|units?)\s+per\s+acre"))
        elif rule_topic is RdpRuleTopic.MAXIMUM_LOT_COVERAGE and re.search(r"through lots?.{0,80}?cover 100% of the lot",text,re.I):
            rules.append(RdpDevelopmentRule(**base,value="100%",normalized_value=100,units="percent",minimum_or_maximum="maximum",conditions=["Ground floor on through lots; no yards provided"] ))
        elif rule_topic is RdpRuleTopic.MAXIMUM_LOT_COVERAGE:
            rules.extend(_explicit_numeric_rule(rule_topic, text, base, r"(?:maximum\s+)?lot\s+coverage", "percent", "maximum", value_suffix=r"%"))
        elif rule_topic is RdpRuleTopic.MINIMUM_LOT_AREA:
            match=re.search(r"minimum lot area:\s*([\d,]+)\s*square feet",text,re.I)
            if match: rules.append(RdpDevelopmentRule(**base,value=f"{match.group(1)} square feet",normalized_value=float(match.group(1).replace(',','')),units="square feet",minimum_or_maximum="minimum"))
        elif rule_topic is RdpRuleTopic.MINIMUM_LOT_WIDTH:
            match=re.search(r"minimum lot width:\s*(\d+)\s*feet",text,re.I)
            if match: rules.append(RdpDevelopmentRule(**base,value=f"{match.group(1)} feet",normalized_value=float(match.group(1)),units="feet",minimum_or_maximum="minimum"))
        elif rule_topic in {RdpRuleTopic.PRINCIPAL_PERMITTED_USES,RdpRuleTopic.CONDITIONAL_USES,RdpRuleTopic.PROHIBITED_USES,RdpRuleTopic.ACCESSORY_USES,RdpRuleTopic.ACCESSORY_STRUCTURES,RdpRuleTopic.PARKING,RdpRuleTopic.LOADING,RdpRuleTopic.SITE_PLAN_REVIEW,RdpRuleTopic.PLANNING_BOARD_REVIEW,RdpRuleTopic.VARIANCE_OR_DEVIATION,RdpRuleTopic.OTHER_PROCEDURES,RdpRuleTopic.HISTORIC_REQUIREMENTS,RdpRuleTopic.OVERLAY_REQUIREMENTS}:
            excerpt=_topic_excerpt(rule_topic,text)
            if excerpt: rules.append(RdpDevelopmentRule(**base,value=excerpt,extraction_method="deterministic_extractive"))
    unique={ (rule.topic.value,rule.value,tuple(rule.conditions),rule.page_number):rule for rule in rules }
    if not unique: diagnostics.append("no_unambiguous_rule_found")
    return RdpRuleExtractionResult(topic=rule_topic,rules=list(unique.values()),diagnostics=diagnostics)

def _page(item):
    value=item.get("page_start",item.get("page",item.get("page_number")))
    try: return int(value)
    except (TypeError,ValueError): return None

def _explicit_numeric_rule(topic, text, base, label_pattern, units, minmax, value_suffix=None):
    suffix=value_suffix or (r"(?:feet|ft\.?)" if units == "feet" else "")
    match=re.search(rf"{label_pattern}\s*(?::|\||-|–)?\s*(\d+(?:\.\d+)?)\s*{suffix}",text,re.I)
    if not match: return []
    number=float(match.group(1)); display_number=match.group(1)
    value=f"{display_number}%" if units == "percent" else f"{display_number} {units}"
    return [RdpDevelopmentRule(**base,value=value,normalized_value=number,units=units,minimum_or_maximum=minmax,extraction_method="deterministic_table_text")]

def _topic_excerpt(topic,text):
    anchors={RdpRuleTopic.PRINCIPAL_PERMITTED_USES:"Principal Permitted Uses",RdpRuleTopic.CONDITIONAL_USES:"Conditional Principal Uses",RdpRuleTopic.PROHIBITED_USES:"Prohibited Uses",RdpRuleTopic.ACCESSORY_USES:"Accessory Uses",RdpRuleTopic.ACCESSORY_STRUCTURES:"accessory structure",RdpRuleTopic.PARKING:"Minimum Parking",RdpRuleTopic.LOADING:"Loading",RdpRuleTopic.SITE_PLAN_REVIEW:"site plan",RdpRuleTopic.PLANNING_BOARD_REVIEW:"Planning Board",RdpRuleTopic.VARIANCE_OR_DEVIATION:"deviation",RdpRuleTopic.OTHER_PROCEDURES:"approval",RdpRuleTopic.HISTORIC_REQUIREMENTS:"historic",RdpRuleTopic.OVERLAY_REQUIREMENTS:"overlay"}
    anchor=anchors.get(topic); position=text.casefold().find(anchor.casefold()) if anchor else -1
    return text[position:position+450].strip() if position>=0 else None
