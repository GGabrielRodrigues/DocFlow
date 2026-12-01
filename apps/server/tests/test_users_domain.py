import pytest

from docflow.domain.users import (
    LastAdministratorError,
    NewUser,
    Permission,
    Role,
    UserStatus,
    UserValidationError,
    ensure_institution_keeps_admin,
    has_permission,
)


def test_admin_has_every_permission() -> None:
    assert all(has_permission(Role.ADMIN, permission) for permission in Permission)


def test_employee_cannot_manage_users_templates_or_audit() -> None:
    assert not has_permission(Role.EMPLOYEE, Permission.MANAGE_USERS)
    assert not has_permission(Role.EMPLOYEE, Permission.MANAGE_TEMPLATES)
    assert not has_permission(Role.EMPLOYEE, Permission.VIEW_AUDIT)
    assert not has_permission(Role.EMPLOYEE, Permission.MANAGE_INSTITUTION)


def test_employee_can_work_with_media_and_documents() -> None:
    assert has_permission(Role.EMPLOYEE, Permission.UPLOAD_MEDIA)
    assert has_permission(Role.EMPLOYEE, Permission.GENERATE_DOCUMENTS)
    assert has_permission(Role.EMPLOYEE, Permission.VALIDATE_OWN_DOCUMENTS)


def test_unknown_role_has_no_permission() -> None:
    assert not has_permission("GUEST", Permission.UPLOAD_MEDIA)


def test_role_parsing_is_case_insensitive() -> None:
    assert Role.parse("admin") is Role.ADMIN
    assert Role.parse(" Employee ") is Role.EMPLOYEE
    with pytest.raises(UserValidationError):
        Role.parse("ROOT")


def test_status_parsing_rejects_unknown_values() -> None:
    assert UserStatus.parse("inactive") is UserStatus.INACTIVE
    with pytest.raises(UserValidationError):
        UserStatus.parse("DELETED")


def test_new_user_normalizes_and_validates_fields() -> None:
    user = NewUser.create(name="  Maria  ", email=" Maria@Escola.ORG ", role="employee")

    assert user.name == "Maria"
    assert user.email == "maria@escola.org"
    assert user.role is Role.EMPLOYEE
    assert user.status is UserStatus.ACTIVE


@pytest.mark.parametrize(
    ("name", "email"),
    [("", "a@b.org"), ("   ", "a@b.org"), ("Ana", "sem-arroba"), ("Ana", "a@b")],
)
def test_new_user_rejects_invalid_data(name: str, email: str) -> None:
    with pytest.raises(UserValidationError):
        NewUser.create(name=name, email=email, role="EMPLOYEE")


def test_cannot_inactivate_the_last_active_admin() -> None:
    with pytest.raises(LastAdministratorError):
        ensure_institution_keeps_admin(
            current_role=Role.ADMIN,
            current_status=UserStatus.ACTIVE,
            new_role=Role.ADMIN,
            new_status=UserStatus.INACTIVE,
            active_admin_count=1,
        )


def test_cannot_demote_the_last_active_admin() -> None:
    with pytest.raises(LastAdministratorError):
        ensure_institution_keeps_admin(
            current_role=Role.ADMIN,
            current_status=UserStatus.ACTIVE,
            new_role=Role.EMPLOYEE,
            new_status=UserStatus.ACTIVE,
            active_admin_count=1,
        )


def test_can_inactivate_admin_when_another_active_admin_exists() -> None:
    ensure_institution_keeps_admin(
        current_role=Role.ADMIN,
        current_status=UserStatus.ACTIVE,
        new_role=Role.ADMIN,
        new_status=UserStatus.INACTIVE,
        active_admin_count=2,
    )


def test_changes_to_employees_or_inactive_admins_are_not_restricted() -> None:
    ensure_institution_keeps_admin(
        current_role=Role.EMPLOYEE,
        current_status=UserStatus.ACTIVE,
        new_role=Role.EMPLOYEE,
        new_status=UserStatus.INACTIVE,
        active_admin_count=1,
    )
    ensure_institution_keeps_admin(
        current_role=Role.ADMIN,
        current_status=UserStatus.INACTIVE,
        new_role=Role.EMPLOYEE,
        new_status=UserStatus.INACTIVE,
        active_admin_count=1,
    )
