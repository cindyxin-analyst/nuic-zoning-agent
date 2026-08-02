import json
import sys
import time
import urllib.request

from tests.run_phase19_3b_browser_check import CDP, wait_for


def main():
    targets = json.load(urllib.request.urlopen("http://127.0.0.1:9223/json"))
    target = next(item for item in targets if item["type"] == "page")
    cdp = CDP(target["webSocketDebuggerUrl"])
    cdp.call("Runtime.enable")
    cdp.call("Page.enable")
    cdp.call("Page.navigate", {"url": "http://127.0.0.1:8525"})
    required = (
        "Scenario 1 — Conservative",
        "Scenario 2 — Maximum By-right",
        "Scenario 3 — Upside",
        "Current Preliminary Envelope",
    )

    def verify():
        wait_for(
            cdp,
            "document.body && document.body.innerText.includes('Development Options')",
            timeout=45,
        )
        body = cdp.evaluate("document.body.innerText")
        if any(item not in body for item in required):
            raise RuntimeError("One or more required development options are missing")
        if "Planning assumptions" in body or "Scenario Results" in body:
            raise RuntimeError("Removed standalone scenario UI returned")
        return body

    bodies = [verify()]
    switched = cdp.evaluate("""
(() => {
  const labels = [...document.querySelectorAll('label')];
  const target = labels.find(item => item.innerText.includes('Scenario 2'));
  if (!target) return false;
  target.click();
  return true;
})()
""")
    if not switched:
        raise RuntimeError("Could not select the maximum option")
    time.sleep(1.5)
    body = verify()
    if "Selected scenario: Maximum By Right" not in body:
        raise RuntimeError("Preliminary Envelope did not follow selected option")

    for expected in ("Journal Square", "R-1"):
        opened = cdp.evaluate("""
(() => {
  const root = document.querySelector(
    '[data-testid="stSelectbox"] input[role="combobox"]'
  );
  if (!root) return false;
  root.click();
  return true;
})()
""")
        if not opened:
            raise RuntimeError("Property selector not found")
        time.sleep(0.25)
        selected = cdp.evaluate(f"""
(() => {{
  const options = [...document.querySelectorAll('[role="option"]')];
  const target = options.find(item => item.innerText.trim() === {json.dumps(expected)});
  if (!target) return false;
  target.click();
  return true;
}})()
""")
        if not selected:
            raise RuntimeError(f"Could not select property fixture {expected}")
        time.sleep(3)
        body = verify()
        if expected not in body:
            raise RuntimeError(f"Property did not change to {expected}")
        bodies.append(body)

    browser_errors = [
        item for item in cdp.exceptions
        if "NotFoundError" in item or "insertBefore" in item
    ]
    if browser_errors:
        raise RuntimeError("; ".join(browser_errors))
    print(json.dumps({
        "properties_verified": ["Jackson Hill", "Journal Square", "R-1"],
        "three_options_each": True,
        "selected_option_summary_synced": True,
        "standalone_assumptions_absent": True,
        "standalone_results_absent": True,
        "browser_errors": browser_errors,
    }))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"error": str(exc)}))
        sys.exit(1)
