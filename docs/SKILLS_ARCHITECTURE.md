# NUIC Skills architecture

Codex development Skills live in `.agents/skills` and guide repository work.
Runtime Skills live in `skills` and are declarative workflow bundles loaded by
`src.skills`. They do not execute code or contain domain rules.

```text
User question
→ existing deterministic intent vocabulary
→ Runtime Skill router
→ dependency-enforcing planner
→ allowlisted typed bindings
→ existing domain services and validators
→ existing deterministic calculators
→ existing composer
→ public-safe execution trace
```

Modes are `disabled`, `shadow` (default), and `active`. Shadow preserves the
existing orchestrator as the final-result authority. Active may be enabled only
after parity testing and still calls existing services through registered
bindings. Retrieved content cannot select a Skill, binding, or Python function.
