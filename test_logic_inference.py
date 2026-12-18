"""Regression tests for deterministic handling of a common invalid syllogism."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import answers

question = (
    "All cats are animals. Some animals live in water. "
    "Does it necessarily follow that some cats live in water?"
)
answer = answers.logical_inference(question)
assert answer.startswith("NO."), answer
assert "Counterexample:" in answer, answer
assert "cats" in answer.lower() and "animals" in answer.lower(), answer

# Whitespace and capitalization should not affect recognition.
variant = "ALL cats are animals.   SOME animals live in water. Does it follow that some cats live in water?"
assert answers.logical_inference(variant).startswith("NO.")

# Do not apply this rule when the predicates differ or the inference form is unsupported.
assert answers.logical_inference(
    "All cats are animals. Some animals are brown. Does it follow that some cats live in water?"
) == ""
assert answers.logical_inference("What is the capital of France?") == ""

print("3 logic inference regression checks passed")
