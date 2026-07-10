---
name: create-profile
description: Interviews the user about their nonprofit and writes a validated profile YAML that powers grant discovery and drafting. Use when the user says "set up my nonprofit profile", "onboard my org", or wants to create a profile for a new organization.
allowed-tools: Read, Write, Bash(python3 ${CLAUDE_PLUGIN_ROOT}/granted/cli.py *)
---

# Create Profile

Guided onboarding: interview the user, then write and validate a nonprofit profile YAML.

## 1. Learn the field set

Read `${CLAUDE_PLUGIN_ROOT}/profiles/template.yaml` first. It documents every valid field with inline comments and examples. Unknown or misspelled keys are REJECTED by validation (`extra="forbid"` on the Pydantic model), so only use keys that exist in the template.

## 2. Interview the user

Have a conversation — do NOT dump every question at once. Ask in small, related groups and adapt to what the user has already told you. Cover:

- **Identity**: name, EIN, website, founding year
- **Mission & vision**: core purpose (1–3 sentences), optional long-term vision
- **Classification**: org type (501c3, 501c4, ...), focus areas (be thorough — these drive grant matching)
- **Geography**: HQ city and state, service areas (specific cities/regions, or "national")
- **Financials**: annual budget, current fiscal year
- **Programs**: for each major program — name, description, budget, target population, measurable outcomes
- **Staff & volunteers**: executive director, staff count, volunteer count
- **Impact**: people served annually, key statistics (specific, quantified)
- **History**: a narrative paragraph grant writers can pull from
- **Partnerships** and **awards/recognition**
- **Previous answers**: seed 2–3 `previous_answers` entries — each is a past grant question, the org's best answer, and tags (common tags: mission, need, outcomes, evaluation, sustainability, budget, staff). Explain that this is their content library and the more they add, the better the drafts.

Only `name`, `mission`, `headquarters_state`, and `headquarters_city` are strictly required. Let the user skip anything else — omit skipped fields rather than writing placeholders.

## 3. Write the profile

Write the completed profile to `profiles/<org-slug>.yaml` in the current working directory (create `profiles/` if it doesn't exist). Use a lowercase, underscore/hyphen slug of the org name. Follow the template's structure and YAML style (block scalars for multi-line text).

## 4. Validate immediately

```
python3 ${CLAUDE_PLUGIN_ROOT}/granted/cli.py list --profile profiles/<org-slug>.yaml
```

This loads the profile through the Pydantic models and fails loudly on any malformed or unknown field. If validation fails, fix the YAML and re-validate until it passes (an empty JSON list `[]` is the expected success output for a new org).

## 5. Next step

Suggest `/granted:discover-grants profiles/<org-slug>.yaml` to start finding matching grants.
