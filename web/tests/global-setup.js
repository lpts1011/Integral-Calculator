// Builds web/dist before the tests, reusing the downloaded Pyodide files.
const {execFileSync} = require("node:child_process");
const path = require("node:path");

module.exports = async () => {
  const web = path.resolve(__dirname, "..");
  // What the desktop engine answers for the parity cases (gitignored).
  execFileSync(
    process.env.PARITY_PYTHON ||
      path.join(process.env.HOME || "", ".venvs/integral-calculator/bin/python"),
    [path.join(web, "parity_expected.py"), "--out", path.join(__dirname, ".parity-expected.json")],
    {stdio: "inherit"}
  );
  execFileSync(
    process.env.PYTHON || "python3",
    [
      path.join(web, "build.py"),
      "--out",
      path.join(web, "dist"),
      "--pyodide-cache",
      process.env.PYODIDE_CACHE || path.join(web, ".pyodide-cache"),
    ],
    {stdio: "inherit"}
  );
};
