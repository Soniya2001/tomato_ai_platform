from .prompt_registry import get_prompt


def evaluate_prompt_outputs(prompt_name: str, test_cases: list):
    prompt = get_prompt(prompt_name)

    if prompt is None:
        raise ValueError("Prompt not found")

    if not test_cases:
        raise ValueError("At least one test case is required")

    results = []
    passed = 0

    for index, case in enumerate(test_cases, start=1):
        actual_output = case["actual_output"].lower()
        expected_keyword = case["expected_keyword"].lower()

        success = expected_keyword in actual_output

        if success:
            passed += 1

        results.append({
            "test_case": index,
            "expected_keyword": case["expected_keyword"],
            "passed": success
        })

    total = len(test_cases)

    return {
        "prompt_name": prompt_name,
        "prompt_version": prompt["version"],
        "total_tests": total,
        "passed": passed,
        "failed": total - passed,
        "score": round((passed / total) * 100, 2),
        "results": results
    }