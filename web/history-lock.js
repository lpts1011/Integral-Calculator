"use strict";
// Both workspaces store their history in localStorage. Always re-read inside
// the lock. A browser without Web Locks still applies edits to the latest list.
globalThis.withHistoryLock = function (name, change) {
  let entered = false;
  try {
    if (navigator.locks) {
      return navigator.locks.request("integral-studio:" + name, () => {
        entered = true;
        change();
      }).catch(error => {
        if (entered) throw error;
        change();
      });
    }
  } catch { /* Storage permissions can also disable locks. */ }
  change();
};
