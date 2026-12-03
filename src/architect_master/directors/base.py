"""Base director interface and declarative YAML Knowledge Base rule evaluator."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from architect_master.models import (
    ActionItem,
    DirectorReport,
    Discipline,
    Finding,
    ProjectInput,
    RuleDefinition,
    Severity,
)

if TYPE_CHECKING:
    from collections.abc import Mapping


_SEVERITY_PRIORITY: dict[Severity, int] = {
    Severity.CRITICAL: 1,
    Severity.HIGH: 2,
    Severity.MEDIUM: 3,
    Severity.LOW: 4,
    Severity.INFO: 5,
}

_SEVERITY_IMPACT: dict[Severity, float] = {
    Severity.CRITICAL: 9.0,
    Severity.HIGH: 5.0,
    Severity.MEDIUM: 2.5,
    Severity.LOW: 1.0,
    Severity.INFO: 0.5,
}


def check_rule_passes(rule: RuleDefinition, observed: float | bool | str) -> bool:
    """Evaluate whether `observed` satisfies `rule.operator` and `rule.threshold`."""
    op = rule.operator
    threshold = rule.threshold

    if isinstance(observed, bool) or isinstance(threshold, bool):
        if op == "==":
            return bool(observed) == bool(threshold)
        if op == "!=":
            return bool(observed) != bool(threshold)
        return False

    if isinstance(observed, str) or isinstance(threshold, str):
        if op == "==":
            return str(observed) == str(threshold)
        if op == "!=":
            return str(observed) != str(threshold)
        return False

    obs_num = float(observed)
    thr_num = float(threshold)
    match op:
        case ">=":
            return obs_num >= thr_num
        case "<=":
            return obs_num <= thr_num
        case ">":
            return obs_num > thr_num
        case "<":
            return obs_num < thr_num
        case "==":
            return abs(obs_num - thr_num) <= 1e-6
        case "!=":
            return abs(obs_num - thr_num) > 1e-6
        case "between":
            if rule.threshold_max is None:
                return False
            return thr_num <= obs_num <= float(rule.threshold_max)
        case _:
            return False


def evaluate_ruleset(
    rules: list[RuleDefinition],
    metrics: Mapping[str, float | bool | str],
    project: ProjectInput,
    *,
    location: str | None = None,
) -> list[Finding]:
    """Evaluate a list of declarative YAML rules against extracted numeric/boolean metrics."""
    findings: list[Finding] = []
    for rule in rules:
        if rule.applicable_typologies and project.typology not in rule.applicable_typologies:
            continue
        if rule.metric not in metrics:
            continue
        observed = metrics[rule.metric]
        if not check_rule_passes(rule, observed):
            expected_str = (
                f"{rule.threshold}..{rule.threshold_max} {rule.unit}".strip()
                if rule.operator == "between"
                else f"{rule.operator} {rule.threshold} {rule.unit}".strip()
            )
            findings.append(
                Finding(
                    rule_id=rule.rule_id,
                    discipline=rule.discipline,
                    severity=rule.severity,
                    title=rule.title,
                    description=rule.description,
                    recommendation=rule.recommendation,
                    metric_name=rule.metric,
                    observed_value=observed if not isinstance(observed, bool) else str(observed),
                    expected_value=expected_str,
                    location=location,
                )
            )
    return findings


def findings_to_action_items(findings: list[Finding]) -> list[ActionItem]:
    """Synthesize prioritized, deduplicated improvement actions from findings."""
    actions: list[ActionItem] = []
    seen_titles: set[str] = set()
    sorted_findings = sorted(findings, key=lambda f: _SEVERITY_PRIORITY[f.severity])
    for finding in sorted_findings:
        key = f"{finding.discipline.value}:{finding.title}"
        if key in seen_titles:
            continue
        seen_titles.add(key)
        actions.append(
            ActionItem(
                priority=_SEVERITY_PRIORITY[finding.severity],
                discipline=finding.discipline,
                title=finding.title,
                action=finding.recommendation,
                estimated_score_impact=_SEVERITY_IMPACT[finding.severity],
                related_rule_ids=[finding.rule_id],
            )
        )
    return actions


class BaseDirector(ABC):
    """Abstract base class for all Architect-Master specialist directors."""

    discipline: Discipline

    @abstractmethod
    def review(
        self,
        project: ProjectInput,
        rules: list[RuleDefinition] | None = None,
    ) -> DirectorReport:
        """Analyze `project` and return a structured `DirectorReport`."""
