from datetime import date
from urllib.parse import parse_qs, urlparse

import pytest
from django.urls import reverse

from accounts.models import Profile
from conftest import User, make_user

URL = reverse("employees:list")


def add_employee(
    supervisor,
    username,
    first,
    last,
    *,
    job_title="Analyst",
    department="",
    hire_date=None,
    active=True,
):
    user = make_user(
        username,
        Profile.Role.EMPLOYEE,
        supervisor=supervisor,
        first_name=first,
        last_name=last,
    )
    Profile.objects.filter(user=user).update(
        job_title=job_title, department=department, hire_date=hire_date
    )
    if not active:
        User.objects.filter(pk=user.pk).update(is_active=False)
    return user


@pytest.fixture
def team(supervisor, other_supervisor):
    """A small team for sup-alpha, plus one person on sup-beta's team."""
    add_employee(
        supervisor,
        "jellis",
        "Jordan",
        "Ellis",
        job_title="Support Specialist",
        department="Support",
        hire_date=date(2023, 1, 9),
    )
    add_employee(
        supervisor,
        "cbrooks",
        "Casey",
        "Brooks",
        job_title="Senior Support Specialist",
        department="Support",
        hire_date=date(2021, 6, 14),
    )
    add_employee(
        supervisor,
        "tnguyen",
        "Taylor",
        "Nguyen",
        job_title="Knowledge Base Editor",
        department="Content",
        hire_date=None,
    )
    add_employee(
        supervisor,
        "gone",
        "Gale",
        "Former",
        job_title="Support Specialist",
        department="Support",
        hire_date=date(2019, 2, 1),
        active=False,
    )
    add_employee(
        other_supervisor,
        "rokafor",
        "Riley",
        "Okafor",
        job_title="Support Specialist",
        department="Operations",
    )


def names(response):
    return [e.get_full_name() for e in response.context["employees"]]


@pytest.mark.django_db
def test_directory_lists_only_my_active_employees_by_name(client, supervisor, team):
    client.force_login(supervisor)

    response = client.get(URL)

    assert response.status_code == 200
    assert names(response) == ["Casey Brooks", "Jordan Ellis", "Taylor Nguyen"]


@pytest.mark.django_db
def test_employee_cannot_open_directory(client, employee):
    client.force_login(employee)

    response = client.get(URL)

    assert response.status_code == 403
    assert "Only supervisors can do this." in response.text
    assert "contact an administrator" in response.text


@pytest.mark.django_db
def test_anonymous_user_is_sent_to_login(client):
    response = client.get(URL)

    assert response.status_code == 302
    assert response.url.startswith(reverse("accounts:login"))


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("q", "expected"),
    [
        ("ellis", ["Jordan Ellis"]),  # last name, case-insensitive
        ("Jordan Ellis", ["Jordan Ellis"]),  # full name
        ("E-cbrooks", ["Casey Brooks"]),  # employee ID
        ("knowledge", ["Taylor Nguyen"]),  # job title
        ("support specialist", ["Casey Brooks", "Jordan Ellis"]),
        ("riley", []),  # another supervisor's employee is never found
        ("nobody-matches", []),
    ],
)
def test_search_by_name_employee_id_or_job_title(client, supervisor, team, q, expected):
    client.force_login(supervisor)

    assert names(client.get(URL, {"q": q})) == expected


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("sort", "expected"),
    [
        ("name", ["Casey Brooks", "Jordan Ellis", "Taylor Nguyen"]),
        ("-name", ["Taylor Nguyen", "Jordan Ellis", "Casey Brooks"]),
        # Unknown hire dates always sort last.
        ("hire_date", ["Casey Brooks", "Jordan Ellis", "Taylor Nguyen"]),
        ("-hire_date", ["Jordan Ellis", "Casey Brooks", "Taylor Nguyen"]),
        ("bogus", ["Casey Brooks", "Jordan Ellis", "Taylor Nguyen"]),
    ],
)
def test_sort_by_name_or_hire_date(client, supervisor, team, sort, expected):
    client.force_login(supervisor)

    assert names(client.get(URL, {"sort": sort})) == expected


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"department": "Content"}, ["Taylor Nguyen"]),
        ({"department": "Operations"}, []),  # another team's department
        ({"status": "inactive"}, ["Gale Former"]),
        (
            {"status": "all"},
            ["Casey Brooks", "Jordan Ellis", "Gale Former", "Taylor Nguyen"],
        ),
        (
            {"status": "all", "department": "Support"},
            ["Casey Brooks", "Jordan Ellis", "Gale Former"],
        ),
    ],
)
def test_filter_by_department_and_status(client, supervisor, team, params, expected):
    client.force_login(supervisor)

    assert names(client.get(URL, params)) == expected


@pytest.mark.django_db
def test_department_choices_come_only_from_my_team(client, supervisor, team):
    client.force_login(supervisor)

    response = client.get(URL)

    assert response.context["departments"] == ["Content", "Support"]


@pytest.mark.django_db
def test_inactive_employee_profile_is_reachable_from_inactive_filter(
    client, supervisor, team
):
    client.force_login(supervisor)
    former = User.objects.get(username="gone")

    response = client.get(URL, {"status": "inactive"})

    detail_url = reverse("employees:detail", args=[former.pk])
    assert detail_url in response.text
    assert client.get(detail_url).status_code == 200


@pytest.fixture
def big_team(supervisor):
    # 30 people: Employee 01 ... Employee 30, sorted by last name.
    for n in range(1, 31):
        add_employee(
            supervisor, f"emp{n:02}", "Team", f"Member {n:02}", department="Support"
        )


@pytest.mark.django_db
def test_directory_pages_at_25(client, supervisor, big_team):
    client.force_login(supervisor)

    first = client.get(URL)
    second = client.get(URL, {"page": 2})

    assert len(first.context["employees"]) == 25
    assert first.context["paginator"].count == 30
    assert names(second) == [f"Team Member {n}" for n in range(26, 31)]


@pytest.mark.django_db
@pytest.mark.parametrize("page", ["99", "abc", "0"])
def test_bad_page_numbers_show_a_valid_page(client, supervisor, big_team, page):
    client.force_login(supervisor)

    response = client.get(URL, {"page": page})

    assert response.status_code == 200
    assert response.context["employees"]


def link_params(response, text):
    """Query parameters of the first link whose text contains ``text``."""
    import re

    for href, label in re.findall(r'href="([^"]*)"[^>]*>\s*([^<]*)', response.text):
        if text in label:
            return parse_qs(urlparse(href.replace("&amp;", "&")).query)
    raise AssertionError(f"no link labelled {text!r}")


@pytest.mark.django_db
def test_pagination_links_keep_search_sort_and_filters(client, supervisor, big_team):
    client.force_login(supervisor)
    params = {"q": "member", "sort": "-name", "department": "Support", "status": "all"}

    first = client.get(URL, params)
    next_params = link_params(first, "Next")
    second = client.get(URL, {k: v[0] for k, v in next_params.items()})
    previous_params = link_params(second, "Previous")

    expected = {k: [v] for k, v in params.items()}
    assert next_params == {**expected, "page": ["2"]}
    assert previous_params == {**expected, "page": ["1"]}
    assert names(second)[0] == "Team Member 05"  # still sorted Z–A


@pytest.mark.django_db
def test_sort_links_keep_filters_and_return_to_first_page(client, supervisor, big_team):
    client.force_login(supervisor)

    response = client.get(URL, {"q": "member", "status": "all", "page": 2})
    params = link_params(response, "Hire date")

    assert params == {"q": ["member"], "status": ["all"], "sort": ["hire_date"]}
