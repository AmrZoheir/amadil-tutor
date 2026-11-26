# Item bank

One YAML file per unit. Schema: `backend/app/content/schema.py` (`Item`).

Rules (Technical Plan §8):
- Written originally by contracted Egyptian maths teachers; ministry books are references only.
- A second teacher reviews every item before use (`review_status: reviewed`).
- Hint ladder has exactly 4 levels: 1–2 are reasoning prompts, 3–4 content hints. **No hint states the answer** —
  `backend/tests/test_policy_and_checks.py::test_no_item_hint_or_template_leaks` enforces this for every item.
- Each unit includes labelled "find the error" items.
- Validation unit target: 100–150 items + 15–20 find-the-error items.

The items in `items/` today are placeholders for the skeleton.
