// PM2 config — Job Posting Tracker (Python).
// Run-once job invoked as `python -m src.main`; PM2 re-launches it every 6 hours
// (matching the original GitHub Actions cron "0 */6 * * *").
// Uses the project virtualenv created by the deploy workflow at ./.venv.
module.exports = {
  apps: [
    {
      name: "job-posting-tracker",
      cwd: __dirname,
      script: ".venv/bin/python",
      args: "-m src.main",
      interpreter: "none", // script is the python binary itself
      autorestart: false,
      cron_restart: "0 */6 * * *",
      time: true,
      max_memory_restart: "768M",
      env: { TZ: "UTC", PYTHONUNBUFFERED: "1" },
    },
  ],
};
