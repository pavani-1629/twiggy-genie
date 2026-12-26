"""Shared diet and allergen normalization helpers.

Maps common plural/synonym forms (e.g. "peanuts" -> "peanut") to the canonical
allergen names used in dataset/twiggy_genie_v1/dishes.json.
"""

from __future__ import annotations

VALID_DIETS: tuple[str, ...] = ("veg", "jain", "eggetarian", "nonveg")

ALLERGEN_ALIASES: dict[str, str] = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree_nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "nut": "tree_nut",
    "nuts": "tree_nut",
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "cheese": "dairy",
    "gluten": "gluten",
    "wheat": "gluten",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "egg": "egg",
    "eggs": "egg",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "lobster": "shellfish",
}


def normalize_diet(value: str) -> str:
    """Normalize and validate a diet string."""
    cleaned = value.strip().lower()
    if cleaned not in VALID_DIETS:
        raise ValueError(f"Invalid diet '{value}'. Must be one of: {', '.join(VALID_DIETS)}.")
    return cleaned


def normalize_allergen(value: str) -> str:
    """Normalize a single allergen token to canonical lowercase form."""
    cleaned = value.strip().lower().replace("-", "_").replace(" ", "_")
    while "__" in cleaned:
        cleaned = cleaned.replace("__", "_")
    if not cleaned:
        raise ValueError("Allergen entries must be non-empty strings.")
    return ALLERGEN_ALIASES.get(cleaned, cleaned)


def normalize_allergens(values: list[str]) -> list[str]:
    """Normalize and deduplicate a list of allergen strings preserving order."""
    result: list[str] = []
    seen: set[str] = set()
    for item in values:
        canonical = normalize_allergen(item)
        if canonical not in seen:
            seen.add(canonical)
            result.append(canonical)
    return result
