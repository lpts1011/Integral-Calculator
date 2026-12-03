"""English interface text. Every key here must also exist in zh_cn.py."""

LANGUAGE = "English"

INSTRUCTIONS = [
    "Common mathematical functions and constants:",
    "log10(x) - Common logarithm (base 10), e.g., log10(100)",
    "ln(x) / log(x) - Natural logarithm (base e), e.g., ln(2)",
    "pi - Pi, input: pi",
    "sin(x), cos(x), tan(x), sec(x), csc(x), cot(x)",
    "asin(x) or arcsin(x), acos(x), atan(x) - Inverse trigonometric functions",
    "sqrt(x) - Square root, e.g., sqrt(4)",
    "exp(x) or e^x - Exponential function, e.g., exp(1) = e^1",
    "Infinity:",
    "Positive infinity - inf",
    "Negative infinity - -inf",
    "",
]

UI = {
    # Main window
    "title": "Integral Calculator",
    "usage": "Usage Instructions",
    "examples": "Examples",
    "use_example": "Use Example",
    "math_keyboard": "Math Keyboard",
    "show_steps": "Show Steps",
    "math_tools": "Math Tools",
    "copy": "Copy",
    "language": "Language:",
    "theme": "Theme:",
    "history": "History",
    "history_tip": "Click a row to fill in the calculator; double-click to calculate it again.",
    # Calculator screen
    "upper": "Upper limit:",
    "lower": "Lower limit:",
    "func": "Enter target function:",
    "parameters": "Parameters:",
    "calculate": "Calculate",
    "reset": "Reset",
    "more_options": "More options",
    "method": "Method:",
    "method_auto": "Auto (exact when possible)",
    "compare_methods": "Compare Methods",
    "comparison_title": "Numerical Method Comparison",
    "comparison_columns": ("Method", "Result", "Estimate / SE", "Actual error", "Median time", "Evaluations", "Status"),
    "cancel_calculation": "Cancel calculation",
    "error": "Error",
    "info": "Info",
    "already_running": "A calculation is already running.",
    "integration_error": "Error in integration: ",
    "comparison_error": "Error in method comparison: ",
    "theme_light": "Light",
    "theme_dark": "Dark",
    "history_definite": "Definite",
    "history_indefinite": "Indefinite",
    "history_improper": "Improper",
    "history_numerical": "Numerical",
    "history_comparison": "Comparison",
    "fastest": "fastest",
    # Graph
    "graph_title": "Function Graph",
    "positive_area": "Positive area",
    "negative_area": "Negative area",
    "zeros": "Zeros",
    # Area animation
    "animation_show": "▶ Show Animation",
    "animation_stop": "■ Stop",
    "animation_replay": "↻ Replay",
    "animation_running": "Area so far: {}",
    "animation_total": "Total: {}",
    "animation_total_hint": "This total is the value of the integral",
    "animation_adding": "Curve above the x-axis: adding",
    "animation_subtracting": "Curve below the x-axis: subtracting",
    "animation_reverse_adding": "Right to left, curve below the x-axis: adding",
    "animation_reverse_subtracting": "Right to left, curve above the x-axis: subtracting",
    "animation_mouse_range": "From x = {} to x = {}",
    "animation_mouse_tip": "Move the mouse over the graph to move the line",
    "animation_speed": "Speed:",
    "animation_speed_tip": "Animation speed, from 0.2× to 10×",
    # Result panel
    "exact_result": "Exact Result",
    "integral_result": "Integral Result",
    "total_time": "Total Time",
    "integration_steps": "Integration Steps",
    "no_result": "Run a calculation to see the result.",
    "exact_too_complex": "The exact form is too complex to read; the numerical value is shown below.",
    "not_available": "Not available",
    "divergent": "Divergent integral",
    "comparison_complete": "Method comparison complete",
    "steps_empty": "Calculate an integral, and its steps appear here.",
    "steps_loading": "Building symbolic steps...",
    "steps_unavailable": "Detailed symbolic steps are not available for this result.",
    "fundamental_theorem": "Apply the Fundamental Theorem of Calculus.",
    "step_setup": "Set up the integral",
    "step_antiderivative": "Find an antiderivative",
    "step_bounds": "Apply the bounds",
    "step_substitute": "Substitute and evaluate",
    "step_simplify": "Simplify the result",
    "step_verify": "Differentiate to verify",
    "step_improper_limit": "Rewrite as a limit",
}

# Math Tools phrases are written in English in qt_math_tools.py and translated by lookup.
TOOL_TEXT = {}

# Messages (errors, hints and Show Steps lines) are written in English where they
# are raised and translated by matching these templates; {} stands for any text.
MESSAGE_TEXT = {}
