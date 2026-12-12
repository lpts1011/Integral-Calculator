// Builds web/dist before the tests, reusing the downloaded Pyodide files.
const {execFileSync} = require("node:child_process");
const path = require("node:path");

module.exports = async () => {
  const web = path.resolve(__dirname, "..");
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
