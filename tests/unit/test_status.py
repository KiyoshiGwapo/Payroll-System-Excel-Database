import pytest

from payroll.domain.status import InvalidTransition, Status, check_transition


@pytest.mark.parametrize("old,new", [
    (Status.DRAFT, Status.REVIEWED),
    (Status.REVIEWED, Status.DRAFT),
    (Status.REVIEWED, Status.FINALIZED),
    (Status.FINALIZED, Status.ADJUSTED),
    (Status.ADJUSTED, Status.ADJUSTED),
])
def test_legal_transitions_pass(old, new):
    check_transition(old, new)


@pytest.mark.parametrize("old,new", [
    (Status.DRAFT, Status.FINALIZED),
    (Status.DRAFT, Status.ADJUSTED),
    (Status.FINALIZED, Status.DRAFT),
    (Status.FINALIZED, Status.REVIEWED),
    (Status.FINALIZED, Status.FINALIZED),
    (Status.ADJUSTED, Status.DRAFT),
    (Status.ADJUSTED, Status.FINALIZED),
    (Status.REVIEWED, Status.ADJUSTED),
])
def test_illegal_transitions_raise(old, new):
    with pytest.raises(InvalidTransition):
        check_transition(old, new)


def test_status_is_a_string_enum():
    assert Status("DRAFT") is Status.DRAFT
    assert Status.DRAFT == "DRAFT"
