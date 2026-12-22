"""Map real linter and test output to short explanations.

Explanations are suggestions. They are not a replacement for tool output.
"""

FLAKE8_HINTS = (
    (
        "E501",
        "Flake8 E501 means a line is longer than the configured limit.",
    ),
    (
        "F401",
        "Flake8 F401 means an imported name is never used.",
    ),
    (
        "F841",
        "Flake8 F841 means a variable is assigned and never used.",
    ),
    (
        "E302",
        "Flake8 E302 means a function or class needs two blank lines above it.",
    ),
    (
        "E303",
        "Flake8 E303 means there are too many blank lines.",
    ),
    (
        "W291",
        "Flake8 W291 means a line has trailing whitespace.",
    ),
    (
        "W293",
        "Flake8 W293 means a blank line contains spaces or tabs.",
    ),
    (
        "E999",
        "Flake8 E999 means Python could not parse the file.",
    ),
    (
        "F821",
        "Flake8 F821 means a name is used before it is defined.",
    ),
)

PYTEST_HINTS = (
    (
        "AssertionError",
        "Pytest reported an assertion failure. The test expected a "
        "different value from the one the code returned.",
    ),
    (
        "ModuleNotFoundError",
        "Pytest could not import a module. The package is missing "
        "or the import path does not match the project layout.",
    ),
    (
        "ImportError",
        "Pytest failed while importing a test or the application module.",
    ),
    (
        "FixtureLookupError",
        "A test requested a fixture that Pytest could not find.",
    ),
    (
        "SyntaxError",
        "Python could not parse a file, so Pytest stopped before the "
        "test body ran.",
    ),
    (
        "NoRegionError",
        "boto3 was created without an AWS region. The unit tests set "
        "a dummy region in tests/conftest.py before importing the handler.",
    ),
)

CFN_HINTS = (
    (
        "E0000",
        "cfn-lint could not parse template.yaml. Check indentation and "
        "YAML syntax.",
    ),
    (
        "E3001",
        "cfn-lint found a resource property that the resource type "
        "does not support.",
    ),
    (
        "E3002",
        "cfn-lint found a required property that the template omits.",
    ),
    (
        "E3003",
        "cfn-lint found an additional property that the resource type "
        "does not allow.",
    ),
    (
        "W2001",
        "cfn-lint found a parameter that the template never references.",
    ),
    (
        "W3005",
        "cfn-lint found a property that is not required and is unused.",
    ),
)


def suggestions_for(text):
    """Return hint text for codes that actually appear in the output."""
    found = []
    source = text or ""
    catalogs = (
        ("Flake8", FLAKE8_HINTS),
        ("Pytest", PYTEST_HINTS),
        ("cfn-lint", CFN_HINTS),
    )
    for tool, hints in catalogs:
        for code, message in hints:
            if code in source:
                found.append({
                    "tool": tool,
                    "code": code,
                    "message": message,
                })
    if not found and source.strip():
        found.append({
            "tool": "General",
            "code": "",
            "message": (
                "Compare the actual output with the command that failed. "
                "Fix the file named in that output, then run validation again."
            ),
        })
    return found


def failed_checks(report):
    """Return checks whose recorded status is not PASS."""
    if not report:
        return []
    return [
        check for check in report.get("checks", [])
        if check.get("status") != "PASS"
    ]
