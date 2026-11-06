import pytest
from ledger.account import Account
from ledger.interest import compute_simple_interest, compute_compound_interest


class TestAccountBasics:
    """Pruebas de inicialización, redondeo base y reglas de depósito (Mata M01)."""

    def test_account_initialization_variants(self):
        acc_zero = Account()
        assert acc_zero.balance == 0.0

        acc_pos = Account(250.556)
        assert acc_pos.balance == 250.56

        acc_neg = Account(-19.994)
        assert acc_neg.balance == -19.99

    def test_deposit_valid_and_rounding(self):
        acc = Account(100.0)
        assert acc.deposit(0.01) == 100.01
        assert acc.deposit(25.126) == 125.14
        assert acc.balance == 125.14

    def test_deposit_boundary_zero_and_negative_raises(self):
        acc = Account(40.0)
        with pytest.raises(ValueError):
            acc.deposit(0.0)
        assert acc.balance == 40.0

        with pytest.raises(ValueError):
            acc.deposit(-0.01)
        assert acc.balance == 40.0


class TestOverdraftRules:
    """Pruebas quirúrgicas sobre retiros, comisiones y límites (Mata M02 a M10)."""

    def test_withdraw_zero_and_negative_rejected(self):
        acc = Account(20.0)
        with pytest.raises(ValueError):
            acc.withdraw(0.0)
        assert acc.balance == 20.0

        with pytest.raises(ValueError):
            acc.withdraw(-5.0)
        assert acc.balance == 20.0

    def test_withdraw_to_exact_zero_incurs_no_fee(self):
        acc = Account(75.25)
        result = acc.withdraw(75.25)
        assert result == 0.0
        assert acc.balance == 0.0

    def test_withdraw_starting_from_exact_zero_charges_fee(self):
        acc = Account(0.0)
        result = acc.withdraw(0.01)
        assert result == -35.01
        assert acc.balance == -35.01

    def test_withdraw_crossing_from_positive_to_negative(self):
        acc = Account(5.00)
        result = acc.withdraw(5.01)
        assert result == -35.01
        assert acc.balance == -35.01

    def test_subsequent_withdrawals_when_already_negative_skip_fee(self):
        acc = Account(-0.01)
        assert acc.withdraw(9.99) == -10.00
        assert acc.withdraw(90.00) == -100.00
        assert acc.balance == -100.00

    def test_fee_deducted_prior_to_overdraft_limit_check_at_exact_limit(self):
        acc = Account(0.0)
        result = acc.withdraw(65.00)
        assert result == -100.00
        assert acc.balance == -100.00

    def test_fee_deducted_prior_to_overdraft_limit_check_exceeded_by_one_cent(self):
        acc = Account(0.0)
        with pytest.raises(ValueError):
            acc.withdraw(65.01)
        assert acc.balance == 0.0

    def test_overdraft_limit_when_already_negative(self):
        acc = Account(-80.00)
        with pytest.raises(ValueError):
            acc.withdraw(20.01)
        assert acc.balance == -80.00

        assert acc.withdraw(20.00) == -100.00


class TestTierBonuses:
    """Pruebas de escalones de bonificación en 1000.0 y 10000.0 (Mata M11 a M14)."""

    def test_tier_below_1000_gets_zero(self):
        acc_neg = Account(-10.0)
        assert acc_neg.apply_tier_bonus() == 0.0
        assert acc_neg.balance == -10.0

        acc_edge = Account(999.99)
        assert acc_edge.apply_tier_bonus() == 0.0
        assert acc_edge.balance == 999.99

    def test_tier_1000_exact_and_mid_range(self):
        acc_exact = Account(1000.00)
        assert acc_exact.apply_tier_bonus() == 10.00
        assert acc_exact.balance == 1010.00

        acc_upper_edge = Account(9999.99)
        assert acc_upper_edge.apply_tier_bonus() == 100.00
        assert acc_upper_edge.balance == 10099.99

    def test_tier_10000_exact_and_rounding(self):
        acc_exact = Account(10000.00)
        assert acc_exact.apply_tier_bonus() == 200.00
        assert acc_exact.balance == 10200.00

        acc_frac = Account(12345.67)
        assert acc_frac.apply_tier_bonus() == 246.91
        assert acc_frac.balance == 12592.58


class TestInterestCalculations:
    """Pruebas de interés simple y compuesto con precisión IEEE 754 (Mata M15 a M20)."""

    def test_simple_interest_precision_and_365_day_base(self):
        assert compute_simple_interest(10000.0, 7.3, 50) == 100.00
        assert compute_simple_interest(1234.56, 5.5, 73) == 13.58

    def test_simple_interest_zero_inputs_and_validation(self):
        assert compute_simple_interest(5000.0, 4.0, 0) == 0.0
        assert compute_simple_interest(0.0, 4.0, 365) == 0.0
        assert compute_simple_interest(5000.0, 0.0, 365) == 0.0

        with pytest.raises(ValueError):
            compute_simple_interest(-0.01, 5.0, 30)
        with pytest.raises(ValueError):
            compute_simple_interest(100.0, -0.01, 30)
        with pytest.raises(ValueError):
            compute_simple_interest(100.0, 5.0, -1)

    def test_compound_interest_default_and_custom_periods(self):
        earned_m, total_m = compute_compound_interest(10000.0, 12.0, 365)
        assert earned_m == 1268.25
        assert total_m == 11268.25

        earned_d, total_d = compute_compound_interest(10000.0, 12.0, 365, 365)
        assert earned_d == 1274.75
        assert total_d == 11274.75

    def test_compound_interest_earned_rounding_rule(self):
        earned, total = compute_compound_interest(5432.10, 8.75, 45, 12)
        assert earned == 58.7
        assert total == 5490.8

    def test_compound_interest_zero_and_invalid_inputs(self):
        assert compute_compound_interest(2500.0, 6.0, 0) == (0.0, 2500.0)
        assert compute_compound_interest(0.0, 6.0, 180) == (0.0, 0.0)

        with pytest.raises(ValueError):
            compute_compound_interest(1000.0, 5.0, 30, 0)
        with pytest.raises(ValueError):
            compute_compound_interest(1000.0, 5.0, -1, 12)
