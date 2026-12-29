// The settings plus-mutation-check hands to StrykerJS: the project's own, with only the changed lines to mutate.
// Your own Stryker settings file is read and never edited.
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const run = JSON.parse(readFileSync(process.env.MUTATION_CHECK_SETTINGS, "utf8"));
const own = run.config.endsWith(".json")
  ? JSON.parse(readFileSync(run.config, "utf8"))
  : (await import(pathToFileURL(run.config).href)).default;

export default {
  ...own,
  mutate: [...run.mutate, ...(own.mutate ?? []).filter((pattern) => pattern.startsWith("!"))],
  reporters: ["json"],
  jsonReporter: { fileName: run.report },
  thresholds: { ...own.thresholds, break: null }, // no score target
  incremental: false, // an old result must not count as a new one
  inPlace: false, // never change the real files, not even for a moment
  dryRunOnly: false,
  allowEmpty: false, // with no test at all there is no result to report
  tempDirName: run.temp,
  cleanTempDir: "always",
};
