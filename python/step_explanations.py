"""Why each step of a derivation is allowed, and what to call a whole derivation.

Steps that know their own numbers (a substitution's u, the parts of integration
by parts) carry a concrete ``why`` from the renderer in teaching_steps. Every
other step gets the sentence for its kind of step here.
"""

from __future__ import annotations

import re

WHY = {
    "step_setup": "Write down the integral to be evaluated.",
    "step_antiderivative": "An antiderivative F is a function whose derivative is the integrand: F′(x) = f(x).",
    "step_bounds": "Fundamental Theorem of Calculus: when f is continuous on the interval, "
    "∫ₐᵇ f(x) dx = F(b) − F(a).",
    "step_substitute": "Put the upper and the lower limit into F and subtract.",
    "step_simplify": "Collect like terms and simplify.",
    "step_recognized": "The value matches a known constant to 30 digits; no derivation produced it.",
    "step_giac": "Giac found this form; it was checked against the numerical value.",
    "step_rules": "One of the calculator's own rules gives this result.",
    "step_fricas": "FriCAS found this form; it was checked against the numerical value.",
    "step_substitution": "A substitution u = g(x) turns f(g(x))·g′(x) dx into f(u) du.",
    "step_transformed": "After the substitution the integral is in the new variable only.",
    "step_partial_fractions": "A proper rational function splits into simpler fractions; each one "
    "integrates to a power, a logarithm or an arctangent.",
    "step_rewrite": "An algebraic or trigonometric identity puts the integrand in a form with a "
    "known integral.",
    "step_identity": "An identity puts the integrand in a form with a known integral.",
    "step_conjugate": "Multiplying top and bottom by the conjugate clears the sum below the line.",
    "step_product_rule": "The integrand is the derivative of a product.",
    "step_keep_sign": "|A| is A or −A, on an interval where A keeps its sign.",
    "step_split_sign": "Each part has one formula without the absolute value.",
    "step_piece_value": "Fundamental Theorem of Calculus on this part.",
    "step_split_jump": "The fundamental theorem holds where the antiderivative is continuous.",
    "step_split_pole": "Both parts must have a finite value.",
    "step_diverges": "A limit that is not finite means that the integral diverges.",
    "step_back_substitute": "Replace the new variable by its expression in x.",
    "step_parts": "Integration by parts, ∫u dv = uv − ∫v du: u should become simpler when "
    "differentiated and dv should be easy to integrate.",
    "step_parts_formula": "Apply ∫u dv = uv − ∫v du with the u and v chosen above.",
    "step_linearity": "The integral of a sum is the sum of the integrals of its terms.",
    "step_constant_factor": "A constant factor can be moved outside the integral.",
    "step_rubi_binomial": "Substituting the base of the power leaves a power of the new variable.",
    "step_rubi_trig_substitution": "Keep one factor as the differential of the substitution "
    "(for example cos x dx = d(sin x)) and write the rest in the new variable.",
    "step_rubi_product_to_sum": "Product-to-sum identities, such as "
    "sin A cos B = ½[sin(A + B) + sin(A − B)], turn a product into a sum of single terms.",
    "step_rubi_trig_identity": "tan²x = sec²x − 1 (or cot²x = csc²x − 1) lowers the power.",
    "step_rubi_reduce_trig": "A reduction formula writes the power through a lower power of the "
    "same function.",
    "step_rubi_reduce_quadratic": "A reduction formula lowers the power of the quadratic in the "
    "denominator by one.",
    "step_rubi_log_substitution": "With u = ln x, dx/x becomes du.",
    "step_rubi_reduce_log": "Integration by parts with u = (ln x)ⁿ lowers the power of the "
    "logarithm by one.",
    "step_power_rule": "Power rule: ∫xⁿ dx = xⁿ⁺¹/(n + 1) for n ≠ −1.",
    "step_standard_integral": "A formula from the table of standard integrals; differentiating "
    "the right-hand side gives the integrand back.",
    "step_cycle_returns": "Integrating by parts again brings back the original integral.",
    "step_isolate_integral": "Treat the original integral as an unknown: move every copy of it "
    "to one side and solve.",
    "step_trig_substitution": "A trigonometric substitution removes the square root of a "
    "quadratic.",
    "step_piecewise": "On this part of the domain the integrand has one formula.",
    "step_combine_cases": "Put the pieces together into one antiderivative.",
    "step_piecewise_join": "Choose the constant so the antiderivative is continuous where the "
    "pieces meet.",
    "step_complete_square": "Completing the square turns the quadratic into a shifted square, "
    "which matches a standard form.",
    "step_reduce_radical": "A reduction formula lowers the power of x in ∫xⁿ/√(a + bx + cx²) dx.",
    "step_rewrite_primitive": "The two antiderivatives are the same function written differently.",
    "step_compare_primitives": "Antiderivatives with the same derivative differ by a constant on "
    "each interval.",
    "step_equivalent_primitive": "The difference is a constant, which the constant of "
    "integration absorbs.",
    "step_evaluate_limits": "An improper integral is the limit of proper integrals; both "
    "one-sided limits are finite, so it converges.",
    "step_calculated_value": "The calculated value; no derivation is available for it.",
    "step_improper_limit": "An infinite limit is defined as a limit of integrals over finite "
    "intervals.",
    "step_symmetry_check": "Replace x by −x and compare with the integrand.",
    "step_symmetry_split": "Split the interval at 0, its centre.",
    "step_symmetry_reflect": "Substitute x = −t in the left half; it becomes an integral over the "
    "right half.",
    "step_symmetry_result": "Add the two halves.",
    "step_numeric_rule": "Approximate the area by the composite Simpson rule on equal "
    "subintervals.",
    "step_numeric_value": "The sum of the parabolic pieces approximates the integral.",
    "step_numeric_error": "The difference from the exact value shows how good the "
    "approximation is.",
}

