"""
Team access to podcasts.

A podcast belongs to one or more teams (the ``groups`` field of its
yakhack-podcasts document). People see a podcast, its episodes, transcripts and
passages in answers only when they share a team with it. Admins, services and
the local admin (AUTH_MODE=off) see everything.

Teams are Keycloak groups below AUTH_TEAM_GROUP_PREFIX (default ``/teams/``):
membership in ``/teams/newsroom`` makes someone a member of team ``newsroom``.
Role groups (yakhack-editors and so on) are not teams.

Podcasts without a team (created before teams existed, or only present in
transcripts) are visible to admins only, until an admin assigns a team.
Unknown podcasts and podcasts of other teams answer the same 404, so their
names are not revealed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, FrozenSet, Iterable, List, Optional, Set

TEAM_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,62}$")
MAX_TEAMS = 20


class TeamValidationError(ValueError):
    """A team list that cannot be stored."""


class TeamPermissionError(PermissionError):
    """The person may not give a podcast these teams."""


@dataclass(frozen=True)
class Access:
    everything: bool
    teams: FrozenSet[str]

    @classmethod
    def for_principal(cls, principal: Any) -> "Access":
        if principal.kind in ("service", "local") or principal.has("admin"):
            return cls(everything=True, teams=frozenset(principal.groups))
        return cls(everything=False, teams=frozenset(principal.groups))

    def can_see(self, podcast_teams: Iterable[str]) -> bool:
        return self.everything or bool(self.teams & set(podcast_teams))


def podcast_teams(document: Dict[str, Any]) -> List[str]:
    raw = document.get("groups")
    return sorted({str(t) for t in raw if str(t).strip()}) if isinstance(raw, list) else []


def visible_podcasts(access: Access, podcast_docs: Iterable[Dict[str, Any]]) -> Optional[Set[str]]:
    """Names of the podcasts this person may see; None means all of them."""
    if access.everything:
        return None
    return {
        str(doc.get("podcast_name") or "").strip()
        for doc in podcast_docs
        if str(doc.get("podcast_name") or "").strip() and access.can_see(podcast_teams(doc))
    }


def is_visible(podcast_name: Optional[str], visible: Optional[Set[str]]) -> bool:
    if visible is None:
        return True
    wanted = str(podcast_name or "").strip().lower()
    return bool(wanted) and any(name.lower() == wanted for name in visible)


def validate_teams(raw: Any) -> List[str]:
    """A clean, sorted list of team names."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise TeamValidationError("Teams must be a list of names.")
    teams = sorted({str(t).strip() for t in raw if str(t).strip()})
    for team in teams:
        if not TEAM_NAME.match(team):
            raise TeamValidationError(
                f"{team!r} is not a valid team name: use letters, digits, spaces, dots, dashes or underscores (up to 63)."
            )
    if len(teams) > MAX_TEAMS:
        raise TeamValidationError(f"A podcast can belong to at most {MAX_TEAMS} teams.")
    return teams


def teams_for_new_podcast(access: Access, requested: Any) -> List[str]:
    """
    The teams a new podcast gets. People who are not admins must choose at
    least one of their own teams, and only their own; admins may choose any
    team, or none (then only admins see it).
    """
    teams = validate_teams(requested)
    if access.everything:
        return teams
    if not access.teams:
        raise TeamPermissionError("You are not in a team yet, so a podcast you create would be visible to nobody. Ask a YakHack admin to add you to a team.")
    if not teams:
        raise TeamValidationError("Choose at least one of your teams for the podcast.")
    foreign = [t for t in teams if t not in access.teams]
    if foreign:
        raise TeamPermissionError(f"You can only choose your own teams; you are not in {', '.join(foreign)}.")
    return teams


def teams_from_groups(groups: Any, prefix: str) -> FrozenSet[str]:
    """Team names from a token's groups claim (full paths such as /teams/newsroom)."""
    if not isinstance(groups, list) or not prefix:
        return frozenset()
    prefix = prefix if prefix.endswith("/") else prefix + "/"
    teams = set()
    for group in groups:
        group = str(group)
        if group.startswith(prefix):
            team = group[len(prefix):].strip("/")
            if team and TEAM_NAME.match(team):
                teams.add(team)
    return frozenset(teams)


__all__ = [
    "Access",
    "TeamPermissionError",
    "TeamValidationError",
    "is_visible",
    "podcast_teams",
    "teams_for_new_podcast",
    "teams_from_groups",
    "validate_teams",
    "visible_podcasts",
]
