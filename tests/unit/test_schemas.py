from app.providers.schemas import SCHEMAS, schema_issues


def test_all_gemini_schemas_are_complete() -> None:
    assert SCHEMAS
    problems = []
    for name, schema in SCHEMAS.items():
        for issue in schema_issues(schema):
            problems.append(f"{name}: {issue}")
    assert problems == []
    interview = SCHEMAS["interview"]["properties"]
    for key in ["technical", "behavioral", "project", "role", "frameworks"]:
        assert "items" in interview[key]
        assert interview[key]["items"]["type"] == "object"
