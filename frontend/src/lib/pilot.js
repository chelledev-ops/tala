// Built with REACT_APP_PILOT_MODE=1 for an LGU pilot (lgu-pilot/ACCESS_CONTROLS.md):
// no demo accounts on the sign-in page and no tamper demo. Set it together with
// TALA_PILOT_MODE=1 on the backend, which refuses the demo routes either way.
export const PILOT_MODE = ["1", "true", "yes", "on"].includes(
  (process.env.REACT_APP_PILOT_MODE || "").trim().toLowerCase(),
);
