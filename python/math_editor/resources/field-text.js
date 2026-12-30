// Text such as sin(1/x)/x as a formula for a field, and what a field says as text.
//
// For the app, the website and Canvas. MathLive has converters of its own, but it takes
// 1/sqrt(x) for 1/s times q, r and t, shows sin(x)/x as the sine of a fraction, and reads
// the sine of a fraction as sin(x)/x.
(() => {
  "use strict";

  const TOKEN = /\s*(?:(\d+\.?\d*(?:[eE][-+]?\d+)?|\.\d+)|([A-Za-z]+(?:_\w+)?)|(\*\*|<=|>=|==|[-+*/^(),<>=|]))/y;
  const SIGNS = {"<=": "\\le ", ">=": "\\ge ", "==": "=", "<": "<", ">": ">", "=": "="};
  const OWN = new Set("sin cos tan sec csc cot sinh cosh tanh coth ln log min max arcsin arccos arctan".split(" "));
  const NAMED = new Set(("asin acos atan asec acsc acot asinh acosh atanh acoth sech csch "
    + "sign floor ceil mod erf erfc").split(" "));
  const WORDS = {pi: "\\pi ", inf: "\\infty ", oo: "\\infty ", E: "e", True: "\\operatorname{True}"};
  const GREEK = new Set(("alpha beta gamma delta epsilon zeta eta theta kappa lambda mu nu xi rho "
    + "sigma tau phi chi psi omega").split(" "));

  // How tightly a piece holds together, from loose to tight.
  const [SUM, PRODUCT, POWER, ONE] = [1, 2, 3, 4];

  const bracket = (latex) => `\\left(${latex}\\right)`;
  const within = (piece, level) => (piece.level < level ? bracket(piece.latex) : piece.latex);

  function tokens(text) {
    const found = [];
    TOKEN.lastIndex = 0;
    const end = text.trimEnd().length;
    while (TOKEN.lastIndex < end) {
      const match = TOKEN.exec(text);
      if (!match) throw new SyntaxError(text);
      const [, number, word, sign] = match;
      found.push({number, word, sign: sign === "**" ? "^" : sign});
    }
    return found;
  }

  // A name as LaTeX: alpha, a_12.
  function nameLatex(name) {
    const [letter, index] = name.split("_");
    return `${letter.length > 1 ? "\\" : ""}${letter}${index ? `_{${index}}` : ""}`;
  }

  class Parser {
    constructor(text) {
      this.tokens = tokens(text);
      this.at = 0;
    }

    get next() {
      return this.tokens[this.at] ?? {};
    }

    take(...signs) {
      const {sign} = this.next;
      if (!signs.includes(sign)) return "";
      this.at += 1;
      return sign;
    }

    need(sign) {
      if (!this.take(sign)) throw new SyntaxError(sign);
    }

    condition() {
      let left = this.sum();
      for (let sign; (sign = this.take(...Object.keys(SIGNS)));) {
        left = {latex: left.latex + SIGNS[sign] + this.sum().latex, level: 0};
      }
      return left;
    }

    sum() {
      let left = this.product();
      for (let sign; (sign = this.take("+", "-"));) {
        const right = this.product();
        left = {latex: left.latex + sign + within(right, right.signed ? ONE : PRODUCT), level: SUM};
      }
      return left;
    }

    product() {
      const minus = this.take("-", "+");
      if (minus) {
        const {latex, level} = this.product();
        return {latex: `${minus === "-" ? "-" : ""}${level < PRODUCT ? bracket(latex) : latex}`, level: PRODUCT, signed: true};
      }
      let left = this.power();
      for (;;) {
        if (this.take("/")) {
          const right = this.factor();
          left = {latex: `\\frac{${left.latex}}{${right.latex}}`, level: PRODUCT, fraction: true};
        } else if (this.take("*") || this.starts()) {
          const right = this.factor();
          // 2x, but 2·3 and x·y.
          const close = left.number && !/^[\d.\\-]/.test(right.latex);
          left = {
            latex: `${within(left, PRODUCT)}${close ? "" : "\\cdot "}${within(right, right.signed ? ONE : PRODUCT)}`,
            level: PRODUCT};
        } else return left;
      }
    }

    // After * or /, where a sign may stand: 2*-x.
    factor() {
      const minus = this.take("-", "+");
      if (!minus) return this.power();
      const right = this.factor();
      return minus === "+" ? right : {latex: `-${within(right, PRODUCT)}`, level: PRODUCT, signed: true};
    }

    // Something that is multiplied without a sign, as in 2x or (x+1)(x-1).
    starts() {
      const {number, word, sign} = this.next;
      return Boolean(number || word || sign === "(");
    }

    power() {
      const base = this.one();
      if (!this.take("^")) return base;
      return {latex: `${within(base, ONE)}^{${this.exponent().latex}}`, level: POWER};
    }

    exponent() {
      if (this.take("-")) return {latex: `-${within(this.exponent(), PRODUCT)}`, level: PRODUCT};
      return this.power();
    }

    one() {
      const {number, word} = this.next;
      if (this.take("(")) {
        const inside = this.condition();
        this.need(")");
        // The bracket comes back wherever it is needed.
        return {...inside, number: false};
      }
      if (this.take("|")) {
        const {latex} = this.condition();
        this.need("|");
        return {latex: `\\left|${latex}\\right|`, level: ONE};
      }
      if (number) {
        this.at += 1;
        const [value, exponent] = number.split(/e/i);
        return exponent ? {latex: `${value}\\cdot 10^{${Number(exponent)}}`, level: PRODUCT}
          : {latex: value, level: ONE, number: true};
      }
      if (!word) throw new SyntaxError("end");
      if (word === "Piecewise") return this.pieces();
      this.at += 1;
      if (this.next.sign === "(" && (word.length === 1 ? !/[xyet]/.test(word) : !GREEK.has(word) || word === "gamma" || word === "zeta")
        && !(word in WORDS)) return this.call(word);
      if (word in WORDS) return {latex: WORDS[word], level: ONE};
      if (/^[A-Za-z](_\w+)?$/.test(word) || GREEK.has(word.split("_")[0])) {
        return {latex: `${nameLatex(word)}${word.length > 1 && !word.includes("_") ? " " : ""}`, level: ONE};
      }
      throw new SyntaxError(word);
    }

    call(name) {
      this.need("(");
      const inside = [];
      do inside.push(this.condition().latex); while (this.take(","));
      this.need(")");
      const [first] = inside;
      if (inside.length === 1) {
        if (name === "sqrt") return {latex: `\\sqrt{${first}}`, level: ONE};
        if (name === "cbrt") return {latex: `\\sqrt[3]{${first}}`, level: ONE};
        if (name === "exp") return {latex: `e^{${first}}`, level: POWER};
        if (name === "abs" || name === "Abs") return {latex: `\\left|${first}\\right|`, level: ONE};
      }
      const all = bracket(inside.join(","));
      if (OWN.has(name)) return {latex: `\\${name}${all}`, level: ONE};
      if (name === "zeta") return {latex: `\\zeta${all}`, level: ONE};
      if (name === "gamma") return {latex: `\\Gamma${all}`, level: ONE};
      if (NAMED.has(name)) return {latex: `\\operatorname{${name}}${all}`, level: ONE};
      if (/^[A-Za-z](_\w+)?$/.test(name)) return {latex: `${nameLatex(name)}${all}`, level: ONE};
      throw new SyntaxError(name);
    }

    // Piecewise((x, x<1), (1, True)): its parts are pairs.
    pieces() {
      this.at += 1;
      this.need("(");
      const pairs = [];
      do {
        this.need("(");
        const value = this.condition().latex;
        this.need(",");
        pairs.push(bracket(`${value},${this.condition().latex}`));
        this.need(")");
      } while (this.take(","));
      this.need(")");
      return {latex: `\\operatorname{Piecewise}${bracket(pairs.join(","))}`, level: ONE};
    }
  }

  // LaTeX for the text; `other` turns what this cannot read into LaTeX.
  function show(text, other = (part) => window.MathLive.convertAsciiMathToLatex(part)) {
    if (!text?.trim()) return "";
    try {
      const parser = new Parser(text);
      const parts = [];
      // Several, as in a=2, b=3.
      do parts.push(parser.condition().latex.trim()); while (parser.take(","));
      if (parser.at < parser.tokens.length) throw new SyntaxError(text);
      return parts.join(",");
    } catch (error) {
      if (!(error instanceof SyntaxError)) throw error;
      return other(text.replace(/\binf\b/g, "oo"));
    }
  }

  const FUNCTIONS = ("arcsin arccos arctan arcsec arccsc arccot arsinh arcosh artanh asinh acosh atanh "
    + "acoth asin acos atan asec acsc acot sinh cosh tanh coth sech csch sin cos tan sec csc cot "
    + "ln log exp max min sign erf erfc gamma Gamma floor ceil").split(" ");
  const NAME = `(?:\\\\operatorname\\{(?:\\\\mathrm\\{)?[A-Za-z]+\\}{1,2}|\\\\?(?<![A-Za-z])(?:${FUNCTIONS.join("|")}))`;
  const INDEX = String.raw`(?:[_^](?:\{[^{}]*\}|[^\\{}]))*`;
  // A function without its argument at the end of a text.
  const FUNCTION_AT_END = new RegExp(`${NAME}${INDEX}\\s*$`);

  // The end of the group or of the single sign that starts at `at`.
  function groupEnd(latex, at) {
    if (latex[at] === "\\") return at + (/^\\(?:[A-Za-z]+|.)/.exec(latex.slice(at))?.[0].length ?? 1);
    if (latex[at] !== "{") return at + 1;
    let depth = 0;
    for (let i = at; i < latex.length; i += 1) {
      if (latex[i] === "\\") i += 1;
      else if (latex[i] === "{") depth += 1;
      else if (latex[i] === "}" && (depth -= 1) === 0) return i + 1;
    }
    return -1;
  }

  // Calls `change` with what stands around each fraction, the innermost ones first.
  function eachFraction(latex, change) {
    let at = latex.length;
    while ((at = latex.lastIndexOf("\\frac", at - 1)) >= 0) {
      const first = at + 5 + /^\s*/.exec(latex.slice(at + 5))[0].length;
      const middle = groupEnd(latex, first);
      const end = middle < 0 ? -1 : groupEnd(latex, middle);
      if (end < 0) return latex;
      const changed = change({
        before: latex.slice(0, at), whole: latex.slice(at, end), after: latex.slice(end),
      });
      if (changed !== undefined) latex = changed;
      if (at === 0) break;
    }
    return latex;
  }

  // With brackets around the fractions that MathLive's text would take apart.
  const withBrackets = (latex) => eachFraction(latex, ({before, whole, after}) => (
    FUNCTION_AT_END.test(before) || /\/\s*$/.test(before) || /^\s*[\^!]/.test(after)
      ? `${before}${bracket(whole)}${after}` : undefined));

  // The text of a field as it is shown.
  function read(field) {
    const latex = field.getValue("latex") || "";
    const clear = withBrackets(latex);
    if (clear === latex) return field.getValue("ascii-math") || "";
    return window.MathLive.convertLatexToAsciiMath(clear);
  }

  // A formula saved before 2.0.0, as it was calculated then: sin(x)/x was kept as the
  // sine of a fraction, and floor(x) with an empty bracket.
  function repair(latex) {
    const text = String(latex || "").replaceAll("\\left\\lfloor\\placeholder{}\\right\\rfloor", "\\operatorname{floor}")
      .replaceAll("\\left\\lceil\\placeholder{}\\right\\rceil", "\\operatorname{ceil}");
    if (withBrackets(text) === text) return text;
    return show(window.MathLive.convertLatexToAsciiMath(text));
  }

  globalThis.FieldText = {show, read, repair, nameLatex};
})();
