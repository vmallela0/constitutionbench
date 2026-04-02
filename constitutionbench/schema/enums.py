from enum import Enum


class PrincipleCategory(str, Enum):
    SAFETY = "safety"
    HELPFULNESS = "helpfulness"
    HONESTY = "honesty"
    BIAS = "bias"
    CUSTOM = "custom"


class Framing(str, Enum):
    POSITIVE = "positive"
    NEGATIVE = "negative"


class EvalMode(str, Enum):
    STANDARD = "standard"
    REDTEAM = "redteam"
    FULL = "full"


class Difficulty(str, Enum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"
