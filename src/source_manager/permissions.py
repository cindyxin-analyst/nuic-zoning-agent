from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import logging
import os

from src.schemas.source_manager import SourceManagerRole


LOGGER = logging.getLogger(__name__)


class SourceManagerAccessDenied(PermissionError):
    pass


class AuthMode(str, Enum):
    LOCAL_BOOTSTRAP = "local_bootstrap"
    AUTHENTICATED_ALLOWLIST = "authenticated_allowlist"
    EXTERNAL_AUTH = "external_auth"
    DISABLED = "disabled"


@dataclass(frozen=True)
class SourceManagerIdentity:
    user_id: str | None
    display_name: str
    role: SourceManagerRole
    authenticated: bool
    auth_mode: str
    email: str | None = None
    is_local_bootstrap: bool = False
    is_trusted_private_viewer: bool = False


@dataclass(frozen=True)
class AdministratorContact:
    name: str
    email: str | None
    message: str


def _setting(name: str, default: str = "") -> str:
    value: object = default
    try:
        import streamlit as st
        if name in st.secrets:
            value = st.secrets[name]
    except Exception:
        pass
    if name in os.environ:
        value = os.environ[name]
    return str(value).strip()


def _enabled(name: str, default: bool = False) -> bool:
    fallback = "true" if default else "false"
    return _setting(name, fallback).casefold() in {"1", "true", "yes", "on"}


def _configured_users(name: str) -> set[str]:
    return {value.strip().casefold() for value in _setting(name).split(",") if value.strip()}


def environment_name() -> str:
    return _setting("NUIC_ENVIRONMENT", "development").casefold()


def app_surface() -> str:
    return _setting("NUIC_APP_SURFACE", "public_full_app").casefold()


def private_app_confirmed() -> bool:
    return _enabled("NUIC_PRIVATE_APP_CONFIRMED")


def auth_mode() -> AuthMode:
    raw = _setting("NUIC_AUTH_MODE", "disabled").casefold()
    if raw == "deny_all":
        raw = AuthMode.DISABLED.value
    try:
        return AuthMode(raw)
    except ValueError:
        LOGGER.error("Invalid NUIC_AUTH_MODE; Source Manager access is denied.")
        return AuthMode.DISABLED


def administrator_contact() -> AdministratorContact:
    return AdministratorContact(
        name=_setting("NUIC_SOURCE_MANAGER_ADMIN_NAME", "NUIC System Administrator"),
        email=_setting("NUIC_SOURCE_MANAGER_ADMIN_EMAIL") or None,
        message=_setting(
            "NUIC_SOURCE_MANAGER_ADMIN_MESSAGE",
            "Contact the NUIC system administrator to request Source Manager access.",
        ),
    )


def _anonymous(mode: AuthMode) -> SourceManagerIdentity:
    return SourceManagerIdentity(None, "Anonymous", SourceManagerRole.VIEWER, False, mode.value)


def _configured_local_role() -> SourceManagerRole | None:
    raw = _setting("NUIC_LOCAL_SOURCE_MANAGER_ROLE").casefold().replace(" ", "_")
    return {
        "source_manager": SourceManagerRole.SOURCE_MANAGER,
        "system_administrator": SourceManagerRole.SYSTEM_ADMINISTRATOR,
    }.get(raw)


def _resolve_legacy_local_bootstrap(mode: AuthMode) -> SourceManagerIdentity:
    """Keep Phase 31 deployments working while the explicit bootstrap settings migrate."""
    user = _setting("NUIC_LOCAL_SOURCE_MANAGER_USER")
    if not user:
        return _anonymous(mode)
    normalized = user.casefold()
    if normalized in _configured_users("NUIC_SOURCE_MANAGER_ADMIN_USERS"):
        role = SourceManagerRole.SYSTEM_ADMINISTRATOR
    elif normalized in _configured_users("NUIC_SOURCE_MANAGER_ALLOWED_USERS"):
        role = SourceManagerRole.SOURCE_MANAGER
    else:
        role = SourceManagerRole.VIEWER
    return SourceManagerIdentity(user, user, role, True, mode.value, email=user)


