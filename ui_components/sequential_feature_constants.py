"""Labels and routes for staged feature conversion controls."""

SEQUENTIAL_FEATURE_TARGETS = {
    "Gradient": ("Hybrid",),
}

SEQUENTIAL_FEATURE_LABELS = {
    "EN": {
        "Gradient": "Continue with Gradient",
        "Hybrid": "Convert to Hybrid",
    },
    "TR": {
        "Gradient": "Gradient ile Devam Et",
        "Hybrid": "Hybrid'e Donustur",
    },
}

SEQUENTIAL_FEATURE_TOOLTIPS = {
    "EN": {
        "Gradient": "Preserve the generated structure and continue with Gradient parameters.",
        "Hybrid": "Use the generated field as the first Hybrid structure.",
    },
    "TR": {
        "Gradient": "Uretilen yapiyi koruyup Gradient parametreleriyle devam eder.",
        "Hybrid": "Uretilen field'i ilk Hybrid yapisi olarak kullanir.",
    },
}
