"""Unit tests for backend.testing.java_runner."""

from backend.testing.java_runner import WORKSPACE_TEMP_DIR, extract_class_name, run_java

VALID_LOAN_JAVA = """
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.Scanner;

public class LoanCalculator {
    public static void main(String[] args) {
        Scanner sc = new Scanner(System.in);
        double principalRaw = Double.parseDouble(sc.nextLine().trim());
        double rateRaw = Double.parseDouble(sc.nextLine().trim());
        int months = Integer.parseInt(sc.nextLine().trim());

        double principal = principalRaw / 100.0;
        double annualRate = rateRaw / 100.0;

        double monthly;
        if (annualRate == 0.0) {
            monthly = principal / months;
        } else {
            double r = (annualRate / 100.0) / 12.0;
            double factor = Math.pow(1.0 + r, months);
            monthly = principal * (r * factor) / (factor - 1.0);
        }

        BigDecimal m = BigDecimal.valueOf(monthly).setScale(2, RoundingMode.HALF_UP);
        BigDecimal total = m.multiply(BigDecimal.valueOf(months)).setScale(2, RoundingMode.HALF_UP);
        BigDecimal interest = total.subtract(BigDecimal.valueOf(principal)).setScale(2, RoundingMode.HALF_UP);

        System.out.println("MONTHLY PAYMENT: " + m.toPlainString());
        System.out.println("TOTAL PAYMENT: " + total.toPlainString());
        System.out.println("TOTAL INTEREST: " + interest.toPlainString());
    }
}
"""


def test_extract_class_name():
    assert extract_class_name("public class MyApp {}") == "MyApp"
    assert extract_class_name("class HelperApp {}") == "HelperApp"
    assert extract_class_name("// no class here") == "Main"


def test_run_java_valid_program():
    result = run_java(
        java_source=VALID_LOAN_JAVA,
        stdin_data="001000000\n00500\n0012\n",
    )
    assert result.success is True, f"Java run failed: {result.error}"
    assert result.class_name == "LoanCalculator"
    assert result.stage == "run"
    assert result.returncode == 0
    assert "MONTHLY PAYMENT: 856.07" in result.stdout
    assert "TOTAL PAYMENT: 10272.84" in result.stdout
    assert "TOTAL INTEREST: 272.84" in result.stdout


def test_run_java_compile_error():
    bad_java = """
    public class BrokenCode {
        public static void main(String[] args) {
            int x = "not an int";
        }
    }
    """
    result = run_java(java_source=bad_java)
    assert result.success is False
    assert result.stage == "compile"
    assert result.returncode != 0
    assert result.error is not None


def test_run_java_runtime_error():
    crash_java = """
    public class CrashCode {
        public static void main(String[] args) {
            throw new IllegalStateException("boom");
        }
    }
    """
    result = run_java(java_source=crash_java)
    assert result.success is False
    assert result.stage == "run"
    assert result.returncode != 0
    assert "boom" in result.stderr


def test_workspace_temp_cleaned_up():
    result = run_java(java_source=VALID_LOAN_JAVA, stdin_data="001000000\n00500\n0012\n")
    assert result.success is True
    if WORKSPACE_TEMP_DIR.exists():
        leftover = list(WORKSPACE_TEMP_DIR.glob("java_*"))
        assert leftover == []
