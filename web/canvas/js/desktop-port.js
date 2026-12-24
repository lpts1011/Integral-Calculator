// The parent owns the optional compute provider. The sheet reader stays local.
export async function desktopState() {
  return {available: window.compute.remote, reason: "Local computation."};
}
export class DesktopPort {
  constructor() { return window.compute.open("canvas"); }
}
