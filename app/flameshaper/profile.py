"""12.1.7 Devastation uses the same class tree and MID2 pieces as Augmentation."""
from augmentation.profile import Profile, parse_evoker


def parse(text) -> Profile:
    return parse_evoker(text, "devastation")
