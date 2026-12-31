// FriCAS beside Python in a worker. The worker loads it when a calculation needs it, so
// the first answer never waits for it, and the calculator works without it.
//
// FriCAS and ECL, the Lisp it runs on: web/fricas/SOURCE.md.
let library = null;
let loading = null;
let failed = false;

const engine = () => (library ||= import("./fricas/index.mjs").catch((error) => {
  library = null;
  throw error;
}));

function session(pyodide, action) {
  const module = pyodide.pyimport("fricas_session");
  try {
    action(module);
  } finally {
    module.destroy();
  }
}

async function load(pyodide) {
  const {loadFricas, TIMED_OUT} = await engine();
  const fricas = await loadFricas();
  const drop = () => {
    session(pyodide, (module) => module.connect(undefined));
    loading = null;
  };
  const run = (line, seconds) => {
    try {
      const answer = fricas.evaluate(line, seconds);
      // Only between integrals: the questions after this one still need this FriCAS.
      if (answer === TIMED_OUT && fricas.spent) drop();
      return answer ?? undefined;  // Python reads undefined, not null, as None.
    } catch {
      // Out of memory or too deep: this instance is lost, the next integral loads another.
      drop();
      return TIMED_OUT;
    }
  };
  session(pyodide, (module) => module.connect(run));
}

// Python may ask for FriCAS from now on: {needs: "fricas"} is then the answer.
export function offerFricas(pyodide) {
  session(pyodide, (module) => module.allow_loading(true));
}

// Fetches and compiles the files, without starting FriCAS.
export const prepareFricas = () =>
  engine().then(({prepare}) => prepare()).catch(() => {});

// Resolves when FriCAS is there, or when it is clear that it is not.
export function needFricas(pyodide) {
  loading ||= load(pyodide).catch((error) => {
    loading = null;
    failed = true;
    session(pyodide, (module) => module.allow_loading(false));
    console.warn("FriCAS could not be loaded:", error);
  });
  return loading;
}

// Runs work(again) and, when it asks for FriCAS, runs it once more with it. `again` is what
// Python wants to hear the second time. `onLoading` hears true and false around the loading.
export async function withFricas(pyodide, work, onLoading = () => {}) {
  // After a failed download the next integral may try once more.
  if (failed) {
    failed = false;
    offerFricas(pyodide);
  }
  let again = {};
  for (let tries = 0; ; tries++) {
    const value = work(again);
    if (value?.needs !== "fricas") return value;
    again = value.again || {};
    if (tries === 2) {
      // It is lost every time: this one integral goes on without it.
      session(pyodide, (module) => module.allow_loading(false));
      try {
        return work(again);
      } finally {
        offerFricas(pyodide);
      }
    }
    onLoading(true);
    await needFricas(pyodide);
    onLoading(false);
  }
}
