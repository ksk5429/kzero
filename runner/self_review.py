"""Self-review loop for K-ZERO Council agents.

After generating a public response, a review pass checks consistency,
character fidelity, and whether the agent actually addressed challenges.
If review fails, the response is regenerated with feedback.
"""


def build_review_prompt(
    character_name: str,
    response_text: str,
    phase: str,
    was_challenged_by: list[str],
) -> str:
    """Build a self-review prompt that checks the response quality."""
    checks = [
        f"1. CHARACTER: Does this sound like {character_name}? "
        f"Is the voice authentic, or is it generic LLM output?",
        "2. DODGE CHECK: If someone challenged this agent, "
        "did the response actually address it — or dodge?",
        "3. SUBSTANCE: Does the response say something specific, "
        "or is it vague platitudes?",
        "4. EMOTION: Does the response show genuine feeling, "
        "or is it flat and robotic?",
    ]

    challenger_note = ""
    if was_challenged_by:
        names = ", ".join(was_challenged_by)
        challenger_note = (
            f"\nIMPORTANT: {character_name} was challenged by {names}. "
            f"The response MUST address this directly.\n"
        )

    return (
        f"SELF-REVIEW: You are {character_name}'s quality gate.\n"
        f"Review this response for the {phase} phase:\n\n"
        f'"""{response_text}"""\n\n'
        f"{challenger_note}"
        f"Check:\n" + "\n".join(checks) + "\n\n"
        f"Reply with ONLY one of:\n"
        f"- PASS (if all checks pass)\n"
        f"- FAIL: [one sentence explaining what's wrong and how to fix it]"
    )


def build_revision_prompt(
    original_response: str,
    review_feedback: str,
    topic: str,
) -> str:
    """Build a prompt to regenerate the response using review feedback."""
    return (
        f"Your previous response was reviewed and needs improvement.\n\n"
        f'Previous response: """{original_response}"""\n\n'
        f"Review feedback: {review_feedback}\n\n"
        f"Original task: {topic[:500]}\n\n"
        f"Now write an improved response that addresses the feedback. "
        f"Keep the same core position but fix the identified issues."
    )
