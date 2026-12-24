// The limits of an integral as they stand in its LaTeX.

// The end of the group, command or letter that starts at `i`.
function groupEnd(latex, i) {
  if (latex[i] === "\\") return i + (/^\\([a-zA-Z]+|.)/.exec(latex.slice(i))?.[0].length ?? 1);
  if (latex[i] !== "{") return i + 1;
  let depth = 0;
  for (let at = i; at < latex.length; at += 1) {
    if (latex[at] === "\\") at += 1;
    else if (latex[at] === "{") depth += 1;
    else if (latex[at] === "}" && (depth -= 1) === 0) return at + 1;
  }
  return latex.length;
}

// The integral with another lower (0) or upper (1) limit. Unchanged when it has none.
export function replaceLimit(latex, index, text) {
  const sign = /^\s*\\int(?:\\limits)?/.exec(latex)?.[0].length;
  const wanted = "_^"[index];
  for (let at = sign ?? latex.length; at < latex.length;) {
    if (latex[at] === " ") {
      at += 1;
      continue;
    }
    if (!"_^".includes(latex[at])) break;
    let start = at + 1;
    while (latex[start] === " ") start += 1;
    const end = groupEnd(latex, start);
    if (latex[at] === wanted) return `${latex.slice(0, start)}{${text}}${latex.slice(end)}`;
    at = end;
  }
  return latex;
}