LOG_POWER = re.compile(r"log\(x\)(?:\*\*\d+)?")

# The first kind of step that names a derivation, in order of importance.
METHOD_NAMES = (
    ("step_cycle_returns", "Integration by parts twice"),
    ("step_trig_substitution", "Trigonometric substitution"),
    ("step_rubi_trig_substitution", "Substitution"),
    ("step_partial_fractions", "Partial fractions"),
    ("step_product_rule", "Product rule backwards"),
    ("step_parts", "Integration by parts"),
    ("step_rubi_reduce_log", "Integration by parts"),
    ("step_rubi_product_to_sum", "Product-to-sum identities"),
    ("step_rubi_trig_identity", "Trigonometric identities"),
    ("step_rubi_reduce_trig", "Reduction formula"),
    ("step_rubi_reduce_quadratic", "Reduction formula"),
    ("step_reduce_radical", "Reduction formula"),
    ("step_complete_square", "Completing the square"),
    ("step_substitution", "Substitution"),
    ("step_rubi_binomial", "Substitution"),
    ("step_rubi_log_substitution", "Substitution"),
    ("step_symmetry_check", "Symmetry"),
    ("step_numeric_rule", "Numerical approximation"),
    ("step_split_sign", "Splitting at the sign changes"),
    ("step_piecewise", "Splitting the domain"),
    ("step_conjugate", "Multiplying by the conjugate"),
    ("step_identity", "Rewriting the integrand"),
    ("step_rewrite", "Rewriting the integrand"),
)


def explain_steps(steps: list[dict]) -> list[dict]:
    """The steps, each with a ``why`` sentence (its own, or the one for its kind)."""
    explained = []
    for step in steps:
        item = dict(step)
        if not item.get("why") and item.get("key") in WHY:
            item["why"] = WHY[item["key"]]
        explained.append(item)
    return explained


def method_label(steps: list[dict]) -> str:
    """A short name for a derivation, such as "Substitution u = sin(x)"."""
    keys = [step.get("key") for step in steps]
    for key, name in METHOD_NAMES:
        if key in keys:
            if name in ("Substitution", "Integration by parts") and key in (
                "step_substitution",
                "step_rubi_binomial",
                "step_rubi_log_substitution",
                "step_rubi_trig_substitution",
                "step_parts",
            ):
                text = str(steps[keys.index(key)].get("text", "")).split(",")[0].strip()
                text = text.replace("**", "^").replace("*", "·").replace("_", "")
                if text and len(text) <= 40:
                    return f"{name}, {text}"
            if key == "step_rubi_reduce_log":
                # By parts with the power of the logarithm as u, though the step skips it.
                power = LOG_POWER.search(str(steps[keys.index(key)].get("text", "")))
                if power:
                    return f"{name}, u = {power[0].replace('**', '^')}"
            return name
    return "Direct integration"


__all__ = ["WHY", "explain_steps", "method_label"]