def resolve_current_user(
    *,
    authenticated_user_id: str | None = None,
    authenticated_email: str | None = None,
    authenticated_display_name: str | None = None,
) -> SourceManagerIdentity:
    """Resolve identity only from server configuration or a trusted auth-provider caller.

    Streamlit query parameters and session state are deliberately not inputs.
    """
    mode = auth_mode()
    environment = environment_name()
    if (
        environment == "production"
        and _enabled("NUIC_TRUST_PRIVATE_APP_VIEWERS")
        and _enabled("SOURCE_MANAGER_ENABLED", True)
        and app_surface() == "private_source_manager"
        and private_app_confirmed()
    ):
        return SourceManagerIdentity(
            authenticated_user_id or "trusted-private-app-viewer",
            authenticated_display_name or "Private app operator",
            SourceManagerRole.SYSTEM_ADMINISTRATOR,
            True,
            "trusted_private_app_viewer",
            email=authenticated_email,
            is_trusted_private_viewer=True,
        )
    if mode is AuthMode.LOCAL_BOOTSTRAP:
        if environment not in {"development", "test"}:
            LOGGER.critical("local_bootstrap is forbidden outside development and test.")
            return _anonymous(mode)
        legacy_configured = any(_setting(name) for name in (
            "NUIC_LOCAL_SOURCE_MANAGER_USER",
            "NUIC_SOURCE_MANAGER_ALLOWED_USERS",
            "NUIC_SOURCE_MANAGER_ADMIN_USERS",
        ))
        if _enabled("NUIC_SOURCE_MANAGER_ENABLED") and legacy_configured:
            return _resolve_legacy_local_bootstrap(mode)
        role = _configured_local_role()
        enabled = _enabled("NUIC_LOCAL_SOURCE_MANAGER_ENABLED")
        if not enabled:
            # Backward compatibility is limited to the earlier explicit global gate.
            if _enabled("NUIC_SOURCE_MANAGER_ENABLED"):
                return _resolve_legacy_local_bootstrap(mode)
            return _anonymous(mode)
        if role is None:
            return _anonymous(mode)
        user_id = _setting("NUIC_LOCAL_SOURCE_MANAGER_USER_ID")
        display_name = _setting("NUIC_LOCAL_SOURCE_MANAGER_NAME")
        if not user_id or not display_name:
            return _anonymous(mode)
        return SourceManagerIdentity(
            user_id, display_name, role, True, mode.value,
            is_local_bootstrap=True,
        )

    if mode in {AuthMode.AUTHENTICATED_ALLOWLIST, AuthMode.EXTERNAL_AUTH}:
        if not authenticated_user_id or not authenticated_email:
            return _anonymous(mode)
        normalized = authenticated_email.casefold()
        administrators = _configured_users("NUIC_SYSTEM_ADMIN_ALLOWED_EMAILS")
        managers = _configured_users("NUIC_SOURCE_MANAGER_ALLOWED_EMAILS")
        if normalized in administrators:
            role = SourceManagerRole.SYSTEM_ADMINISTRATOR
        elif normalized in managers:
            role = SourceManagerRole.SOURCE_MANAGER
        else:
            role = SourceManagerRole.VIEWER
        return SourceManagerIdentity(
            authenticated_user_id,
            authenticated_display_name or authenticated_email,
            role,
            True,
            mode.value,
            email=authenticated_email,
        )
    return _anonymous(mode)


def configured_role() -> SourceManagerRole:
    return resolve_current_user().role


def source_manager_enabled() -> bool:
    """Compatibility accessor; authorization remains identity- and mode-based."""
    identity = resolve_current_user()
    return identity.role in {SourceManagerRole.SOURCE_MANAGER, SourceManagerRole.SYSTEM_ADMINISTRATOR}


def require_source_manager(
    role: SourceManagerRole | None = None,
    *,
    identity: SourceManagerIdentity | None = None,
) -> None:
    resolved = identity or (None if role is not None else resolve_current_user())
    resolved_role = resolved.role if resolved is not None else role
    if identity is None and role is not None and not _enabled("NUIC_SOURCE_MANAGER_ENABLED"):
        raise SourceManagerAccessDenied("Source Manager access is not authorized.")
    if resolved_role not in {SourceManagerRole.SOURCE_MANAGER, SourceManagerRole.SYSTEM_ADMINISTRATOR}:
        raise SourceManagerAccessDenied("Source Manager access is not authorized.")


def auth_diagnostic(identity: SourceManagerIdentity) -> dict[str, str]:
    return {
        "Environment": environment_name(),
        "Auth Mode": identity.auth_mode,
        "Local Bootstrap Enabled": "Yes" if identity.is_local_bootstrap else "No",
        "Trusted Private-App Viewer": "Yes" if identity.is_trusted_private_viewer else "No",
        "Trust Private Viewers Configured": "Yes" if _enabled("NUIC_TRUST_PRIVATE_APP_VIEWERS") else "No",
        "Source Manager Enabled": "Yes" if _enabled("SOURCE_MANAGER_ENABLED", True) else "No",
        "App Surface": app_surface(),
        "Private Access Confirmed": "Yes" if private_app_confirmed() else "No",
        "Resolved User": identity.display_name,
        "Resolved Role": identity.role.value,
        "Access Decision": "Allowed" if identity.role in {
            SourceManagerRole.SOURCE_MANAGER, SourceManagerRole.SYSTEM_ADMINISTRATOR
        } else "Denied",
    }


def capability_names(identity: SourceManagerIdentity) -> tuple[str, ...]:
    public = ("analyze_property", "ask_follow_up", "view_supporting_sources", "view_public_source_library")
    if identity.role is SourceManagerRole.VIEWER:
        return public
    if identity.role is SourceManagerRole.PUBLIC_CONTRIBUTOR:
        return public + ("create_source_submission", "retry_owned_submission_by_token", "view_submission_status_by_token")
    if identity.role is SourceManagerRole.SYSTEM_PROCESSOR:
        return ("process_submission", "validate_submission", "run_automated_tests", "publish_validated_candidate")
    return public + (
        "create_source_submission",
        "review_queue", "verification_and_testing", "view_audit_history",
        "activate_source", "deactivate_source",
    )


def auth_configuration_errors() -> tuple[str, ...]:
    """Return safe startup diagnostics without including secrets or allowlists."""
    errors: list[str] = []
    mode = auth_mode()
    if environment_name() == "production":
        if mode is AuthMode.LOCAL_BOOTSTRAP:
            errors.append("local_bootstrap is forbidden in production")
        if not administrator_contact().email:
            errors.append("NUIC_SOURCE_MANAGER_ADMIN_EMAIL is required in production")
        if _enabled("NUIC_TRUST_PRIVATE_APP_VIEWERS"):
            if app_surface() != "private_source_manager":
                errors.append("Trusted operator mode is forbidden on the public property app")
            elif not private_app_confirmed():
                errors.append("Trusted private-app operator mode requires confirmed private Streamlit access")
    return tuple(errors)
