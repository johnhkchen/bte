"""Profile management CLI commands and interactive prompting."""

from __future__ import annotations

import click

from bte.core.config import (
    CAPABILITY_CATEGORIES,
    DELIVERY_SPEEDS,
    PROFICIENCY_LEVELS,
    QUALITY_TIERS,
    Capability,
    OperatorProfile,
    save_config,
)


def _choose_from_list(prompt_text: str, options: list[str], default: str = "") -> str:
    """Present a numbered list and return the chosen option."""
    click.echo(f"\n{prompt_text}:")
    for i, opt in enumerate(options, 1):
        marker = " *" if opt == default else ""
        click.echo(f"  {i}. {opt}{marker}")
    while True:
        raw = click.prompt(
            "Choose number",
            default=str(options.index(default) + 1) if default in options else "1",
        )
        try:
            idx = int(raw) - 1
            if 0 <= idx < len(options):
                return options[idx]
        except ValueError:
            pass
        click.echo(f"  Please enter a number between 1 and {len(options)}.")


def _prompt_csv(prompt_text: str, current: list[str]) -> list[str]:
    """Prompt for comma-separated values, returning a list."""
    default = ", ".join(current) if current else ""
    raw = click.prompt(prompt_text, default=default, show_default=bool(default))
    if not raw.strip():
        return []
    return [v.strip() for v in raw.split(",") if v.strip()]


def _prompt_capability(existing: Capability | None = None) -> Capability:
    """Prompt for a single capability entry."""
    default_cat = existing.category if existing else ""
    category = _choose_from_list("Capability category", CAPABILITY_CATEGORIES, default=default_cat)

    current_subs = existing.subcategories if existing else []
    subcategories = _prompt_csv(
        "Subcategories/specifics (comma-separated)", current_subs
    )

    default_prof = existing.proficiency if existing else "intermediate"
    proficiency = _choose_from_list("Proficiency level", PROFICIENCY_LEVELS, default=default_prof)

    return Capability(
        category=category, subcategories=subcategories, proficiency=proficiency
    )


def _prompt_capabilities(current: list[Capability]) -> list[Capability]:
    """Prompt for the full capabilities list with add/keep/clear flow."""
    if current:
        click.echo("\nCurrent capabilities:")
        for i, cap in enumerate(current, 1):
            subs = ", ".join(cap.subcategories) if cap.subcategories else "(none)"
            click.echo(f"  {i}. {cap.category} ({cap.proficiency}): {subs}")
        keep = click.confirm("Keep existing capabilities?", default=True)
        if not keep:
            current = []

    capabilities = list(current)
    while True:
        if capabilities:
            if not click.confirm("Add another capability?", default=False):
                break
        else:
            click.echo("\nAdd at least one capability.")
        capabilities.append(_prompt_capability())
    return capabilities


def prompt_profile(operator: OperatorProfile) -> OperatorProfile:
    """Interactive prompting for all profile fields. Returns updated profile."""
    name = click.prompt("Operator name", default=operator.name or "")

    capabilities = _prompt_capabilities(operator.capabilities)

    tools = _prompt_csv("Tools/stack (comma-separated)", operator.tools)

    delivery_speed = _choose_from_list(
        "Typical delivery speed", DELIVERY_SPEEDS, default=operator.delivery_speed
    )

    quality_tier = _choose_from_list(
        "Quality tier", QUALITY_TIERS, default=operator.quality_tier
    )

    domain_experience = _prompt_csv(
        "Domain experience (comma-separated)", operator.domain_experience
    )

    cost_structure = click.prompt(
        "Cost structure (e.g., 'solo, low overhead')",
        default=operator.cost_structure or "",
        show_default=bool(operator.cost_structure),
    )

    strengths = _prompt_csv("Strengths (comma-separated)", operator.strengths)
    constraints = _prompt_csv("Constraints (comma-separated)", operator.constraints)

    return OperatorProfile(
        name=name,
        capabilities=capabilities,
        tools=tools,
        delivery_speed=delivery_speed,
        cost_structure=cost_structure,
        quality_tier=quality_tier,
        domain_experience=domain_experience,
        strengths=strengths,
        constraints=constraints,
    )


def _format_profile(op: OperatorProfile) -> str:
    """Format an operator profile for display."""
    lines = [f"Operator Profile: {op.name or '(not set)'}"]

    if op.capabilities:
        lines.append("Capabilities:")
        for cap in op.capabilities:
            subs = ", ".join(cap.subcategories) if cap.subcategories else "(none)"
            lines.append(f"  - {cap.category} ({cap.proficiency}): {subs}")
    else:
        lines.append("Capabilities: (not set)")

    lines.append(f"Tools: {', '.join(op.tools) if op.tools else '(not set)'}")
    lines.append(f"Delivery speed: {op.delivery_speed}")
    lines.append(f"Quality tier: {op.quality_tier}")
    lines.append(
        f"Domain experience: {', '.join(op.domain_experience) if op.domain_experience else '(not set)'}"
    )
    lines.append(f"Cost structure: {op.cost_structure or '(not set)'}")
    lines.append(
        f"Strengths: {', '.join(op.strengths) if op.strengths else '(not set)'}"
    )
    lines.append(
        f"Constraints: {', '.join(op.constraints) if op.constraints else '(not set)'}"
    )
    return "\n".join(lines)


@click.group()
@click.pass_context
def profile(ctx: click.Context) -> None:
    """Manage the operator capability profile."""
    pass


@profile.command()
@click.pass_context
def show(ctx: click.Context) -> None:
    """Display the current operator profile."""
    config = ctx.obj["config"]
    click.echo(_format_profile(config.operator))


@profile.command()
@click.pass_context
def edit(ctx: click.Context) -> None:
    """Interactively update the operator profile."""
    config = ctx.obj["config"]
    click.echo("Edit Operator Profile")
    click.echo("=" * 40)
    config.operator = prompt_profile(config.operator)
    save_config(config)
    click.echo("\nProfile saved.")
