# Routing characterization

`routing-9a9cec5.json` contains 1,000 destinations recorded from the unmodified `9a9cec5`
implementation before the routing refactor. Each case includes the source, configuration,
custom name, override, recorded source facts and expected path/category.

The old implementation was called with `dedup_strategy="none"`, matching its lifecycle callers.
Classification, audio metadata and package discovery were supplied from the recorded facts to
keep the cases independent of the machine's filesystem and optional libraries. Cases vary
prefixes, artist organization, generic naming, image folders, filename cleanup and custom names;
script-package and tagged-audio facts are included. The fixture is characterization evidence,
not a claim that every filesystem or metadata case is covered. Separate tests inspect real
package folders and extensionless content and validate reviewed plans against source changes.
