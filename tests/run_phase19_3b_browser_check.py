"""Real Chromium CDP smoke check for the Phase 19.3B reconciliation regression."""

import json
import sys
import time
import urllib.request

import websocket


class CDP:
    def __init__(self, url):
        self.ws = websocket.create_connection(
            url, timeout=10, origin="http://localhost:9223"
        )
        self.next_id = 0
        self.exceptions = []

    def call(self, method, params=None):
        self.next_id += 1
        request_id = self.next_id
        self.ws.send(json.dumps({
            "id": request_id,
            "method": method,
            "params": params or {},
        }))
        while True:
            message = json.loads(self.ws.recv())
            if message.get("method") == "Runtime.exceptionThrown":
                details = message["params"]["exceptionDetails"]
                self.exceptions.append(details.get("text", "browser exception"))
            if message.get("id") == request_id:
                if "error" in message:
                    raise RuntimeError(message["error"])
                return message.get("result", {})

    def evaluate(self, expression):
        result = self.call("Runtime.evaluate", {
            "expression": expression,
            "returnByValue": True,
            "awaitPromise": True,
        })
        return result.get("result", {}).get("value")


def wait_for(cdp, expression, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if cdp.evaluate(expression):
            return
        time.sleep(0.25)
    raise TimeoutError(expression)


def main():
    targets = json.load(urllib.request.urlopen(
        "http://127.0.0.1:9223/json", timeout=10
    ))
    target = next(item for item in targets if item["type"] == "page")
    cdp = CDP(target["webSocketDebuggerUrl"])
    cdp.call("Runtime.enable")
    cdp.call("Page.enable")
    cdp.call("Log.enable")
    cdp.call("Page.navigate", {"url": "http://127.0.0.1:8523"})
    wait_for(
        cdp,
        "document.body && document.body.innerText.includes('Development Scenario Calculator')",
    )
    wait_for(
        cdp,
        """document.querySelectorAll('input[type="number"]').length >= 8 &&
[...document.querySelectorAll('button')].some(
  item => item.innerText.includes('Recalculate scenario')
)""",
    )
    values = ((75, 800), (70, 900), (72, 850), (78, 775), (80, 750))
    for efficiency, unit_size in values:
        changed = cdp.evaluate(f"""
(() => {{
  const inputs = document.querySelectorAll('input[type="number"]');
  if (inputs.length < 9) return false;
  const setter = Object.getOwnPropertyDescriptor(
    window.HTMLInputElement.prototype, 'value'
  ).set;
  for (const [element, value] of [[inputs[1], '{efficiency}'], [inputs[2], '{unit_size}'], [inputs[8], '8000']]) {{
    setter.call(element, value);
    element.dispatchEvent(new Event('input', {{bubbles: true}}));
    element.dispatchEvent(new Event('change', {{bubbles: true}}));
  }}
  const button = [...document.querySelectorAll('button')].find(
    item => item.innerText.includes('Recalculate scenario')
  );
  if (!button) return false;
  button.click();
  return true;
}})()
""")
        if not changed:
            raise RuntimeError("Could not update or submit scenario widgets")
        wait_for(
            cdp,
            "document.body.innerText.includes('Scenario Results')",
        )
        time.sleep(0.75)

    # Change property through the real selectbox using browser input events.
    selectbox = cdp.evaluate("""
(() => {
  const root = document.querySelector('[data-testid="stSelectbox"]');
  if (!root) return false;
  root.click();
  return true;
})()
""")
    if not selectbox:
        raise RuntimeError("Fixture property selectbox was not found")
    cdp.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "ArrowDown"})
    cdp.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": "ArrowDown"})
    cdp.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Enter"})
    cdp.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Enter"})
    time.sleep(1.5)
    wait_for(
        cdp,
        "document.body.innerText.includes('Development Scenario Calculator')",
    )
    submitted = cdp.evaluate("""
(() => {
  const inputs = document.querySelectorAll('input[type="number"]');
  if (inputs.length < 9) return false;
  const setter = Object.getOwnPropertyDescriptor(
    window.HTMLInputElement.prototype, 'value'
  ).set;
  setter.call(inputs[8], '8000');
  inputs[8].dispatchEvent(new Event('input', {bubbles: true}));
  inputs[8].dispatchEvent(new Event('change', {bubbles: true}));
  const button = [...document.querySelectorAll('button')].find(
    item => item.innerText.includes('Recalculate scenario')
  );
  if (!button) return false;
  button.click();
  return true;
})()
""")
    if not submitted:
        raise RuntimeError("Could not submit after property change")
    time.sleep(1.5)

    body = cdp.evaluate("document.body.innerText")
    browser_errors = [
        item for item in cdp.exceptions
        if "insertBefore" in item or "NotFoundError" in item
    ]
    if browser_errors:
        raise RuntimeError("; ".join(browser_errors))
    if "Scenario Results" not in body or "Eligibility and Constraints" not in body:
        raise RuntimeError("Stable calculator regions disappeared")
    if "Current Preliminary Envelope" not in body or "Planning footprint" not in body:
        raise RuntimeError("Preliminary envelope did not use the current scenario")
    print(json.dumps({
        "submissions": 6,
        "property_change": True,
        "insert_before_errors": browser_errors,
        "scenario_results_visible": True,
        "preliminary_envelope_synced": True,
    }))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"error": str(exc)}))
        sys.exit(1)
