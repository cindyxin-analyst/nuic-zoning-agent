# OpenAI Skills deployment

`.agents/skills` are Codex repository-maintenance instructions; they are not
included automatically in deployed FastAPI or Streamlit applications. `skills/`
contains local NUIC Runtime Skills loaded by Phase 30.

Validate with `python scripts/skills/validate_runtime_skills.py`, inspect with
`python scripts/skills/list_runtime_skills.py`, and create one-version-per-Skill
archives with `python scripts/skills/package_runtime_skills.py`. Archives are
written to `dist/skills/` and are not uploaded.

A future hosted deployment may upload one bundle through an officially
supported OpenAI Skills endpoint, record the returned `skill_id`, and pin the
exact version in each environment. Production should not permanently track
`latest`; rollback means restoring the previously recorded ID/version.
Development, staging, and production should have separate pinned configuration.
Credentials belong in the platform secret store, never a Skill bundle.

Phase 30 uses only the local loader. It neither requires nor enables a Hosted
Skills API provider. If the installed OpenAI SDK lacks such an endpoint, do not
upgrade it solely for this phase and do not create a pretend provider. Hosted
Skills remain a documented future integration point.
